"""Estrazione grezza di sedute, votazioni e voti individuali (T1.7 Camera, T1.8 Senato).

Restituisce le righe come arrivano dalla fonte (dict di stringhe): la normalizzazione è in
transform_votazioni. Ogni risposta passa dalla cache di sparql_client (data/raw/<fonte>/), quindi
rilanciare l'estrazione riprende da dove si era fermata: le query già fatte non ripartono.

Regole di scaricamento (D-20, D-24, DATA_NOTES "Raccomandazioni"):
- Camera: metadati per mese in due query leggere (votazioni_meta.rq e votazioni_totali.rq; la
  versione con 19 OPTIONAL va in 504); se un mese fallisce o arriva al tetto si divide a metà.
- Senato: metadati per anno (votazioni.rq), presidenti e votanti delle segrete per anno.
- Voti individuali per seduta e per blocchi di numeri di votazione (Camera 20, Senato 40); un
  blocco al tetto si dimezza, fino alla singola votazione: solo lì l'ETL si ferma (TroncamentoError).
  Al Senato si dimezza anche un blocco in errore 500/502/504, se l'endpoint risponde (D-179).
- Nessuna query esplorativa pesante: le votazioni con namespace `intra` si cercano dal loro tipo.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Iterator

import httpx

import config
import sparql_client

log = logging.getLogger("votazioni")

QUERIES_DIR = Path(__file__).resolve().parent / "queries"

URI_VOTAZIONE_CAMERA = re.compile(r"/vs19_(\d+)_(\d+)$")
URI_SEDUTA_CAMERA = re.compile(r"/(s19_(\d+))$")
URI_VOTAZIONE_SENATO = re.compile(r"/votazione/19-(\d+)-(\d+)$")


def leggi_query(ramo: str, file: str) -> str:
    return (QUERIES_DIR / ramo / file).read_text(encoding="utf-8")


def mesi(da: date, a: date) -> list[tuple[date, date]]:
    """Intervalli mensili [inizio, fine] che coprono [da, a]."""
    out = []
    inizio = da
    while inizio <= a:
        fine_mese = (inizio.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        fine = min(fine_mese, a)
        out.append((inizio, fine))
        inizio = fine + timedelta(days=1)
    return out


def anni(da: date, a: date) -> list[tuple[date, date]]:
    return [(max(da, date(y, 1, 1)), min(a, date(y, 12, 31))) for y in range(da.year, a.year + 1)]


# ---------- Camera ----------------------------------------------------------

def _query_periodo_camera(file: str, da: date, a: date, refresh: bool) -> list[dict]:
    """Query per intervallo di date (AAAAMMGG); su errore o tetto divide a metà fino al giorno."""
    q = leggi_query("camera", file).replace("{da}", da.strftime("%Y%m%d")).replace("{a}", a.strftime("%Y%m%d"))
    try:
        return sparql_client.query("camera", q, refresh=refresh)
    except (sparql_client.TroncamentoError, httpx.HTTPStatusError) as exc:
        # si divide solo se la query è troppo pesante (tetto, 504 timeout, 500); con l'endpoint
        # giù (502/503) dividere moltiplicherebbe le richieste a vuoto: ci si ferma
        pesante = isinstance(exc, sparql_client.TroncamentoError) or exc.response.status_code in (500, 504)
        if not pesante or da == a:
            raise
        meta = da + (a - da) // 2
        log.warning("camera %s: %s..%s non riuscita (%s), divido a metà", file, da, a, type(exc).__name__)
        return (_query_periodo_camera(file, da, meta, refresh)
                + _query_periodo_camera(file, meta + timedelta(days=1), a, refresh))


def votazioni_camera(da: date, a: date, refresh: bool = False) -> list[dict]:
    """Metadati e totali delle votazioni Camera con data in [da, a], una riga per votazione.

    Le proprietà multiple (atti collegati) diventano liste; per le altre, valori diversi sulla
    stessa votazione sono un'anomalia della fonte e si registrano in `_conflitti`.
    """
    per_uri: dict[str, dict] = {}
    for inizio, fine in mesi(da, a):
        for file in ("votazioni_meta.rq", "votazioni_totali.rq"):
            for r in _query_periodo_camera(file, inizio, fine, refresh):
                v = per_uri.setdefault(r["votazione"], {"votazione": r["votazione"], "atti": set(), "aic": set(),
                                                         "_conflitti": {}})
                for k, val in r.items():
                    if k == "votazione":
                        continue
                    if k in ("atto", "aic"):
                        v["atti" if k == "atto" else "aic"].add(val)
                    elif k in v and v[k] != val:
                        v["_conflitti"].setdefault(k, {v[k]}).add(val)
                    else:
                        v[k] = val
    return [_finalizza(v) for v in per_uri.values()]


def _finalizza(v: dict) -> dict:
    v["atti"] = sorted(v["atti"])
    v["aic"] = sorted(v["aic"])
    return v


# proprietà intra -> chiave delle righe ocd (stesse chiavi di votazioni_meta/totali)
_INTRA = {
    "http://purl.org/dc/elements/1.1/date": "data",
    "http://purl.org/dc/elements/1.1/type": "tipo",
    "http://purl.org/dc/elements/1.1/title": "titolo",
    "http://purl.org/dc/elements/1.1/description": "descrizione",
    "http://dati.intra.camera.it/ocd/rif_seduta": "seduta",
    "http://dati.intra.camera.it/ocd/votazioneFinale": "finale",
    "http://dati.intra.camera.it/ocd/richiestaFiducia": "fiducia",
    "http://dati.intra.camera.it/ocd/votazioneSegreta": "segreta",
    "http://dati.intra.camera.it/ocd/approvato": "approvato",
    "http://dati.intra.camera.it/ocd/presenti": "presenti",
    "http://dati.intra.camera.it/ocd/votanti": "votanti",
    "http://dati.intra.camera.it/ocd/favorevoli": "favorevoli",
    "http://dati.intra.camera.it/ocd/contrari": "contrari",
    "http://dati.intra.camera.it/ocd/astenuti": "astenuti",
    "http://dati.intra.camera.it/ocd/maggioranza": "maggioranza",
    "http://dati.intra.camera.it/ocd/rif_attoCamera": "atto",
    "http://dati.intra.camera.it/ocd/rif_aic": "aic",
}


def votazioni_intra_camera(refresh: bool = False) -> list[dict]:
    """Votazioni XIX con tipo `intra:votazione` (namespace errato), nello stesso formato di votazioni_camera."""
    per_uri: dict[str, dict] = {}
    for r in sparql_client.query("camera", leggi_query("camera", "votazioni_intra.rq"), refresh=refresh):
        v = per_uri.setdefault(r["votazione"], {"votazione": r["votazione"], "atti": set(), "aic": set(),
                                                 "_conflitti": {}, "namespace_intra": True})
        k = _INTRA.get(r["p"])
        if k in ("atto", "aic"):
            v["atti" if k == "atto" else "aic"].add(r["o"])
        elif k:
            v[k] = r["o"]
    return [_finalizza(v) for v in per_uri.values()]


def numero_votazione_camera(uri: str) -> tuple[int, int]:
    """(seduta, numero) dall'URI vs19_<seduta>_<numero>."""
    m = URI_VOTAZIONE_CAMERA.search(uri)
    if not m:
        raise ValueError(f"URI di votazione Camera non riconosciuto: {uri}")
    return int(m.group(1)), int(m.group(2))


