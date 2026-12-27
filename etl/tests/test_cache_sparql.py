"""Controllo sui dati reali: nessuna risposta SPARQL usata dall'ETL arriva al tetto del server.

Scorre tutta la cache in data/raw/<fonte>/. Il client non salva mai risposte al tetto,
quindi un file qui al tetto indica una cache vecchia o scritta a mano: va cancellata.
"""

import json

import config
import sparql_client


def test_nessuna_risposta_in_cache_al_tetto():
    al_tetto = []
    paths = [p for fonte in config.SPARQL_ENDPOINTS for p in sorted((config.RAW_DIR / fonte).glob("*.json"))]
    for path in paths:
        n = len(json.loads(path.read_text(encoding="utf-8"))["results"]["bindings"])
        if n >= sparql_client.SERVER_MAX_ROWS:
            al_tetto.append(f"{path.relative_to(config.ROOT)}: {n} righe")
    assert not al_tetto, "risposte al tetto di 10.000 righe:\n" + "\n".join(al_tetto)
