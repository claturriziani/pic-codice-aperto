"""Estrazione degli atti (T2.1): progetti di legge della Camera e ddl del Senato, firmatari,
assegnazioni alle commissioni, descrittori TESEO e collegamenti votazione -> atto del Senato.

- Camera: SOLO dalla cache scritta dallo step `atti-cache` (25/10/2026). Nessuna richiesta: una pagina
  che manca in cache è un errore (CacheMancanteError), mai un fallback sulla rete (prudenza S2-01).
- Senato: query per trimestre di presentazione (la paginazione con OFFSET dà 500, D-24) o per anno di
  seduta; tutte con la cache del client SPARQL (almeno 2 s tra le richieste).
"""

from __future__ import annotations

import json
import logging
from datetime import date

import config
import sparql_client
from extract_votazioni import anni, leggi_query
from step_atti_cache import PAGE_SIZE, QUERIES as QUERIES_CAMERA, QUERIES_ASSEGNAZIONI, QUERY_ORGANI, mesi

log = logging.getLogger("extract_atti")


DOCUMENTI_PAGINA = 5000  # sotto il tetto di 10.000 righe del server


class CacheMancanteError(RuntimeError):
    """Una pagina della Camera non è in cache: si rilancia `atti-cache`, non si interroga la fonte da qui."""


def _righe_cache(fonte: str, sparql: str) -> list[dict]:
    path = sparql_client.cache_path(fonte, sparql_client._normalize(sparql))
    if not path.exists():
        raise CacheMancanteError(f"{fonte}: pagina non in cache ({path.name})")
    data = json.loads(path.read_text(encoding="utf-8"))
    return [{k: v["value"] for k, v in b.items()} for b in data["results"]["bindings"]]


def camera_da_cache(da: date | None = None, a: date | None = None) -> dict[str, list[dict]]:
    """Righe di atti.rq, atti_firmatari.rq e atti_stati.rq per [da, a], lette solo dalla cache.

    Le finestre e le pagine sono quelle dello step `atti-cache`: [da, a] deve essere l'intervallo usato
    nello scaricamento (default: inizio legislatura .. config.atti_camera_cache_fino()).
    """
    da = da or config.DATA_INIZIO_LEGISLATURA
    a = a or config.atti_camera_cache_fino()
    out: dict[str, list[dict]] = {f: [] for f in QUERIES_CAMERA}
    for inizio, fine in mesi(da, a):
        for file in QUERIES_CAMERA:
            q_mese = (leggi_query("camera", file)
                      .replace("{da}", inizio.strftime("%Y%m%d")).replace("{a}", fine.strftime("%Y%m%d")))
            offset = 0
            while True:
                righe = _righe_cache("camera", q_mese.replace("{limit}", str(PAGE_SIZE)).replace("{offset}", str(offset)))
                out[file] += righe
                if len(righe) < PAGE_SIZE:
                    break
                offset += PAGE_SIZE
    log.info("atti Camera dalla cache (%s..%s): %s", da, a, {f: len(r) for f, r in out.items()})
    return out


def camera_assegnazioni_da_cache(da: date | None = None, a: date | None = None) -> dict[str, list[dict]]:
    """Assegnazioni alle commissioni della Camera (D-58 punto 2) e nomi degli organi, solo dalla cache scritta da
    step_atti_cache.scarica_assegnazioni, sulle stesse finestre di `camera_da_cache`.

    Tutto o niente: se manca anche una sola pagina (per esempio sul runner, prima del primo scaricamento completo) si
    restituiscono liste vuote e il numero di pagine mancanti, così nessun atto ha una commissione parziale e la lettura
    degli atti non si ferma."""
    da = da or config.DATA_INIZIO_LEGISLATURA
    a = a or config.atti_camera_cache_fino()
    righe: list[dict] = []
    mancanti = 0
    for inizio, fine in mesi(da, a):
        q_mese = (leggi_query("camera", QUERIES_ASSEGNAZIONI[0])
                  .replace("{da}", inizio.strftime("%Y%m%d")).replace("{a}", fine.strftime("%Y%m%d")))
        offset = 0
        while True:
            try:
                pagina = _righe_cache("camera", q_mese.replace("{limit}", str(PAGE_SIZE)).replace("{offset}", str(offset)))
            except CacheMancanteError:
                mancanti += 1
                break
            righe += pagina
            if len(pagina) < PAGE_SIZE:
                break
            offset += PAGE_SIZE
    try:
        organi = _righe_cache("camera", leggi_query("camera", QUERY_ORGANI))
    except CacheMancanteError:
        organi, mancanti = [], mancanti + 1
    if mancanti:
        log.warning("assegnazioni Camera: %d pagine non in cache (%s..%s), nessuna assegnazione caricata", mancanti, da, a)
        return {"assegnazioni": [], "organi": [], "pagine_mancanti": mancanti}
    log.info("assegnazioni Camera dalla cache (%s..%s): %d righe, %d organi", da, a, len(righe), len(organi))
    return {"assegnazioni": righe, "organi": organi, "pagine_mancanti": 0}