def _voti_blocco_camera(seduta_locale: str, da_num: int, a_num: int, refresh: bool) -> list[dict]:
    q = (leggi_query("camera", "voti_individuali.rq").replace("{seduta}", seduta_locale)
         .replace("{da_num}", str(da_num)).replace("{a_num}", str(a_num)))
    try:
        return sparql_client.query("camera", q, refresh=refresh)
    except sparql_client.TroncamentoError:
        if da_num == a_num:
            raise sparql_client.TroncamentoError(
                f"camera: la votazione {seduta_locale} n. {da_num} da sola supera il tetto di righe") from None
        meta = (da_num + a_num) // 2
        log.warning("camera %s %d-%d al tetto, divido", seduta_locale, da_num, a_num)
        return (_voti_blocco_camera(seduta_locale, da_num, meta, refresh)
                + _voti_blocco_camera(seduta_locale, meta + 1, a_num, refresh))


def voti_votazione_camera(uri: str, refresh: bool = False) -> list[dict]:
    q = leggi_query("camera", "voti_votazione.rq").replace("{votazione}", uri)
    return sparql_client.query("camera", q, refresh=refresh)


def voti_camera(votazioni: list[dict], refresh: bool = False) -> Iterator[list[dict]]:
    """Voti individuali delle votazioni date, un blocco alla volta (per seduta e blocchi di
    config.VOTI_BLOCCO numeri). Generatore: gli 8 milioni di righe della Camera non stanno in memoria."""
    blocco = config.VOTI_BLOCCO["camera"]
    per_seduta: dict[str, list[int]] = defaultdict(list)
    intra = []
    for v in votazioni:
        if v.get("namespace_intra"):
            intra.append(v["votazione"])
            continue
        seduta, numero = numero_votazione_camera(v["votazione"])
        # l'URI della seduta si prende dalla fonte: la numerazione non è uniforme (s19_009 ma s19_16)
        locale = (v.get("seduta") or f"s19_{seduta}").rsplit("/", 1)[-1]
        per_seduta[locale].append(numero)
    for seduta_locale, numeri in sorted(per_seduta.items(), key=lambda kv: int(kv[0][4:])):
        numeri = sorted(set(numeri))
        for inizio in range(numeri[0], numeri[-1] + 1, blocco):
            if any(inizio <= n < inizio + blocco for n in numeri):
                yield _voti_blocco_camera(seduta_locale, inizio, inizio + blocco - 1, refresh)
    for uri in intra:
        yield voti_votazione_camera(uri, refresh)


