"""Passi derivati della procedura notturna sul database già caricato, senza scaricare nulla dalle fonti (D-174).

Rifà `init` (mappature di data/mappature) e poi notte.PASSI_DERIVATI (atti … export) con gli stessi argomenti della
notte. Serve al workflow «Test mappature»: dopo un push, sul database dell'ultima notte, i test sui dati caricati vedono
le mappature e il codice nuovi prima del run notturno. Uso: uv run etl/passi_derivati.py
"""

from __future__ import annotations

import logging
import sys
import time

import db
import notte
import run


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("passi_derivati")
    db.init_db()
    args = notte._args(refresh=False, refresh_dump=False)  # come notte.py: solo cache, nessun refresh
    for passo in notte.PASSI_DERIVATI:
        t = time.monotonic()
        log.info("== passo %s", passo)
        run.STEPS[passo](args)
        log.info("== passo %s: %d s", passo, round(time.monotonic() - t))
    return 0


if __name__ == "__main__":
    sys.exit(main())
