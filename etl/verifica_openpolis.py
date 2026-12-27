"""Controlli preliminari sui voti nominali presi da Openpolis per le votazioni di D-27.

Una votazione D-27 si carica solo se TUTTI i controlli passano; altrimenti resta tra
le votazioni mancanti (D-28) e il motivo va nel log del run. I voti arrivano già
normalizzati alle espressioni dello schema (la mappa dei valori Openpolis si definisce
in T1.7, con errore sui valori sconosciuti come per le fonti ufficiali).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping

Totali = tuple[int, int, int]  # favorevoli, contrari, astenuti


def verifica_voti_openpolis(
    voti: Iterable[tuple[str, str]],
    persone: Mapping[str, str],
    totali_dichiarati: Totali,
    totali_resoconto: Totali | None = None,
) -> list[str]:
    """Restituisce l'elenco dei controlli falliti (vuoto = la votazione si può caricare).

    - `voti`: coppie (id persona Openpolis, espressione normalizzata);
    - `persone`: abbinamento id Openpolis -> `persona.id` della nostra anagrafica;
    - `totali_dichiarati`: F/C/A dichiarati da Openpolis per la votazione;
    - `totali_resoconto`: F/C/A del resoconto ufficiale, se disponibili (obbligatori per
      la fiducia del 2024-12-10: 196/103/4).

    Controlli: abbinamento al 100% delle persone, nessuna persona ripetuta, somma dei
    voti = totali dichiarati, totali dichiarati = resoconto ufficiale.
    """
    voti = list(voti)
    errori: list[str] = []
    if not voti:
        return ["nessun voto nominale"]

    non_abbinati = sorted({p for p, _ in voti if p not in persone})
    if non_abbinati:
        errori.append(
            f"{len(non_abbinati)} persone non abbinate all'anagrafica: {', '.join(non_abbinati[:10])}"
        )
    ripetute = sorted(p for p, n in Counter(p for p, _ in voti).items() if n > 1)
    if ripetute:
        errori.append(f"persone con più di un voto: {', '.join(ripetute[:10])}")

    conteggi = Counter(e for _, e in voti)
    somma: Totali = (conteggi["favorevole"], conteggi["contrario"], conteggi["astenuto"])
    if somma != tuple(totali_dichiarati):
        errori.append(f"somma dei voti F/C/A {somma} diversa dai totali dichiarati {tuple(totali_dichiarati)}")
    if totali_resoconto is not None and tuple(totali_resoconto) != tuple(totali_dichiarati):
        errori.append(
            f"totali dichiarati {tuple(totali_dichiarati)} diversi dal resoconto ufficiale {tuple(totali_resoconto)}"
        )
    return errori