# ---------- Senato ----------------------------------------------------------

def _query_periodo_senato(file: str, da: date, a: date, refresh: bool) -> list[dict]:
    q = leggi_query("senato", file).replace("{da}", da.isoformat()).replace("{a}", a.isoformat())
    return sparql_client.query("senato", q, refresh=refresh)


def votazioni_senato(da: date, a: date, refresh: bool = False) -> list[dict]:
    """Metadati e totali delle votazioni Senato in [da, a] (per anno), con presidente e votanti delle segrete."""
    per_uri: dict[str, dict] = {}
    presidenti: dict[str, set] = defaultdict(set)
    votanti_segrete: dict[str, set] = defaultdict(set)
    for inizio, fine in anni(da, a):
        for r in _query_periodo_senato("votazioni.rq", inizio, fine, refresh):
            v = per_uri.setdefault(r["votazione"], {"votazione": r["votazione"], "_conflitti": {}})
            for k, val in r.items():
                if k in v and v[k] != val and k != "votazione":
                    v["_conflitti"].setdefault(k, {v[k]}).add(val)
                else:
                    v[k] = val
        for r in _query_periodo_senato("votazioni_presidente.rq", inizio, fine, refresh):
            presidenti[r["votazione"]].add(r["presidente"])
        for r in _query_periodo_senato("votanti_segrete.rq", inizio, fine, refresh):
            votanti_segrete[r["votazione"]].add(r["senatore"])
    for uri, v in per_uri.items():
        v["presidenti"] = sorted(presidenti.get(uri, ()))
        v["votanti_segreta"] = sorted(votanti_segrete.get(uri, ()))
    return list(per_uri.values())


def numero_votazione_senato(uri: str) -> tuple[int, int]:
    m = URI_VOTAZIONE_SENATO.search(uri)
    if not m:
        raise ValueError(f"URI di votazione Senato non riconosciuto: {uri}")
    return int(m.group(1)), int(m.group(2))


def _voti_blocco_senato(seduta_uri: str, da_num: int, a_num: int, refresh: bool) -> list[dict]:
    q = (leggi_query("senato", "voti_individuali.rq").replace("{seduta}", seduta_uri)
         .replace("{da_num}", str(da_num)).replace("{a_num}", str(a_num)))
    try:
        return sparql_client.query("senato", q, refresh=refresh)
    except (sparql_client.TroncamentoError, httpx.HTTPStatusError) as exc:
        troncata = isinstance(exc, sparql_client.TroncamentoError)
        # D-179: il 27 e 28/12/2026 il primo blocco da 40 di una seduta riceveva 502 a ogni tentativo, mentre le altre
        # query del Senato rispondevano. Su 500, 502 e 504 si divide solo se l'endpoint risponde a una query minima:
        # con la fonte giù dividere moltiplicherebbe le richieste a vuoto.
        if not troncata and (exc.response.status_code not in (500, 502, 504) or da_num == a_num
                             or not sparql_client.risponde("senato")):
            raise
        if da_num == a_num:
            raise sparql_client.TroncamentoError(
                f"senato: la votazione {seduta_uri} n. {da_num} da sola supera il tetto di righe") from None
        meta = (da_num + a_num) // 2
        log.warning("senato %s %d-%d %s, divido", seduta_uri, da_num, a_num,
                    "al tetto" if troncata else f"in errore (HTTP {exc.response.status_code})")
        return (_voti_blocco_senato(seduta_uri, da_num, meta, refresh)
                + _voti_blocco_senato(seduta_uri, meta + 1, a_num, refresh))


