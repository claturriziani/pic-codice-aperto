"""Client SPARQL per gli endpoint di Camera e Senato.

- throttling per fonte (delay minimo tra richieste, da config/.env)
- retry con backoff esponenziale su errori di rete, timeout, 429 e 5xx
- cache su disco: data/raw/<fonte>/<sha1>.json (risposta) + <sha1>.rq (query)
- paginazione LIMIT/OFFSET con pagine < 10000 righe
- query per intervallo di date, divise a metà se la risposta arriva al tetto

Note sugli endpoint (vedi docs/DATA_NOTES.md):
- il WAF del Senato rifiuta le POST (403): si usa sempre GET;
- entrambi i Virtuoso troncano a 10000 righe senza segnalarlo: una risposta che
  arriva al tetto è un errore (TroncamentoError), mai un risultato.

Uso da riga di comando: `uv run etl/sparql_client.py --test`
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import logging
import re
import sys
import threading
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

import httpx
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

import config

Fonte = Literal["camera", "senato"]

log = logging.getLogger("sparql")
logging.getLogger("httpx").setLevel(logging.WARNING)  # un log per richiesta basta il nostro

# Tetto di righe per risposta osservato su entrambi gli endpoint (Virtuoso ResultSetMaxRows).
SERVER_MAX_ROWS = config.SPARQL_SERVER_MAX_ROWS

_last_request: dict[str, float] = {}
_locks: dict[str, threading.Lock] = {f: threading.Lock() for f in config.SPARQL_ENDPOINTS}
_client: httpx.Client | None = None
# ultima risposta HTTP per fonte, in breve: va nei log quando una risposta è vuota o in errore (D-178)
ultima_risposta: dict[str, str] = {}
_richieste = itertools.count(1)  # rende diversa ogni variante_senza_copia anche nello stesso istante

# intestazioni utili a capire da dove arriva una risposta (server, proxy, stato di Virtuoso)
_INTESTAZIONI_DIAGNOSI = ("server", "via", "x-cache", "x-sql-state", "x-sql-message", "x-sparql-default-graph",
                          "x-exec-milliseconds", "x-exec-db-activity", "content-length", "retry-after", "date")


def diagnosi(resp: httpx.Response, durata: float | None = None) -> str:
    """Descrizione breve di una risposta HTTP: codice, tipo, dimensione, intestazioni utili, inizio del testo."""
    intest = {k: resp.headers[k] for k in _INTESTAZIONI_DIAGNOSI if k in resp.headers}
    testo = resp.content[:300].decode("utf-8", errors="replace").replace("\n", " ")
    tempo = f", {durata:.2f}s" if durata is not None else ""
    return (f"HTTP {resp.status_code}{tempo}, {resp.headers.get('content-type', '?')}, {len(resp.content)} byte, "
            f"intestazioni {intest}, inizio: {testo!r}")


class SparqlError(RuntimeError):
    """Errore non recuperabile (query malformata, 4xx diverso da 429, risposta non JSON)."""


class TroncamentoError(SparqlError):
    """La risposta ha raggiunto il tetto di righe del server: è probabilmente troncata."""


class WafBloccoError(SparqlError):
    """403 con pagina HTML (WAF): ban temporaneo o regola sulla query, da distinguere (D-25)."""


def _http() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(
            timeout=config.SPARQL_TIMEOUT,
            headers={
                "Accept": "application/sparql-results+json",
                "User-Agent": config.USER_AGENT,
            },
            follow_redirects=True,
        )
    return _client


def _check_fonte(fonte: str) -> None:
    if fonte not in config.SPARQL_ENDPOINTS:
        raise ValueError(f"fonte sconosciuta: {fonte!r} (attese: {list(config.SPARQL_ENDPOINTS)})")


def _normalize(sparql: str) -> str:
    return sparql.strip()


def cache_key(sparql: str) -> str:
    return hashlib.sha1(_normalize(sparql).encode("utf-8")).hexdigest()


def cache_path(fonte: str, sparql: str) -> Path:
    return config.RAW_DIR / fonte / f"{cache_key(sparql)}.json"


def _throttle(fonte: str) -> None:
    """Attende fino a che è passato il delay minimo dall'ultima richiesta alla fonte."""
    wait = _last_request.get(fonte, 0.0) + config.SPARQL_DELAY[fonte] - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_request[fonte] = time.monotonic()


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code == 429 or code >= 500
    return isinstance(exc, (httpx.TransportError, json.JSONDecodeError))