def trimestri(da: date, a: date) -> list[tuple[date, date]]:
    """Trimestri solari interi che coprono [da, a] (le finestre delle query Senato in cache dallo spike)."""
    out = []
    anno, trim = da.year, (da.month - 1) // 3
    while date(anno, trim * 3 + 1, 1) <= a:
        inizio = date(anno, trim * 3 + 1, 1)
        fine = date(anno + (trim == 3), (trim * 3 + 3) % 12 + 1, 1)
        out.append((inizio, date.fromordinal(fine.toordinal() - 1)))
        anno, trim = anno + (trim == 3), (trim + 1) % 4
    return out


def _query_senato(file: str, da: date, a: date, refresh: bool) -> list[dict]:
    q = leggi_query("senato", file).replace("{da}", da.isoformat()).replace("{a}", a.isoformat())
    righe = sparql_client.query("senato", q, refresh=refresh)
    if len(righe) >= config.SPARQL_SERVER_MAX_ROWS:
        raise RuntimeError(f"senato {file} {da}..{a}: {len(righe)} righe, risposta troncata dal server")
    return righe


def senato(refresh: bool = False, a: date | None = None, aggiorna: dict[str, date] | None = None) -> dict[str, list[dict]]:
    """ddl (tutte le fasi, anche quelle della Camera pubblicate dal Senato), firmatari, assegnazioni,
    TESEO (livello Generale) per trimestre di presentazione, collegamenti votazione -> atto per anno.

    `aggiorna` (procedura notturna, D-131): file .rq -> data; si rileggono dalla fonte, invece che dalla cache, le
    finestre di quel file che finiscono in quella data o dopo (`ddl.rq` e `documenti.rq`, senza finestre: per intero)."""
    aggiorna = aggiorna or {}

    def rif(file: str, fine: date | None = None) -> bool:
        return refresh or (file in aggiorna and (fine is None or fine >= aggiorna[file]))

    a = a or date(date.today().year, 12, 31)
    finestre = trimestri(date(config.DATA_INIZIO_LEGISLATURA.year, 1, 1), a)
    out: dict[str, list[dict]] = {"ddl": sparql_client.query("senato", leggi_query("senato", "ddl.rq"), refresh=rif("ddl.rq"))}
    for chiave, file in (("firmatari", "ddl_firmatari.rq"), ("assegnazioni", "ddl_assegnazioni.rq"),
                         ("teseo", "ddl_teseo.rq")):
        out[chiave] = [r for inizio, fine in finestre for r in _query_senato(file, inizio, fine, rif(file, fine))]
    out["votazioni_atti"] = [r for inizio, fine in anni(config.DATA_INIZIO_LEGISLATURA, a)
                             for r in _query_senato("votazioni_atti.rq", date(inizio.year, 1, 1),
                                                    date(inizio.year, 12, 31),
                                                    rif("votazioni_atti.rq", date(inizio.year, 12, 31)))]
    # documenti della XIX (osr:Documento: numero romano, numero, tipo, titolo), per i collegamenti `documento_senato` (D-70)
    # a pagine (oltre 9.000 documenti dall'11/11/2026, PIPE): ORDER BY ?d, pagine da DOCUMENTI_PAGINA righe
    out["documenti"] = []
    offset = 0
    while True:
        q = (leggi_query("senato", "documenti.rq").replace("{limit}", str(DOCUMENTI_PAGINA))
             .replace("{offset}", str(offset)))
        pagina = sparql_client.query("senato", q, refresh=rif("documenti.rq"))
        out["documenti"] += pagina
        if len(pagina) < DOCUMENTI_PAGINA:
            break
        offset += DOCUMENTI_PAGINA
    log.info("atti Senato: %s", {k: len(v) for k, v in out.items()})
    return out
