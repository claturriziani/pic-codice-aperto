"""Procedura notturna di aggiornamento dei dati (PIPE, T2.8; D-29, D-54, D-126, D-127, D-131).

Ogni notte, per ramo (Senato, poi Camera: ORDINE_RAMI, D-178), con la regola di D-29 sulla fonte giù:
  anagrafica (sempre dalla fonte) -> votazioni degli ultimi config.NOTTE_GIORNI_VOTAZIONI giorni, rilette dalla fonte
  (i blocchi di voti sono in cache per seduta: senza rilettura resterebbero quelli della prima notte) -> per il Senato,
  collegamenti votazione -> atto dell'anno, ddl e documenti.
La domenica (config.NOTTE_GIORNO_SETTIMANALE), in più:
  Camera: ricontrollo completo delle votazioni della legislatura; atti, firme e stati degli ultimi config.NOTTE_GIORNI_ATTI
  giorni (dal primo del mese), un solo tentativo, stop al primo errore (prudenza S2-01, D-58);
  Senato: un anno della legislatura a rotazione; firmatari, assegnazioni e TESEO dei trimestri degli ultimi 60 giorni.
Poi, se almeno un ramo è aggiornato: atti (dalla cache) -> tipi -> temi -> principali -> metriche -> controlli -> export
(fallisce con anomalie bloccanti, D-54). Scrive il riepilogo (JSON e Markdown) e l'elenco delle scelte editoriali in attesa.

Fonte giù (D-29): dopo il primo tentativo, altri config.NOTTE_TENTATIVI_EXTRA a distanza di config.NOTTE_ATTESA_TENTATIVO
secondi; poi il ramo resta con i dati del giorno prima. Dopo config.NOTTE_MAX_NOTTI_SENZA_AGGIORNAMENTO notti consecutive
senza aggiornamento di un ramo il run fallisce (codice 2), salvo una sospensione annunciata dalla fonte
(config.SOSPENSIONI_FONTE, D-179). Un errore che non è della fonte (dati, codice) non si ritenta.

Codici di uscita: 0 riuscito; 1 errore della pipeline (anche controlli bloccanti: niente da pubblicare); 2 dati pubblicabili
ma un ramo è fermo da troppe notti o ha un errore non di fonte (si pubblica, poi il run fallisce e arriva l'email).

Uso:
    uv run etl/notte.py                              # notte normale (settimanale se è domenica)
    uv run etl/notte.py --since 2026-10-15           # recupero dei dati mancanti
    uv run etl/notte.py --settimanale no             # senza la parte della domenica
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable

import httpx
import tenacity

import checks
import config
import db
import extract_anagrafica
import extract_atti
import run
import scelte_editoriali
import sparql_client
import step_atti_cache
import step_votazioni
import transform_anagrafica

log = logging.getLogger("notte")

RAMI = ("camera", "senato")
# D-178: ordine di lavoro dei rami. I tentativi di D-29 di un ramo con la fonte giù durano circa 40 minuti: il Senato
# va per primo, così non aspetta quelli della Camera.
ORDINE_RAMI = ("senato", "camera")
QA_DIR = config.PROCESSED_DIR / "qa"
ERRORI_FONTE = (sparql_client.SparqlError, httpx.HTTPError, tenacity.RetryError, TimeoutError, ConnectionError)


# ---------- stato tra le notti ------------------------------------------------------------------

def leggi_stato(path: Path | None = None) -> dict[str, Any]:
    path = path or config.NOTTE_STATO_FILE
    stato = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    stato.setdefault("notti_senza_aggiornamento", {r: 0 for r in RAMI})
    stato.setdefault("ultimo_aggiornamento", {r: None for r in RAMI})
    stato.setdefault("senato_ultimo_anno_ricontrollato", None)
    return stato


def scrivi_stato(stato: dict[str, Any], path: Path | None = None) -> None:
    path = path or config.NOTTE_STATO_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(stato, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def prossimo_anno_senato(ultimo: int | None, oggi: date) -> int:
    """Rotazione del Senato: un anno della legislatura a settimana, dal primo, poi si ricomincia."""
    anni = step_votazioni.anni_legislatura(oggi)
    if ultimo is None or ultimo not in anni or ultimo == anni[-1]:
        return anni[0]
    return anni[anni.index(ultimo) + 1]


def aggiorna_contatori(stato: dict[str, Any], aggiornati: dict[str, bool], oggi: date) -> list[str]:
    """Notti consecutive senza aggiornamento per ramo; restituisce i rami arrivati alla soglia di D-29."""
    fermi = []
    for r in RAMI:
        if r not in aggiornati:
            continue
        if aggiornati[r]:
            stato["notti_senza_aggiornamento"][r] = 0
            stato["ultimo_aggiornamento"][r] = oggi.isoformat()
        else:
            stato["notti_senza_aggiornamento"][r] = stato["notti_senza_aggiornamento"].get(r, 0) + 1
        if (stato["notti_senza_aggiornamento"][r] >= config.NOTTE_MAX_NOTTI_SENZA_AGGIORNAMENTO
                and not config.fonte_sospesa(r, oggi)):  # D-179: sospensione annunciata, il run non fallisce
            fermi.append(r)
    return fermi


# ---------- un ramo, con i tentativi di D-29 -----------------------------------------------------

def con_tentativi(nome: str, fn: Callable[[], Any], attesa: float | None = None,
                  extra: int | None = None, dormi: Callable[[float], None] = time.sleep) -> tuple[Any, list[str]]:
    """Esegue `fn`; su errore della fonte riprova `extra` volte a distanza di `attesa` secondi (D-29).
    Restituisce (risultato o None, errori). Un errore che non è della fonte si rilancia subito."""
    attesa = config.NOTTE_ATTESA_TENTATIVO if attesa is None else attesa
    extra = config.NOTTE_TENTATIVI_EXTRA if extra is None else extra
    errori: list[str] = []
    for n in range(1 + extra):
        if n:
            log.warning("%s: tentativo %d di %d tra %d s", nome, n + 1, 1 + extra, attesa)
            dormi(attesa)
        try:
            return fn(), errori
        except ERRORI_FONTE as exc:
            errori.append(f"{datetime.now():%H:%M} {type(exc).__name__}: {str(exc)[:200]}")
            log.error("%s: fonte non disponibile (%s)", nome, errori[-1])
    return None, errori


def _args(**kw) -> argparse.Namespace:
    base = dict(all=False, step=None, ramo=None, since=None, fino=None, anno=None, refresh=True,
                refresh_openpolis=False, refresh_dump=True, rami=list(RAMI), aggiorna_atti_senato=None)
    base.update(kw)
    return argparse.Namespace(**base)


def aggiorna_ramo(ramo: str, since: date, oggi: date, settimanale: bool, stato: dict[str, Any]) -> dict[str, Any]:
    """Anagrafica e votazioni di un ramo dalla fonte (più la parte della domenica). Solleva sugli errori."""
    out: dict[str, Any] = {}
    con = db.connect()
    try:
        db.init_db(con)
        raw = extract_anagrafica.estrai(ramo, refresh=True)
        dati = (transform_anagrafica.normalizza_camera(raw) if ramo == "camera"
                else transform_anagrafica.normalizza_senato(raw))
        transform_anagrafica.carica_ramo(con, ramo, dati)
        if ramo == "camera":  # incarichi di governo: li pubblica la Camera
            transform_anagrafica.carica_governo(con, extract_anagrafica.estrai_governo(refresh=True))
        if settimanale and ramo == "camera":
            out["ricontrollo"] = "legislatura"
            c = step_votazioni.esegui(con, _args(rami=[ramo], fino=oggi), ramo)  # tutta la legislatura, dalla fonte
        else:
            if settimanale:
                anno = prossimo_anno_senato(stato.get("senato_ultimo_anno_ricontrollato"), oggi)
                out["ricontrollo"] = str(anno)
                step_votazioni.esegui(con, _args(rami=[ramo], anno=str(anno), fino=oggi), ramo)
                stato["senato_ultimo_anno_ricontrollato"] = anno
            c = step_votazioni.esegui(con, _args(rami=[ramo], since=since, fino=oggi), ramo)
        out["votazioni_lette"] = c.get("votazioni")
        out["voti_letti"] = c.get("voti")
    finally:
        con.close()
    if ramo == "senato":
        # collegamenti votazione -> atto, ddl e documenti (servono alle votazioni nuove); la domenica anche firmatari,
        # assegnazioni e TESEO dei trimestri recenti. Solo in cache: lo step `atti` li rilegge da qui.
        aggiorna = {"ddl.rq": since, "documenti.rq": since, "votazioni_atti.rq": since}
        if settimanale:
            dal = oggi - timedelta(days=config.NOTTE_GIORNI_ATTI)
            aggiorna |= {"ddl_firmatari.rq": dal, "ddl_assegnazioni.rq": dal, "ddl_teseo.rq": dal}
        extract_atti.senato(aggiorna=aggiorna)
    return out


def atti_camera_settimanali(oggi: date) -> dict[str, Any]:
    """Atti, firme e stati della Camera degli ultimi 60 giorni: un tentativo, stop al primo errore (S2-01, D-58)."""
    try:
        tot = step_atti_cache.aggiorna_ultimi(oggi, config.NOTTE_GIORNI_ATTI)
    except sparql_client.SparqlError as exc:
        log.error("atti Camera: stop al primo errore (%s); restano quelli in cache fino al %s",
                  exc, config.atti_camera_cache_fino())
        return {"esito": "fermato", "errore": f"{type(exc).__name__}: {str(exc)[:200]}",
                "fino": config.atti_camera_cache_fino().isoformat()}
    out = {"esito": "ok", **tot, "fino": oggi.isoformat()}
    # assegnazioni alle commissioni (D-58 punto 2, D-134): finestre recenti rilette, quelle mancanti scaricate una volta.
    # Nessun errore qui (fonte giù, 502, timeout, risposta malformata…) ferma gli atti o il run: lo step `atti` carica le
    # assegnazioni solo se tutte le pagine sono in cache, altrimenti nessuna (comportamento di prima di D-134).
    try:
        ass = step_atti_cache.scarica_assegnazioni(
            oggi, refresh_da=step_atti_cache.inizio_aggiornamento(oggi, config.NOTTE_GIORNI_ATTI))
        out["assegnazioni"] = {"esito": "ok", **ass}
    except Exception as exc:  # noqa: BLE001 - estrazione accessoria, mai bloccante (vincolo della redazione del 12/11/2026)
        log.error("assegnazioni Camera: stop al primo errore (%s: %s)", type(exc).__name__, exc)
        out["assegnazioni"] = {"esito": "fermato", "errore": f"{type(exc).__name__}: {str(exc)[:200]}"}
    return out


# ---------- conteggi ----------------------------------------------------------------------------

def fotografia(con) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for r in RAMI:
        n, ultimo = con.execute("SELECT count(*), max(data) FROM votazione WHERE ramo = ?", [r]).fetchone()
        out[r] = {"votazioni": n, "ultimo_dato": ultimo.isoformat() if ultimo else None}
    out["principali"] = sorted(x for (x,) in con.execute("SELECT votazione_id FROM votazione_principale").fetchall())
    out["voti"] = con.execute("SELECT count(*) FROM voto").fetchone()[0]
    return out


def anagrafica(con) -> dict[str, Any]:
    """Valori dell'anagrafica confrontati da una notte all'altra (D-133): persone con mandato, seggi vacanti, collegi
    uninominali senza mandato in carica, componenti del Misto, persone in totale."""
    out: dict[str, Any] = {"persone": con.execute("SELECT count(*) FROM persona").fetchone()[0]}
    for r in RAMI:
        persone, in_carica = con.execute(
            "SELECT count(DISTINCT persona_id), count(*) FILTER (WHERE tipo = 'elettivo' AND data_fine IS NULL) "
            "FROM mandato WHERE ramo = ?", [r]).fetchone()
        collegi = con.execute("""
            SELECT m.collegio, max(m.data_fine) + 1, arg_max(m.fonte_uri, m.data_fine) FROM mandato m
            WHERE m.ramo = ? AND m.tipo = 'elettivo' AND m.sistema = 'uninominale' AND m.collegio IS NOT NULL AND m.data_fine IS NOT NULL
              AND NOT EXISTS (SELECT 1 FROM mandato s WHERE s.ramo = m.ramo AND s.collegio = m.collegio AND s.data_fine IS NULL)
            GROUP BY 1 ORDER BY 1""", [r]).fetchall()
        componenti = con.execute("""
            SELECT DISTINCT a.componente FROM adesione_gruppo a JOIN gruppo g ON g.id = a.gruppo_id
            WHERE g.ramo = ? AND g.nome_ufficiale ILIKE '%misto%' AND a.componente IS NOT NULL AND a.data_fine IS NULL
            ORDER BY 1""", [r]).fetchall()
        out[r] = {"persone_con_mandato": persone, "seggi_vacanti": config.SEGGI_ELETTIVI[r] - in_carica,
                  "collegi_vacanti": [{"collegio": c, "dal": d.isoformat(), "fonte_uri": u} for c, d, u in collegi],
                  "componenti_misto": [c for (c,) in componenti]}
    return out


def _gg(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y")


def variazioni_anagrafica(prima: dict[str, Any] | None, dopo: dict[str, Any]) -> list[str]:
    """Differenze rispetto alla notte prima, da riportare nel riepilogo invece di bloccare (D-133). Solo fatti."""
    if not prima:
        return []
    righe = []
    if prima.get("persone") != dopo["persone"]:
        righe.append(f"Persone in totale: {prima.get('persone')} → {dopo['persone']}")
    for r in RAMI:
        a, b, nome = prima.get(r, {}), dopo[r], r.capitalize()
        for campo, testo in (("persone_con_mandato", "persone con mandato"), ("seggi_vacanti", "seggi vacanti")):
            if a.get(campo) != b[campo]:
                righe.append(f"{nome}: {testo} {a.get(campo)} → {b[campo]}")
        prima_collegi = {c["collegio"] for c in a.get("collegi_vacanti", [])}
        dopo_collegi = {c["collegio"] for c in b["collegi_vacanti"]}
        for c in b["collegi_vacanti"]:
            if c["collegio"] not in prima_collegi:
                righe.append(f"{nome}: collegio {c['collegio']} senza mandato in carica dal {_gg(c['dal'])} ({c['fonte_uri']})")
        for c in sorted(prima_collegi - dopo_collegi):
            righe.append(f"{nome}: collegio {c} di nuovo con un mandato in carica")
        for c in sorted(set(b["componenti_misto"]) - set(a.get("componenti_misto", []))):
            righe.append(f"{nome}: componente del Misto nuova «{c}»")
        for c in sorted(set(a.get("componenti_misto", [])) - set(b["componenti_misto"])):
            righe.append(f"{nome}: componente del Misto senza aderenti in carica «{c}»")
    return righe


def leggi_fotografia() -> dict[str, Any]:
    if not config.DB_PATH.exists():
        return {r: {"votazioni": 0, "ultimo_dato": None} for r in RAMI} | {"principali": [], "voti": 0}
    con = db.connect(read_only=True)
    try:
        return fotografia(con)
    finally:
        con.close()


def esito_controlli(run_id: str | None) -> dict[str, int]:
    if not run_id:
        return {}
    con = db.connect(read_only=True)
    try:
        return dict(con.execute("SELECT gravita, count(*) FROM controllo_qualita WHERE run_id = ? GROUP BY 1",
                                [run_id]).fetchall())
    finally:
        con.close()


def bloccanti(run_id: str | None, esempi: int = 5) -> list[dict[str, Any]]:
    """Anomalie bloccanti dell'ultimo run dei controlli, per controllo, con qualche esempio (per il summary)."""
    if not run_id:
        return []
    con = db.connect(read_only=True)
    try:
        righe = con.execute(
            "SELECT controllo, count(*), list(oggetto_id || ': ' || coalesce(dettaglio, '') ORDER BY oggetto_id)[1:?] "
            "FROM controllo_qualita WHERE run_id = ? AND gravita = 'bloccante' GROUP BY 1 ORDER BY 2 DESC",
            [esempi, run_id]).fetchall()
    finally:
        con.close()
    return [{"controllo": c, "n": n, "esempi": e} for c, n, e in righe]