@retry(
    retry=retry_if_exception(_is_retryable),
    wait=wait_exponential(multiplier=2, min=2, max=120),
    stop=stop_after_attempt(config.SPARQL_MAX_RETRIES),
    before_sleep=before_sleep_log(log, logging.WARNING),
    reraise=True,
)
def _fetch(fonte: str, sparql: str) -> dict:
    with _locks[fonte]:
        _throttle(fonte)
        t0 = time.monotonic()
        resp = _http().get(config.SPARQL_ENDPOINTS[fonte], params={"query": sparql})
    ultima_risposta[fonte] = diagnosi(resp, time.monotonic() - t0)
    log.debug("%s | %s", fonte, ultima_risposta[fonte])
    if resp.status_code >= 400:
        log.warning("%s: risposta in errore: %s", fonte, ultima_risposta[fonte])
    if resp.status_code == 403 and "html" in resp.headers.get("content-type", ""):
        raise WafBloccoError(f"{fonte}: HTTP 403 dal WAF: {resp.text[:200]}")
    if resp.status_code >= 400:
        if _is_retryable(httpx.HTTPStatusError("", request=resp.request, response=resp)):
            resp.raise_for_status()
        raise SparqlError(f"{fonte}: HTTP {resp.status_code}: {resp.text[:500]}")
    if "json" not in resp.headers.get("content-type", ""):
        raise SparqlError(f"{fonte}: risposta non JSON ({resp.headers.get('content-type')}): {resp.text[:300]}")
    return resp.json()


ASK_VUOTA = "ASK {}"


def _fetch_con_pausa_waf(fonte: str, sparql: str) -> dict:
    """`_fetch` con la gestione del ban temporaneo del WAF (D-25).

    Su un 403 HTML si prova `ASK {}`: se anche questa è bloccata è un ban per frequenza o
    carico, quindi pausa lunga e ripresa (fino a config.WAF_MAX_PAUSE volte); se passa,
    il 403 riguarda la query (es. HAVING) ed è un errore non recuperabile (D-17).
    """
    pause = 0
    while True:
        try:
            return _fetch(fonte, sparql)
        except WafBloccoError:
            if sparql.strip() != ASK_VUOTA:
                try:
                    _fetch(fonte, ASK_VUOTA)
                except WafBloccoError:
                    pass
                else:
                    raise SparqlError(f"{fonte}: la query riceve 403 dal WAF ma l'endpoint risponde: regola sulla query") from None
            if pause >= config.WAF_MAX_PAUSE:
                raise
            pause += 1
            log.warning("%s: ban temporaneo del WAF, pausa di %d s (%d/%d)", fonte, config.WAF_PAUSA, pause, config.WAF_MAX_PAUSE)
            time.sleep(config.WAF_PAUSA)


def risponde(fonte: str) -> bool:
    """Vero se l'endpoint risponde ora a una query minima, saltando le copie di CloudFront (D-179). Mai in cache."""
    try:
        _fetch(fonte, variante_senza_copia(ASK_VUOTA))
    except (SparqlError, httpx.HTTPError, json.JSONDecodeError):
        return False
    return True


def _flatten(data: dict) -> list[dict]:
    """Bindings SPARQL -> lista di dict {variabile: valore}. Variabili non legate = assenti (non None)."""
    return [{k: v["value"] for k, v in b.items()} for b in data["results"]["bindings"]]


