"""Step `atti-cache` (T2.1, parte 1): scarica in data/raw/camera/ gli atti della Camera, senza trasformarli.

Prudenza S2-01: query `atti.rq`, `atti_firmatari.rq`, `atti_stati.rq` per mese di presentazione e a pagine; almeno 1 s tra le richieste
(config.SPARQL_DELAY); un solo tentativo per richiesta, stop al primo errore (403, 502, timeout…).
Riprendibile: ogni pagina già in cache si rilegge da disco senza richieste, quindi rilanciare lo
step riparte dalla prima pagina mancante.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

import config
import sparql_client
from extract_votazioni import leggi_query

log = logging.getLogger("atti_cache")

PAGE_SIZE = 5000  # sotto il tetto di 10000 righe del server
QUERIES = ("atti.rq", "atti_firmatari.rq", "atti_stati.rq")
QUERIES_ASSEGNAZIONI = ("atti_assegnazioni.rq",)  # D-58 punto 2, 12/11/2026
QUERY_ORGANI = "commissioni_denominazioni.rq"


def mesi(da: date, a: date) -> list[tuple[date, date]]:
    """Finestre mensili [inizio, fine] che coprono [da, a], estremi inclusi."""
    out = []
    inizio = da
    while inizio <= a:
        primo_succ = (inizio.replace(day=1) + timedelta(days=32)).replace(day=1)
        fine = min(primo_succ - timedelta(days=1), a)
        out.append((inizio, fine))
        inizio = fine + timedelta(days=1)
    return out


def scarica(da: date, a: date, files: tuple[str, ...] = QUERIES, refresh: bool = False) -> dict[str, int]:
    """Mette in cache tutte le pagine delle query `files` per [da, a]. Solleva al primo errore della fonte.
    Con `refresh` rilegge dalla fonte anche le pagine già in cache (procedura notturna, D-131)."""
    tot = {"righe": 0, "pagine": 0, "richieste": 0}
    finestre = mesi(da, a)
    for i, (inizio, fine) in enumerate(finestre, start=1):
        for file in files:
            template = leggi_query("camera", file)
            q_mese = template.replace("{da}", inizio.strftime("%Y%m%d")).replace("{a}", fine.strftime("%Y%m%d"))
            offset = righe = 0
            while True:
                q = q_mese.replace("{limit}", str(PAGE_SIZE)).replace("{offset}", str(offset))
                try:
                    rows, da_cache = sparql_client.query_una_volta("camera", q, refresh=refresh)
                except sparql_client.SparqlError:
                    log.error("stop a %s, %s..%s, offset %d (mese %d/%d): rilanciare lo step per riprendere da qui",
                              file, inizio, fine, offset, i, len(finestre))
                    raise
                tot["pagine"] += 1
                tot["richieste"] += not da_cache
                righe += len(rows)
                if len(rows) < PAGE_SIZE:
                    break
                offset += PAGE_SIZE
            tot["righe"] += righe
            log.info("mese %d/%d %s..%s %s: %d righe", i, len(finestre), inizio, fine, file, righe)
    log.info("atti Camera in cache: %d righe, %d pagine, %d nuove richieste", tot["righe"], tot["pagine"], tot["richieste"])
    return tot


def scarica_assegnazioni(a: date, refresh_da: date | None = None) -> dict[str, int]:
    """Assegnazioni alle commissioni (D-58 punto 2): `atti_assegnazioni.rq` sulle stesse finestre mensili degli atti
    (inizio legislatura .. `a`) e `commissioni_denominazioni.rq` (nomi degli organi). Le pagine già in cache non si
    richiedono; con `refresh_da` si rileggono dalla fonte le finestre dal mese di `refresh_da` in poi e le denominazioni.
    Separato da QUERIES: una pagina mancante delle assegnazioni non ferma la lettura degli atti
    (extract_atti.camera_assegnazioni_da_cache). Solleva al primo errore della fonte."""
    da = config.DATA_INIZIO_LEGISLATURA
    soglia = max(da, refresh_da.replace(day=1)) if refresh_da else None
    parti = []
    if soglia is None:
        parti.append(scarica(da, a, files=QUERIES_ASSEGNAZIONI))
    else:
        if soglia > da:
            parti.append(scarica(da, soglia - timedelta(days=1), files=QUERIES_ASSEGNAZIONI))
        parti.append(scarica(soglia, a, files=QUERIES_ASSEGNAZIONI, refresh=True))
    tot = {k: sum(p[k] for p in parti) for k in ("righe", "pagine", "richieste")}
    organi, da_cache = sparql_client.query_una_volta("camera", leggi_query("camera", QUERY_ORGANI), refresh=soglia is not None)
    tot["pagine"] += 1
    tot["richieste"] += not da_cache
    tot["organi"] = len(organi)
    log.info("assegnazioni Camera in cache: %s", tot)
    return tot


def inizio_aggiornamento(oggi: date, giorni: int) -> date:
    """Primo giorno del mese che contiene `oggi - giorni` (mai prima dell'inizio della legislatura): così le finestre
    mensili riscaricate coincidono con quelle che `extract_atti.camera_da_cache` legge (mesi dall'inizio legislatura)."""
    return max(config.DATA_INIZIO_LEGISLATURA, (oggi - timedelta(days=giorni)).replace(day=1))


def aggiorna_ultimi(oggi: date, giorni: int) -> dict[str, int]:
    """Procedura notturna (D-131): riscarica dalla fonte le finestre mensili degli ultimi `giorni` (dal primo del mese)
    fino a `oggi`, poi scrive `oggi` come ultimo giorno della cache. Al primo errore solleva e il file di stato non cambia,
    quindi la lettura dalla cache resta quella dello scaricamento precedente."""
    tot = scarica(inizio_aggiornamento(oggi, giorni), oggi, refresh=True)
    config.ATTI_CAMERA_FINO_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.ATTI_CAMERA_FINO_FILE.write_text(oggi.isoformat() + "\n", encoding="utf-8")
    return tot


def esegui(args) -> dict[str, int]:
    if args.rami != ["camera"]:
        raise ValueError("atti-cache: per ora solo --ramo camera")
    da = args.since or config.DATA_INIZIO_LEGISLATURA
    a = args.fino or date.today()
    return scarica(da, a)