def da_controllare(run_id: str | None) -> list[str]:
    """Anomalie pubblicate ma da controllare a mano (D-168, punto 1): righe dei controlli con il prefisso
    checks.DA_CONTROLLARE. Ognuna va nel log con lo stesso prefisso, che la dashboard della redazione legge."""
    if not run_id:
        return []
    con = db.connect(read_only=True)
    try:
        righe = con.execute(
            "SELECT controllo, oggetto_id, dettaglio FROM controllo_qualita WHERE run_id = ? AND starts_with(dettaglio, ?) "
            "ORDER BY controllo, oggetto_id", [run_id, checks.DA_CONTROLLARE]).fetchall()
    finally:
        con.close()
    return [f"{c} · {o} · {d[len(checks.DA_CONTROLLARE):]}" for c, o, d in righe]


def ultimo_run_controlli() -> str | None:
    con = db.connect(read_only=True)
    try:
        return con.execute("SELECT max(run_id) FROM controllo_qualita").fetchone()[0]
    finally:
        con.close()


# ---------- run ---------------------------------------------------------------------------------

PASSI_DERIVATI = ("atti", "tipi", "temi", "principali", "metriche", "controlli", "export")


def esegui(oggi: date, since: date, settimanale: bool, rami: tuple[str, ...] = RAMI) -> tuple[int, dict[str, Any]]:
    t0 = time.monotonic()
    stato = leggi_stato()
    prima = leggi_fotografia()
    r: dict[str, Any] = {"inizio": datetime.now().isoformat(timespec="seconds"), "oggi": oggi.isoformat(),
                         "since": since.isoformat(), "settimanale": settimanale, "rami": {}, "passi": {}, "codice": 0}
    aggiornati: dict[str, bool] = {}
    errori_non_fonte: list[str] = []

    for ramo in sorted(rami, key=ORDINE_RAMI.index):
        t = time.monotonic()
        try:
            res, errori = con_tentativi(ramo, lambda: aggiorna_ramo(ramo, since, oggi, settimanale, stato))
        except Exception as exc:  # noqa: BLE001 - errore dei dati o del codice: non si ritenta, il ramo resta com'era
            log.exception("%s: errore non della fonte", ramo)
            res, errori = None, [f"{type(exc).__name__}: {str(exc)[:300]}"]
            errori_non_fonte.append(ramo)
        aggiornati[ramo] = res is not None
        r["rami"][ramo] = {"esito": "aggiornato" if res is not None else "non aggiornato", "errori": errori,
                           "tempo_s": round(time.monotonic() - t), **(res or {})}

    if settimanale and "camera" in rami:
        t = time.monotonic()
        r["atti_camera"] = atti_camera_settimanali(oggi) | {"tempo_s": round(time.monotonic() - t)}

    fermi = aggiorna_contatori(stato, aggiornati, oggi)
    r["notti_senza_aggiornamento"] = dict(stato["notti_senza_aggiornamento"])
    scrivi_stato(stato)

    if not any(aggiornati.values()):
        log.error("nessun ramo aggiornato: restano online i dati precedenti (D-29)")
        r["pubblicare"] = False
        r["codice"] = 2 if (fermi or errori_non_fonte) else 0
    else:
        args = _args(refresh=False, refresh_dump=False)
        for passo in PASSI_DERIVATI:
            t = time.monotonic()
            log.info("== passo %s", passo)
            try:
                run.STEPS[passo](args)
            except Exception as exc:  # noqa: BLE001 - si registra e il run fallisce senza pubblicare (D-54)
                log.exception("passo %s fallito", passo)
                r["passi"][passo] = {"esito": "errore", "errore": f"{type(exc).__name__}: {str(exc)[:500]}",
                                     "tempo_s": round(time.monotonic() - t)}
                r["pubblicare"] = False
                r["codice"] = 1
                break
            r["passi"][passo] = {"esito": "ok", "tempo_s": round(time.monotonic() - t)}
        else:
            r["pubblicare"] = True
            r["codice"] = 2 if (fermi or errori_non_fonte) else 0

    run_id = ultimo_run_controlli()
    r["controlli"] = {"run_id": run_id, **esito_controlli(run_id)}
    r["bloccanti"] = bloccanti(run_id)
    r["da_controllare"] = da_controllare(run_id)
    for riga in r["da_controllare"]:
        log.warning("%s%s", checks.DA_CONTROLLARE, riga)
    dopo = leggi_fotografia()
    for ramo in RAMI:
        r.setdefault("rami", {}).setdefault(ramo, {"esito": "non richiesto"})
        r["rami"][ramo]["votazioni_nuove"] = dopo[ramo]["votazioni"] - prima[ramo]["votazioni"]
        r["rami"][ramo]["votazioni_totali"] = dopo[ramo]["votazioni"]
        r["rami"][ramo]["ultimo_dato_prima"] = prima[ramo]["ultimo_dato"]
        r["rami"][ramo]["ultimo_dato"] = dopo[ramo]["ultimo_dato"]
    r["principali_nuove"] = sorted(set(dopo["principali"]) - set(prima["principali"]))
    r["principali_tolte"] = sorted(set(prima["principali"]) - set(dopo["principali"]))
    r["voti_totali"] = dopo["voti"]
    r["rami_fermi"] = fermi
    r["errori_non_fonte"] = errori_non_fonte
    # Un errore non della fonte durante il caricamento di un ramo può lasciare il database a metà (la cancellazione del
    # periodo non è in una sola transazione, D-18): in quel caso lo stato non si salva nella cache di Actions e la notte
    # dopo riparte dall'ultimo stato buono. Gli errori della fonte (D-29) arrivano prima di toccare il database.
    r["salva_stato"] = not errori_non_fonte

    con = db.connect(read_only=True)
    try:
        casi = scelte_editoriali.raccogli(con)
        ana = anagrafica(con)
    finally:
        con.close()
    r["anagrafica_prima_rilevazione"] = not stato.get("anagrafica")
    r["variazioni_anagrafica"] = variazioni_anagrafica(stato.get("anagrafica"), ana)
    stato["anagrafica"] = ana
    scrivi_stato(stato)
    r["scelte_editoriali"] = {k: len(v) for k, v in casi.items()}
    r["scelte_editoriali_chiavi"] = scelte_editoriali.chiavi(casi)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    (QA_DIR / "scelte_editoriali.md").write_text(
        scelte_editoriali.markdown(casi, config.SCELTE_EDITORIALI_DAL, datetime.now().strftime("%d/%m/%Y %H:%M")),
        encoding="utf-8")
    r["tempo_s"] = round(time.monotonic() - t0)
    r["fine"] = datetime.now().isoformat(timespec="seconds")
    return r["codice"], r