def variante_senza_copia(sparql: str) -> str:
    """La stessa query con un commento in fondo che cambia a ogni richiesta (D-178).

    Il Senato risponde attraverso CloudFront, che conserva copie delle risposte per URL: il 27/12/2026 i runner di GitHub
    hanno ricevuto per ore una copia vuota della query dei mandati, mentre dal Mac arrivava una copia piena. Un URL
    diverso salta la copia e arriva al server. Il commento non cambia il risultato né la chiave della cache su disco."""
    return f"{sparql}\n# richiesta {time.time_ns()}-{next(_richieste)}"


def query(fonte: Fonte, sparql: str, refresh: bool = False, senza_copia: bool = False) -> list[dict]:
    """Esegue una SELECT su `fonte` e restituisce le righe come dict di stringhe.

    La risposta grezza è salvata in cache e riusata, salvo refresh=True. Con `senza_copia` la richiesta salta le copie
    della rete di distribuzione davanti all'endpoint (variante_senza_copia); la cache su disco resta quella della query.
    """
    _check_fonte(fonte)
    sparql = _normalize(sparql)
    path = cache_path(fonte, sparql)
    t0 = time.monotonic()

    if path.exists() and not refresh:
        data = json.loads(path.read_text(encoding="utf-8"))
        hit = True
        if len(data["results"]["bindings"]) >= SERVER_MAX_ROWS:
            raise TroncamentoError(f"{fonte}: la cache {path.name} contiene una risposta al tetto: va cancellata")
    else:
        data = _fetch_con_pausa_waf(fonte, variante_senza_copia(sparql) if senza_copia else sparql)
        n = len(data["results"]["bindings"])
        if n == 0:
            log.warning("%s: risposta senza righe: %s", fonte, ultima_risposta.get(fonte))
        if n >= SERVER_MAX_ROWS:
            # non si salva in cache: una risposta troncata non deve mai essere riusata
            raise TroncamentoError(f"{fonte}: {n} righe = tetto del server ({SERVER_MAX_ROWS}), risposta troncata")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
        path.with_suffix(".rq").write_text(sparql + "\n", encoding="utf-8")
        hit = False

    rows = _flatten(data)
    log.info(
        "%s | %d righe | %.2fs | cache %s | %s",
        fonte, len(rows), time.monotonic() - t0, "hit" if hit else "miss", path.stem[:10],
    )
    return rows


def query_una_volta(fonte: Fonte, sparql: str, refresh: bool = False) -> tuple[list[dict], bool]:
    """Come `query`, ma con un solo tentativo: nessun retry, nessuna pausa WAF (prudenza S2-01).

    Qualunque risposta diversa da 200 JSON solleva SparqlError (WafBloccoError sul 403 HTML):
    il chiamante si ferma. Restituisce (righe, da_cache). Con `refresh` la cache non si legge (si riscrive).
    """
    _check_fonte(fonte)
    sparql = _normalize(sparql)
    path = cache_path(fonte, sparql)
    if path.exists() and not refresh:
        return query(fonte, sparql), True
    with _locks[fonte]:
        _throttle(fonte)
        t0 = time.monotonic()
        try:
            resp = _http().get(config.SPARQL_ENDPOINTS[fonte], params={"query": sparql})
        except httpx.TransportError as exc:
            raise SparqlError(f"{fonte}: {type(exc).__name__}: {exc}") from exc
    log.info("%s | HTTP %d | %.2fs", fonte, resp.status_code, time.monotonic() - t0)
    if resp.status_code == 403:
        raise WafBloccoError(f"{fonte}: HTTP 403: {resp.text[:200]}")
    if resp.status_code != 200 or "json" not in resp.headers.get("content-type", ""):
        raise SparqlError(f"{fonte}: HTTP {resp.status_code} ({resp.headers.get('content-type')}): {resp.text[:300]}")
    data = resp.json()
    n = len(data["results"]["bindings"])
    if n >= SERVER_MAX_ROWS:
        raise TroncamentoError(f"{fonte}: {n} righe = tetto del server ({SERVER_MAX_ROWS}), risposta troncata")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    path.with_suffix(".rq").write_text(sparql + "\n", encoding="utf-8")
    return _flatten(data), False


