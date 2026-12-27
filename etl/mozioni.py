"""Mozioni della sezione a parte (D-70, prompt S2-06): numero, titolo e primo firmatario da fonte ufficiale.

Fonti (verifica dell'01/11/2026, docs/DATA_NOTES.md, "Mozioni: firmatari"):
- Camera: atti di indirizzo `ocd:aic` con dc:type "MOZIONE" (query `queries/camera/mozioni.rq`): `dc:identifier`
  ("1/00002"), `dc:title` (titolo ufficiale), `ocd:primo_firmatario` (URI del deputato) e `dc:creator` (nome come
  pubblicato), `dcterms:isReferencedBy` (testo). Lo stesso dataset della Camera pubblica anche le mozioni del Senato,
  con l'URI che finisce in `_S` e il link al testo con `ramo=senato`.
- Senato: `osr:SindacatoIspettivo` di tipo "Mozione" (query `queries/senato/mozioni.rq`): numero, data, link al testo e
  firmatari (`osr:iniziativa` -> `osr:presentatore`, `osr:senatore`). La fonte non indica quale firmatario è il primo:
  primo firmatario e titolo del Senato vengono dalla scheda `_S` di dati.camera.it, se c'è (D-71, punto 3); altrimenti
  NULL con il motivo. Nessun titolo nello SPARQL del Senato: senza scheda `_S` il sito mostra il numero.
Nessun testo da altre fonti. Le query usano la cache del client; se un endpoint non risponde e la cache manca, i campi
restano NULL con il motivo `fonte_non_raggiungibile`.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict

import duckdb

import sparql_client
from extract_votazioni import leggi_query

log = logging.getLogger("mozioni")

ETICHETTA = "Atto di indirizzo al Governo, non è una legge"  # D-70, testo fisso approvato
AIC_CAMERA = re.compile(r"/aic\.rdf/aic1_(\d+)_19$")
NUMERO_OGGETTO_CAMERA = re.compile(r"mozione n\.\s*1-(\d+)", re.IGNORECASE)
# Senato: numero nella forma ufficiale "1-00071" o "Mozione n. 62" (come principali.MOZIONE_SENATO)
NUMERO_SENATO_COMPLETO = re.compile(r"\b1-0*(\d+)\b")
NUMERO_SENATO_BREVE = re.compile(r"\bmozion\w*\s+n\.\s*\d+", re.IGNORECASE)
NUMERO_N = re.compile(r"\bn\.\s*(\d+)", re.IGNORECASE)


def numero(n: int) -> str:
    """Numero ufficiale della mozione: '1-00062'."""
    return f"1-{n:05d}"


def numero_votazione(ramo: str, atto_uris: list[str], oggetto: str | None) -> str | None:
    """Numero della mozione votata: Camera dal riferimento della fonte (ocd:rif_aic) o, senza riferimento, dal numero
    nell'oggetto ufficiale; Senato dal numero nell'oggetto. None se non c'è un solo numero."""
    if ramo == "camera":
        nums = {int(m.group(1)) for u in atto_uris if (m := AIC_CAMERA.search(u))}
        if not nums:
            nums = {int(n) for n in NUMERO_OGGETTO_CAMERA.findall(oggetto or "")}
    else:
        nums = {int(n) for n in NUMERO_SENATO_COMPLETO.findall(oggetto or "")}
        if not nums and (m := NUMERO_SENATO_BREVE.search(oggetto or "")):
            # ogni "n. <numero>" dopo la parola mozione: con due numeri diversi nessuna scelta
            nums = {int(n) for n in NUMERO_N.findall((oggetto or "")[m.start():])}
    return numero(nums.pop()) if len(nums) == 1 else None


def _numero_aic(identificativo: str | None) -> str | None:
    m = re.fullmatch(r"1/0*(\d+)", (identificativo or "").strip())
    return numero(int(m.group(1))) if m else None


def schede_camera(righe: list[dict]) -> dict[tuple[str, str], dict]:
    """(ramo, numero) -> scheda dalla fonte Camera: ramo 'senato' per gli URI `_S`. Più righe per lo stesso atto
    (più valori dello stesso campo) si uniscono senza sceglierne uno: se i valori differiscono il campo resta NULL."""
    per_atto: dict[str, list[dict]] = defaultdict(list)
    for r in righe:
        per_atto[r["aic"]].append(r)
    out: dict[tuple[str, str], dict] = {}
    for uri, rs in per_atto.items():
        num = _numero_aic(rs[0].get("identificativo"))
        if num is None:
            continue
        ramo = "senato" if uri.endswith("_S") else "camera"

        def unico(campo: str) -> str | None:
            valori = {r.get(campo) for r in rs if r.get(campo)}
            return valori.pop() if len(valori) == 1 else None

        scheda = {"atto_uri": uri, "titolo": unico("titolo"), "primo_firmatario_uri": unico("primo_firmatario"),
                  "primo_firmatario_testo": unico("creatore"), "testo_uri": unico("testo")}
        if (ramo, num) in out:  # due atti con lo stesso numero: nessuna scelta
            out[(ramo, num)] = {"atto_uri": None, "titolo": None, "primo_firmatario_uri": None,
                                "primo_firmatario_testo": None, "testo_uri": None, "ambiguo": True}
        else:
            out[(ramo, num)] = scheda
    return out