def riepilogo_markdown(r: dict[str, Any]) -> str:
    """Testo del summary della Action: solo fatti del run."""
    righe = [f"## Procedura notturna del {r['oggi']}", "",
             f"Finestra delle votazioni dal {r['since']}; parte settimanale: {'sì' if r['settimanale'] else 'no'}; "
             f"durata {r['tempo_s'] // 60} min {r['tempo_s'] % 60} s; codice di uscita {r['codice']}.", "",
             "| Ramo | Esito | Votazioni nuove | Totale | Ultimo dato (prima → dopo) | Ricontrollo | Tempo | Notti senza aggiornamento |",
             "|---|---|---|---|---|---|---|---|"]
    for ramo in RAMI:
        x = r["rami"].get(ramo, {})
        righe.append(f"| {ramo} | {x.get('esito')} | {x.get('votazioni_nuove')} | {x.get('votazioni_totali')} | "
                     f"{x.get('ultimo_dato_prima')} → {x.get('ultimo_dato')} | {x.get('ricontrollo', '—')} | "
                     f"{x.get('tempo_s', '—')} s | {r['notti_senza_aggiornamento'].get(ramo)} |")
    for ramo in RAMI:
        for e in r["rami"].get(ramo, {}).get("errori", []):
            righe.append(f"\n- errore {ramo}: `{e}`")
    if "atti_camera" in r:
        a = r["atti_camera"]
        righe += ["", f"Atti della Camera (settimanale): {a['esito']}, cache fino al {a['fino']}"
                  + (f", {a.get('richieste')} richieste, {a.get('righe')} righe" if a["esito"] == "ok" else f", {a.get('errore')}")]
        if "assegnazioni" in a:
            s = a["assegnazioni"]
            righe += [f"Assegnazioni alle commissioni della Camera: {s['esito']}"
                      + (f", {s.get('richieste')} richieste, {s.get('righe')} righe" if s["esito"] == "ok" else f", {s.get('errore')}")]
    righe += ["", "| Passo | Esito | Tempo |", "|---|---|---|"]
    righe += [f"| {p} | {x['esito']} | {x['tempo_s']} s |" for p, x in r["passi"].items()]
    c = r.get("controlli", {})
    righe += ["", f"Controlli (run {c.get('run_id')}): bloccanti {c.get('bloccante', 0)}, warning {c.get('warning', 0)}, "
                  f"info {c.get('info', 0)}. Righe di voto in totale: {r.get('voti_totali')}.",
              f"Votazioni principali nuove: {len(r['principali_nuove'])}"
              + (f" ({', '.join(r['principali_nuove'][:30])}{'…' if len(r['principali_nuove']) > 30 else ''})" if r['principali_nuove'] else "")
              + (f"; tolte: {len(r['principali_tolte'])}" if r["principali_tolte"] else "") + ".",
              "Scelte editoriali in attesa: " + ", ".join(f"{k} {v}" for k, v in r["scelte_editoriali"].items()) + ".",
              "Variazioni dell'anagrafica rispetto alla notte prima: "
              + ("prima rilevazione, nessun confronto" if r.get("anagrafica_prima_rilevazione")
                 else "; ".join(r.get("variazioni_anagrafica", [])) or "nessuna") + ".",
              f"Stato salvato per la notte dopo: {'sì' if r.get('salva_stato') else 'no (errore non della fonte: si riparte dallo stato precedente)'}.",
              f"Export pronto per la pubblicazione (se passano i test del workflow): {'sì' if r.get('pubblicare') else 'no (restano online i dati precedenti)'}."]
    if r.get("da_controllare"):
        righe += ["", f"**Dati pubblicati con {len(r['da_controllare'])} anomalie da controllare (D-168):**"]
        righe += [f"- {x}" for x in r["da_controllare"][:50]]
    if r.get("bloccanti"):
        righe += ["", "| Controllo bloccante | Anomalie | Esempi |", "|---|---|---|"]
        righe += [f"| {b['controllo']} | {b['n']} | " + "<br>".join(str(e).replace("|", "/")[:160] for e in b["esempi"]) + " |"
                  for b in r["bloccanti"]]
    for passo, x in r["passi"].items():
        if x["esito"] == "errore":
            righe.append(f"\nErrore nel passo {passo}: `{x['errore']}`")
    return "\n".join(righe) + "\n"


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    p = argparse.ArgumentParser(description="Procedura notturna (PIPE, D-131)")
    p.add_argument("--oggi", type=date.fromisoformat, help="data del run (default: oggi)")
    p.add_argument("--since", type=date.fromisoformat, help="inizio della finestra (default: oggi - 14 giorni)")
    p.add_argument("--settimanale", choices=("auto", "si", "no"), default="auto",
                   help="parte della domenica: auto = solo la domenica")
    p.add_argument("--ramo", choices=RAMI, help="un solo ramo (default: entrambi)")
    p.add_argument("--riepilogo", type=Path, default=QA_DIR / "notte.json")
    a = p.parse_args(argv)
    oggi = a.oggi or date.today()
    since = max(a.since or oggi - timedelta(days=config.NOTTE_GIORNI_VOTAZIONI), config.DATA_INIZIO_LEGISLATURA)
    settimanale = a.settimanale == "si" or (a.settimanale == "auto" and oggi.weekday() == config.NOTTE_GIORNO_SETTIMANALE)
    codice, r = esegui(oggi, since, settimanale, (a.ramo,) if a.ramo else RAMI)
    a.riepilogo.parent.mkdir(parents=True, exist_ok=True)
    a.riepilogo.write_text(json.dumps(r, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    a.riepilogo.with_suffix(".md").write_text(riepilogo_markdown(r), encoding="utf-8")
    log.info("riepilogo in %s (codice %d)", a.riepilogo, codice)
    return codice


if __name__ == "__main__":
    sys.exit(main())