def query_per_intervallo(
    fonte: Fonte,
    sparql_template: str,
    da: date,
    a: date,
    max_giorni: int | None = None,
    refresh: bool = False,
) -> list[dict]:
    """Esegue il template sull'intervallo [da, a] (estremi inclusi).

    Il template contiene i segnaposto `{da}` e `{a}` (date ISO AAAA-MM-GG). Con `max_giorni`
    l'intervallo è prima diviso in finestre di al massimo quel numero di giorni (per i voti
    individuali: config.VOTI_MAX_GIORNI_PER_QUERY). Se una finestra arriva al tetto del
    server, viene divisa a metà e ripetuta; se è già un solo giorno, l'ETL si ferma.
    """
    if "{da}" not in sparql_template or "{a}" not in sparql_template:
        raise ValueError("il template deve contenere i segnaposto {da} e {a}")
    if da > a:
        raise ValueError(f"intervallo vuoto: {da} > {a}")

    finestre: list[tuple[date, date]] = []
    passo = timedelta(days=max_giorni) if max_giorni else (a - da) + timedelta(days=1)
    inizio = da
    while inizio <= a:
        fine = min(inizio + passo - timedelta(days=1), a)
        finestre.append((inizio, fine))
        inizio = fine + timedelta(days=1)

    out: list[dict] = []
    for inizio, fine in finestre:
        out.extend(_query_intervallo_divisibile(fonte, sparql_template, inizio, fine, refresh))
    return out


def _query_intervallo_divisibile(fonte: Fonte, template: str, da: date, a: date, refresh: bool) -> list[dict]:
    sparql = template.replace("{da}", da.isoformat()).replace("{a}", a.isoformat())
    try:
        return query(fonte, sparql, refresh=refresh)
    except TroncamentoError:
        if da == a:
            raise TroncamentoError(
                f"{fonte}: anche il solo giorno {da} arriva al tetto di {SERVER_MAX_ROWS} righe; "
                "la richiesta non si può dividere ulteriormente per data (serve una query per seduta/votazione)"
            ) from None
        meta = da + (a - da) // 2
        log.warning("%s: %s..%s al tetto, divido in %s..%s e %s..%s", fonte, da, a, da, meta, meta + timedelta(days=1), a)
        return (
            _query_intervallo_divisibile(fonte, template, da, meta, refresh)
            + _query_intervallo_divisibile(fonte, template, meta + timedelta(days=1), a, refresh)
        )


_LIMIT_RE = re.compile(r"\b(LIMIT|OFFSET)\s+\d+", re.IGNORECASE)


def paginate(
    fonte: Fonte,
    sparql_template: str,
    page_size: int = config.SPARQL_PAGE_SIZE,
    refresh: bool = False,
    max_pages: int | None = None,
) -> list[dict]:
    """Esegue la query a pagine con LIMIT/OFFSET finché una pagina torna incompleta.

    Il template può contenere i segnaposto `{limit}` e `{offset}` (per pagine dentro
    subquery); altrimenti LIMIT/OFFSET vengono aggiunti in coda. Il template deve avere
    un ORDER BY, altrimenti Virtuoso non garantisce pagine stabili.
    Le pagine restano sotto il tetto del server; se una pagina lo raggiunge comunque
    (es. join che moltiplica le righe di una subquery) la paginazione si ferma con
    TroncamentoError: non c'è un modo generico di dividerla.
    """
    if not 0 < page_size <= config.SPARQL_MAX_PAGE_SIZE:
        raise ValueError(f"page_size deve essere tra 1 e {config.SPARQL_MAX_PAGE_SIZE}")
    has_placeholders = "{limit}" in sparql_template and "{offset}" in sparql_template
    if not has_placeholders and _LIMIT_RE.search(sparql_template):
        raise ValueError("il template contiene già LIMIT/OFFSET: usare i segnaposto {limit} e {offset}")
    if "order by" not in sparql_template.lower():
        log.warning("%s: paginazione senza ORDER BY, l'ordine delle pagine non è garantito", fonte)

    out: list[dict] = []
    page = 0
    while max_pages is None or page < max_pages:
        offset = page * page_size
        if has_placeholders:
            sparql = sparql_template.replace("{limit}", str(page_size)).replace("{offset}", str(offset))
        else:
            sparql = f"{sparql_template.rstrip()}\nLIMIT {page_size} OFFSET {offset}"
        rows = query(fonte, sparql, refresh=refresh)
        out.extend(rows)
        page += 1
        if len(rows) < page_size:
            break
    log.info("%s | paginazione completata: %d righe in %d pagine", fonte, len(out), page)
    return out


