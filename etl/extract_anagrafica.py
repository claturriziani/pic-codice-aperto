"""Estrazione grezza dell'anagrafica (T1.5 Camera, T1.6 Senato).

Esegue le query validate di etl/queries/<ramo>/ e restituisce le righe così come arrivano
dalla fonte (dict di stringhe), senza normalizzazione: quella è in transform_anagrafica.
Ogni risposta passa dalla cache di sparql_client (data/raw/<fonte>/).
"""

from __future__ import annotations

from pathlib import Path

import sparql_client

QUERIES_DIR = Path(__file__).resolve().parent / "queries"

# ramo -> nome logico -> file .rq (in etl/queries/<ramo>/)
QUERY_ANAGRAFICA: dict[str, dict[str, str]] = {
    "camera": {
        "mandati": "deputati_mandati.rq",
        "nascita": "deputati_nascita.rq",
        "elezione": "deputati_elezione.rq",
        "gruppi": "gruppi.rq",
        "adesioni": "adesioni_gruppi.rq",
        "componenti_misto": "componenti_misto.rq",
        "incarichi": "incarichi.rq",
    },
    "senato": {
        "mandati": "senatori_mandati.rq",
        "gruppi": "gruppi_denominazioni.rq",
        "adesioni": "adesioni_gruppi.rq",
        "commissioni": "afferenze_commissioni.rq",
        "commissioni_denominazioni": "commissioni_denominazioni.rq",
    },
}

# I membri di governo sono pubblicati solo dalla Camera (per deputati, senatori e non parlamentari).
QUERY_GOVERNO = ("camera", "membri_governo.rq")


def leggi_query(ramo: str, file: str) -> str:
    return (QUERIES_DIR / ramo / file).read_text(encoding="utf-8")


def estrai(ramo: str, refresh: bool = False) -> dict[str, list[dict]]:
    """Righe grezze dell'anagrafica di un ramo, per nome logico della query."""
    return {
        nome: sparql_client.query(ramo, leggi_query(ramo, file), refresh=refresh)
        for nome, file in QUERY_ANAGRAFICA[ramo].items()
    }


def estrai_governo(refresh: bool = False) -> list[dict]:
    ramo, file = QUERY_GOVERNO
    return sparql_client.query(ramo, leggi_query(ramo, file), refresh=refresh)
