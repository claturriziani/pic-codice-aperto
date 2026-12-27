"""Testo breve delle votazioni (U1, D-92 (c), D-46; regola in docs/04_METODOLOGIA.md, «Testo breve delle votazioni»).

`oggetto_breve` è l'oggetto ufficiale della votazione senza le formule procedurali ripetitive elencate in
`config.TESTO_BREVE_FORMULE`: si tolgono solo all'inizio del testo, in ordine, ciascuna al più una volta; poi si
normalizzano gli spazi. Le formule «intere» di `config.TESTO_BREVE_FORMULE_INTERE` (U2b) tolgono invece solo la coda
dell'oggetto che ripete l'intestazione del provvedimento («Votazione finale – DDL 3118 - VOTO FINALE» → «Votazione
finale»). Nessuna parola si aggiunge, si cambia o si sposta. Se il risultato è vuoto o più corto di
`config.TESTO_BREVE_MIN_PAROLE` parole, si restituisce l'oggetto ufficiale intero, invariato.
"""

from __future__ import annotations

import re
from functools import lru_cache

import config


@lru_cache(maxsize=None)
def _compilate(formule: tuple[tuple[str, str], ...]) -> list[tuple[str, re.Pattern]]:
    return [(nome, re.compile(regex)) for nome, regex in formule]


def _formule(formule: list[dict] | None) -> list[tuple[str, re.Pattern]]:
    fs = config.TESTO_BREVE_FORMULE if formule is None else formule
    return _compilate(tuple((f["nome"], f["regex"]) for f in fs))


def accorcia(oggetto: str, formule: list[dict] | None = None,
             intere: list[dict] | None = None) -> tuple[str, list[str]]:
    """(testo breve, nomi delle formule tolte). Funzione pura: dipende solo dal testo e dagli elenchi delle formule.
    Prima le formule intere (`config.TESTO_BREVE_FORMULE_INTERE`): se l'oggetto intero corrisponde, resta il solo gruppo
    `tieni`, che è l'inizio dell'oggetto (si toglie solo la coda ripetuta)."""
    fi = config.TESTO_BREVE_FORMULE_INTERE if intere is None else intere
    for nome, rx in _compilate(tuple((f["nome"], f["regex"]) for f in fi)):
        m = rx.fullmatch(oggetto)
        if m:
            return m.group("tieni"), [nome]
    testo, tolte = oggetto, []
    for nome, rx in _formule(formule):
        m = rx.match(testo)
        if m:
            testo = testo[m.end():]
            tolte.append(nome)
    if not tolte:
        return oggetto, []
    testo = " ".join(testo.split())
    min_parole = config.TESTO_BREVE_MIN_PAROLE
    if len(testo.split()) < min_parole:
        return oggetto, []
    return testo, tolte


def oggetto_breve(oggetto: str) -> str:
    return accorcia(oggetto)[0]