def voti_senato(votazioni: list[dict], refresh: bool = False) -> Iterator[list[dict]]:
    """Espressioni individuali delle votazioni date, un blocco alla volta (per seduta e blocchi di
    config.VOTI_BLOCCO numeri di `osr:numero`)."""
    blocco = config.VOTI_BLOCCO["senato"]
    per_seduta: dict[str, list[int]] = defaultdict(list)
    for v in votazioni:
        per_seduta[v["seduta"]].append(int(v["numero"]))
    for seduta_uri, numeri in sorted(per_seduta.items()):
        numeri = sorted(set(numeri))
        for inizio in range(numeri[0], numeri[-1] + 1, blocco):
            if any(inizio <= n < inizio + blocco for n in numeri):
                yield _voti_blocco_senato(seduta_uri, inizio, inizio + blocco - 1, refresh)


def unisci_intra(ocd: list[dict], intra: list[dict]) -> tuple[list[dict], list[str]]:
    """Aggiunge alle votazioni `ocd:votazione` quelle `intra`; un'URI letta da entrambe le query resta una.

    NOTTE-DOM (run del 15/11/2026): con il ricontrollo di tutta la legislatura la stessa URI può arrivare
    sia da votazioni_meta/totali sia da votazioni_intra.rq, e l'ETL si fermava su «id duplicati». Nessun
    record si sceglie: i valori uguali restano, quelli diversi vanno in `_conflitti` e seguono la regola dei
    valori multipli della fonte (normalizza_votazioni_camera: testi uniti, numeri NULL, tipo 'altro';
    stop se cambiano segreta, fiducia, finale, data o seduta). La votazione è `ocd:votazione`, quindi i
    voti arrivano dal blocco della seduta e non si rileggono per URI (`namespace_intra` non si imposta);
    `intra_anche` tiene l'informazione per la nota. Restituisce (votazioni, URI unite).
    """
    per_uri = {v["votazione"]: v for v in ocd}
    nuove, unite = [], []
    for v in intra:
        o = per_uri.get(v["votazione"])
        if o is None:
            nuove.append(v)
            continue
        unite.append(v["votazione"])
        o["intra_anche"] = True
        for k, val in v.items():
            if k in ("votazione", "_conflitti", "namespace_intra"):
                continue
            if k in ("atti", "aic"):
                o[k] = sorted(set(o.get(k) or []) | set(val))
            elif k in o["_conflitti"]:
                o["_conflitti"][k].add(val)
            elif k not in o:
                o[k] = val
            elif o[k] != val:
                o["_conflitti"][k] = {o[k], val}
    return ocd + nuove, unite


def estrai_votazioni(ramo: str, da: date, a: date, refresh: bool = False) -> list[dict]:
    """Metadati e totali delle votazioni di un ramo in [da, a] (Camera: anche quelle `intra`)."""
    if ramo == "camera":
        intra = [v for v in votazioni_intra_camera(refresh)
                 if da.strftime("%Y%m%d") <= v.get("data", "") <= a.strftime("%Y%m%d")]
        votazioni, unite = unisci_intra(votazioni_camera(da, a, refresh), intra)
        if unite:
            log.warning("camera: %d votazioni sia ocd sia intra, una sola riga ciascuna: %s",
                        len(unite), ", ".join(u.rsplit("/", 1)[-1] for u in unite[:20]))
    else:
        votazioni = votazioni_senato(da, a, refresh)
    log.info("%s %s..%s: %d votazioni", ramo, da, a, len(votazioni))
    return votazioni


def blocchi_voti(ramo: str, votazioni: list[dict], refresh: bool = False) -> Iterator[list[dict]]:
    return voti_camera(votazioni, refresh) if ramo == "camera" else voti_senato(votazioni, refresh)
