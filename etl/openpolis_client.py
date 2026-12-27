"""Client minimo per l'API Openpolis (solo verifica interna, D-05, e voti di D-27).

Nessun dato Openpolis finisce negli export open data. Le risposte si salvano in cache in
data/raw/openpolis/<sha1 dell'URL>.json (come per lo SPARQL: si riusano salvo refresh), con
almeno config.OPENPOLIS_DELAY secondi tra le richieste e retry con backoff.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

import config

log = logging.getLogger("openpolis")

_ultima = 0.0


def _ritentabile(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code == 429 or exc.response.status_code >= 500
    return isinstance(exc, httpx.TransportError)


@retry(retry=retry_if_exception(_ritentabile), wait=wait_exponential(multiplier=2, min=2, max=60),
       stop=stop_after_attempt(config.SPARQL_MAX_RETRIES), reraise=True)
def _scarica(url: str) -> dict:
    global _ultima
    attesa = _ultima + config.OPENPOLIS_DELAY - time.monotonic()
    if attesa > 0:
        time.sleep(attesa)
    _ultima = time.monotonic()
    r = httpx.get(url, timeout=config.SPARQL_TIMEOUT, headers={"User-Agent": config.USER_AGENT, "Accept": "application/json"})
    r.raise_for_status()
    return r.json()


def _percorso(url: str):
    return config.RAW_DIR / "openpolis" / f"{hashlib.sha1(url.encode()).hexdigest()}.json"


def da_cache(url: str) -> dict | None:
    """Risposta in cache, senza nessuna richiesta di rete; None se l'URL non è mai stato scaricato."""
    path = _percorso(url)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def get(url: str, refresh: bool = False) -> dict:
    path = _percorso(url)
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    dati = _scarica(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(dati, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    path.with_suffix(".url").write_text(url + "\n", encoding="utf-8")
    return dati


def tutte_le_pagine(url: str, refresh: bool = False) -> list[dict]:
    out: list[dict] = []
    while url:
        pagina = get(url, refresh)
        out.extend(pagina["results"])
        url = pagina.get("next")
    log.info("openpolis: %d risultati da %s", len(out), url)
    return out


def votazioni(ramo: str, refresh: bool = False) -> list[dict]:
    """Elenco delle votazioni XIX di un ramo (id, seduta, numero, data, titolo, flag)."""
    branch = {"camera": "C", "senato": "S"}[ramo]
    return tutte_le_pagine(f"{config.OPENPOLIS_API}/votings/?branch={branch}&page_size=500", refresh)


def votazione(id_openpolis: str, refresh: bool = False) -> dict:
    """Dettaglio di una votazione: totali, voti nominali (members_votes)."""
    return get(f"{config.OPENPOLIS_API}/votings/{id_openpolis}/", refresh)


def url_votazione(id_openpolis: str) -> str:
    return f"{config.OPENPOLIS_API}/votings/{id_openpolis}/"


def membri(ramo: str, refresh: bool = False) -> list[dict]:
    """Mandati XIX con ocd_identifier/osr_identifier e conteggi (n_mission, n_present, ...)."""
    branch = {"camera": "C", "senato": "S"}[ramo]
    return tutte_le_pagine(f"{config.OPENPOLIS_API}/memberships/?branch={branch}&page_size=500", refresh)