# ---------- Query di prova -------------------------------------------------

TEST_QUERIES: dict[str, str] = {
    "camera": """
PREFIX ocd: <http://dati.camera.it/ocd/>
PREFIX foaf: <http://xmlns.com/foaf/0.1/>
SELECT ?deputato ?nome ?cognome WHERE {
  ?deputato a ocd:deputato ;
            ocd:rif_leg <http://dati.camera.it/ocd/legislatura.rdf/repubblica_19> ;
            foaf:firstName ?nome ;
            foaf:surname ?cognome .
}
ORDER BY ?deputato
LIMIT 1
""",
    "senato": """
PREFIX osr: <http://dati.senato.it/osr/>
PREFIX foaf: <http://xmlns.com/foaf/0.1/>
SELECT ?senatore ?nome ?cognome WHERE {
  ?senatore a osr:Senatore ;
            foaf:firstName ?nome ;
            foaf:lastName ?cognome ;
            osr:mandato ?mandato .
  ?mandato osr:legislatura 19 .
}
ORDER BY ?senatore
LIMIT 1
""",
}


# Prova di accesso dagli endpoint da GitHub Actions (T1.11): tre query leggere per ramo,
# tutte con LIMIT 1, eseguite da `run.py --step test-sparql`.
PROVA_ENDPOINT_QUERIES: dict[str, list[str]] = {
    "camera": [
        TEST_QUERIES["camera"],
        """
PREFIX ocd: <http://dati.camera.it/ocd/>
SELECT ?gruppo WHERE {
  ?gruppo a ocd:gruppoParlamentare ;
          ocd:rif_leg <http://dati.camera.it/ocd/legislatura.rdf/repubblica_19> .
}
LIMIT 1
""",
        """
PREFIX ocd: <http://dati.camera.it/ocd/>
SELECT ?votazione WHERE {
  ?votazione a ocd:votazione ;
             ocd:rif_leg <http://dati.camera.it/ocd/legislatura.rdf/repubblica_19> .
}
LIMIT 1
""",
    ],
    "senato": [
        TEST_QUERIES["senato"],
        """
PREFIX osr: <http://dati.senato.it/osr/>
SELECT ?gruppo WHERE {
  ?adesione osr:gruppo ?gruppo ; osr:legislatura 19 .
}
LIMIT 1
""",
        """
PREFIX osr: <http://dati.senato.it/osr/>
SELECT ?votazione WHERE {
  ?votazione a osr:Votazione ; osr:legislatura 19 .
}
LIMIT 1
""",
    ],
}


def _selftest(refresh: bool) -> int:
    ok = True
    for fonte, q in TEST_QUERIES.items():
        try:
            rows = query(fonte, q, refresh=refresh)
            cached = query(fonte, q)
            print(f"{fonte}: {rows[0] if rows else 'NESSUNA RIGA'} (cache: {cache_path(fonte, q).exists()}, uguale: {rows == cached})")
            ok &= bool(rows) and rows == cached
        except Exception as exc:  # noqa: BLE001 - è un selftest da CLI
            print(f"{fonte}: ERRORE {exc}")
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Client SPARQL Camera/Senato")
    parser.add_argument("--test", action="store_true", help="query minima su entrambi gli endpoint")
    parser.add_argument("--refresh", action="store_true", help="ignora la cache")
    args = parser.parse_args()
    if args.test:
        sys.exit(_selftest(args.refresh))
    parser.print_help()