def schede_senato(righe: list[dict]) -> dict[str, list[dict]]:
    """numero -> atti del Senato con quel numero (la fonte può pubblicare più atti con lo stesso numero, es. testo 2),
    ciascuno con data, link al testo e firmatari come pubblicati."""
    atti: dict[str, dict] = {}
    for r in righe:
        num = re.fullmatch(r"1-0*(\d+)", r.get("numero", "").strip())
        if not num:
            continue
        a = atti.setdefault(r["s"], {"atto_uri": r["s"], "numero": numero(int(num.group(1))), "data": r.get("data"),
                                     "testo_uri": r.get("testo"), "firmatari": {}})
        if r.get("iniziativa") and r.get("presentatore"):
            a["firmatari"][r["iniziativa"]] = {"testo": r["presentatore"], "senatore_uri": r.get("senatore")}
    out: dict[str, list[dict]] = defaultdict(list)
    for a in sorted(atti.values(), key=lambda a: a["atto_uri"]):
        a["firmatari"] = sorted(a["firmatari"].values(), key=lambda f: f["testo"])
        out[a["numero"]].append(a)
    return out


def _query(ramo: str, refresh: bool) -> list[dict] | None:
    try:
        return sparql_client.paginate(ramo, leggi_query(ramo, "mozioni.rq"), refresh=refresh)
    except sparql_client.SparqlError as exc:
        log.warning("mozioni %s: fonte non raggiungibile (%s): campi NULL con motivo", ramo, exc)
        return None


def mozioni(con: duckdb.DuckDBPyConnection, refresh: bool = False) -> list[dict]:
    """Una riga per mozione votata (sezione 'mozione', D-70), con le sue votazioni. Solo campi ufficiali."""
    voti = con.execute("""
        SELECT v.id, v.ramo, v.data, v.oggetto, v.esito, v.favorevoli, v.contrari, v.astenuti, v.modalita, v.fonte_uri,
               coalesce(list(va.atto_uri) FILTER (WHERE va.atto_uri IS NOT NULL), [])
        FROM votazione v LEFT JOIN votazione_atto va ON va.votazione_id = v.id
        WHERE v.sezione = 'mozione' GROUP BY ALL ORDER BY v.data, v.id""").fetchall()
    righe_camera, righe_senato = _query("camera", refresh), _query("senato", refresh)
    camera = schede_camera(righe_camera) if righe_camera is not None else None
    senato = schede_senato(righe_senato) if righe_senato is not None else None
    persone = dict(con.execute("SELECT uri_camera, id FROM persona WHERE uri_camera IS NOT NULL").fetchall())

    per_mozione: dict[tuple[str, str | None], list] = defaultdict(list)
    for v in voti:
        num = numero_votazione(v[1], v[10], v[3])
        per_mozione[(v[1], num if num else f"senza_numero_{v[0]}")].append(v)

    out = []
    for (ramo, num), vs in sorted(per_mozione.items()):
        senza_numero = num.startswith("senza_numero_")
        m = {"id": f"{ramo}_mozione_{num}" if not senza_numero else f"{ramo}_mozione_{vs[0][0]}",
             "ramo": ramo, "numero": None if senza_numero else num, "titolo": None, "titolo_fonte_uri": None,
             "primo_firmatario": None, "primo_firmatario_persona_id": None, "primo_firmatario_fonte_uri": None,
             "motivo_primo_firmatario": None, "testo_uri": None, "atti_fonte_uri": [], "firmatari": [],
             "etichetta": ETICHETTA,
             "votazioni": [{"id": v[0], "data": v[2], "oggetto": v[3], "esito": v[4], "favorevoli": v[5],
                            "contrari": v[6], "astenuti": v[7], "modalita": v[8], "fonte_uri": v[9]} for v in vs]}
        if senza_numero:
            m["motivo_primo_firmatario"] = "numero_non_riconosciuto"
            out.append(m)
            continue
        sc = camera.get((ramo, num)) if camera is not None else None
        if ramo == "camera":
            if camera is None:
                m["motivo_primo_firmatario"] = "fonte_non_raggiungibile"
            elif sc is None or sc.get("ambiguo"):
                m["motivo_primo_firmatario"] = "dato_non_disponibile"
            else:
                m.update(titolo=sc["titolo"], titolo_fonte_uri=sc["atto_uri"], testo_uri=sc["testo_uri"],
                         atti_fonte_uri=[sc["atto_uri"]])
                if sc["primo_firmatario_testo"]:
                    m.update(primo_firmatario=sc["primo_firmatario_testo"], primo_firmatario_fonte_uri=sc["atto_uri"],
                             primo_firmatario_persona_id=persone.get(sc["primo_firmatario_uri"]))
                else:
                    m["motivo_primo_firmatario"] = "dato_non_disponibile"
        else:
            atti = senato.get(num, []) if senato is not None else []
            if atti:
                m["atti_fonte_uri"] = [a["atto_uri"] for a in atti]
                m["testo_uri"] = atti[-1]["testo_uri"] if len(atti) == 1 else None
                m["firmatari"] = [{"atto_uri": a["atto_uri"], "data_presentazione": a["data"], "testo_uri": a["testo_uri"],
                                   "firmatari": a["firmatari"]} for a in atti]
            # il Senato non indica il primo firmatario: si usa la scheda `_S` di dati.camera.it, se c'è
            if camera is None and senato is None:
                m["motivo_primo_firmatario"] = "fonte_non_raggiungibile"
            elif sc is not None and not sc.get("ambiguo") and sc["primo_firmatario_testo"]:
                m.update(primo_firmatario=sc["primo_firmatario_testo"], primo_firmatario_fonte_uri=sc["atto_uri"],
                         titolo=sc["titolo"], titolo_fonte_uri=sc["atto_uri"] if sc["titolo"] else None)
            else:
                m["motivo_primo_firmatario"] = "primo_firmatario_non_indicato_dalla_fonte"
        out.append(m)
    return out
