"""Punto di ingresso della pipeline ETL.

Esempi:
    uv run etl/run.py --all
    uv run etl/run.py --step init
    uv run etl/run.py --step test-sparql --ramo senato --refresh
    uv run etl/run.py --step votazioni --ramo camera
    uv run etl/run.py --step votazioni --ramo senato --anno auto     # un anno per sera
    uv run etl/run.py --step votazioni --ramo camera --since 2026-10-01
    uv run etl/run.py --step metriche
    uv run etl/run.py --step atti-cache --ramo camera --since 2023-01-01 --fino 2023-01-31
    uv run etl/run.py --step assegnazioni-cache --ramo camera         # assegnazioni Camera (D-58), solo cache
    uv run etl/run.py --step atti                                     # Camera dalla cache, Senato con cache
    uv run etl/run.py --step tipi                                     # tipi di votazione (dopo atti)
    uv run etl/run.py --step temi                                     # temi (D-63, dopo tipi)
    uv run etl/run.py --step applica-override                         # rilegge override_temi.csv
    uv run etl/run.py --step principali                               # votazioni principali (D-39, dopo temi)
    uv run etl/run.py --step categorie-d39-qa                         # categorie candidate per D-39 (solo conteggi)
    uv run etl/run.py --step metodo-qa                                # verifica della metodologia (sola lettura)
    uv run etl/run.py --step metriche-qa                              # metriche contro Openpolis (sola lettura)
    uv run etl/run.py --step export                                   # JSON del sito e dataset pubblico (dopo controlli)
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, datetime
from typing import Callable

import checks
import classify_temi
import categorie_d39
import classify_votazioni
import completezza
import config
import db
import extract_anagrafica
import export_open
import export_sito
import extract_atti
import metrics
import principali
import verifica_metriche
import sparql_client
import step_atti_cache as atti_cache
import step_votazioni as votazioni
import transform_anagrafica
import transform_atti
import verifica_metodologia
import verifica_tipi

log = logging.getLogger("run")

RAMI = ["camera", "senato"]


def step_init(args: argparse.Namespace) -> None:
    db.init_db()


def step_test_sparql(args: argparse.Namespace) -> None:
    """Tre query leggere per ramo, con stato HTTP e tempi di ogni richiesta (T1.11).

    Un errore non ferma le query successive dello stesso ramo, tranne il blocco del WAF:
    dopo un 403 non si insiste. Lo step fallisce se almeno una query non è andata.
    """
    logging.getLogger("sparql").setLevel(logging.DEBUG)  # stato HTTP e tempo di ogni richiesta
    errori = []
    for ramo in args.rami:
        for i, q in enumerate(sparql_client.PROVA_ENDPOINT_QUERIES[ramo], start=1):
            try:
                rows = sparql_client.query(ramo, q, refresh=args.refresh)
            except sparql_client.WafBloccoError as exc:
                errori.append(f"{ramo} #{i}: {exc}")
                log.error("%s #%d: blocco del WAF, nessuna altra richiesta a questo ramo", ramo, i)
                break
            except Exception as exc:  # noqa: BLE001 - si registra e si passa alla query successiva
                errori.append(f"{ramo} #{i}: {type(exc).__name__}: {exc}")
                log.error("%s #%d: %s: %s", ramo, i, type(exc).__name__, exc)
                continue
            if not rows:
                errori.append(f"{ramo} #{i}: nessuna riga")
            log.info("%s #%d: %s", ramo, i, rows[0] if rows else "NESSUNA RIGA")
    if errori:
        raise RuntimeError("query di prova fallite: " + "; ".join(errori))


def step_anagrafica(args: argparse.Namespace) -> None:
    """Persone, mandati, gruppi, adesioni e incarichi (T1.5/T1.6). Prima la Camera, poi il Senato."""
    con = db.connect()
    try:
        db.init_db(con)
        for ramo in [r for r in RAMI if r in args.rami]:
            raw = extract_anagrafica.estrai(ramo, refresh=args.refresh)
            dati = transform_anagrafica.normalizza_camera(raw) if ramo == "camera" else transform_anagrafica.normalizza_senato(raw)
            transform_anagrafica.carica_ramo(con, ramo, dati)
        # incarichi di governo (pubblicati dalla Camera) per tutte le persone caricate
        transform_anagrafica.carica_governo(con, extract_anagrafica.estrai_governo(refresh=args.refresh))
    finally:
        con.close()


def step_votazioni(args: argparse.Namespace) -> None:
    """Sedute, votazioni e voti (T1.7/T1.8). Prima la Camera, poi il Senato."""
    con = db.connect()
    try:
        db.init_db(con)
        for ramo in [r for r in RAMI if r in args.rami]:
            votazioni.esegui(con, args, ramo)
    finally:
        con.close()


def step_senato_d61(args: argparse.Namespace) -> None:
    """D-61: carica solo le votazioni del Senato assenti dallo SPARQL (config.D61_VOTAZIONI), senza ricaricare il resto.
    Fuori da `--all` (il caricamento del Senato lo fa già); poi lanciare `tipi` e `metriche`."""
    con = db.connect()
    try:
        db.init_db(con)
        completezza.registra_mancanti_senato(con)
        completezza.carica_d61(con, refresh=args.refresh)
    finally:
        con.close()


def step_atti(args: argparse.Namespace) -> None:
    """Atti, firme, commissioni e collegamenti votazione -> atto (T2.1). Sempre entrambi i rami: la navetta
    li collega. Camera solo dalla cache di `atti-cache` (nessuna richiesta); Senato con la cache del client."""
    if args.ramo:
        log.warning("step atti: --ramo ignorato, si caricano entrambi i rami")
    raw_camera = extract_atti.camera_da_cache()
    raw_camera |= extract_atti.camera_assegnazioni_da_cache()  # D-58 punto 2: vuote se manca una pagina in cache
    raw_senato = extract_atti.senato(refresh=args.refresh, aggiorna=getattr(args, "aggiorna_atti_senato", None))
    con = db.connect()
    try:
        db.init_db(con)
        transform_atti.esegui(con, raw_camera, raw_senato)
    finally:
        con.close()


def step_tipi(args: argparse.Namespace) -> None:
    """Tipi di votazione (T2.2): regole dichiarative, dopo gli atti (servono i collegamenti). Entrambi i rami."""
    con = db.connect()
    try:
        db.init_db(con)
        classify_votazioni.esegui(con)
    finally:
        con.close()


def step_temi(args: argparse.Namespace) -> None:
    """Temi per provvedimento e per votazione (T2.3, D-63): solo dati ufficiali e override_temi.csv, dopo `tipi`.
    Scrive anche data/processed/qa/revisione_temi.csv. Non tocca votazioni e voti."""
    con = db.connect()
    try:
        db.init_db(con)
        classify_temi.esegui(con)
    finally:
        con.close()


def step_applica_override(args: argparse.Namespace) -> None:
    """Rilegge data/mappature/override_temi.csv e lo applica sui risultati dello step `temi` (fuori da --all)."""
    con = db.connect()
    try:
        db.init_db(con)
        classify_temi.esegui_override(con)
    finally:
        con.close()


def step_principali(args: argparse.Namespace) -> None:
    """Votazioni principali (T2.6, D-39): regola dichiarativa e raggruppamento per provvedimento, dopo `tipi` e `temi`
    (dopo un nuovo caricamento delle votazioni `is_principale` torna FALSE). Scrive data/processed/qa/votazioni_principali.csv."""
    con = db.connect()
    try:
        db.init_db(con)
        principali.esegui(con)
    finally:
        con.close()


def step_categorie_d39_qa(args: argparse.Namespace) -> None:
    """Categorie candidate per D-39 (solo conteggi, nessun voto di gruppo); DB in sola lettura, metadati del Senato con
    la cache del client. Scrive data/processed/qa/categorie_d39_candidate*.csv."""
    con = db.connect(read_only=True)
    try:
        categorie_d39.esegui(con)
    finally:
        con.close()


def step_tipi_qa(args: argparse.Namespace) -> None:
    """Verifica dei tipi del Senato con Openpolis e campione per la revisione (data/processed/qa/campione_tipi.csv)."""
    con = db.connect()
    try:
        verifica_tipi.esegui(con)
    finally:
        con.close()


def step_metodo_qa(args: argparse.Namespace) -> None:
    """Assenti del Senato contro Openpolis (solo cache) e sensibilità delle soglie; DB in sola lettura."""
    con = db.connect(read_only=True)
    try:
        verifica_metodologia.esegui(con)
    finally:
        con.close()


def step_metriche_qa(args: argparse.Namespace) -> None:
    """Confronto delle metriche con Openpolis su 10 parlamentari e 5 gruppi (T2.5, solo cache); DB in sola lettura."""
    con = db.connect(read_only=True)
    try:
        verifica_metriche.esegui(con)
    finally:
        con.close()


def step_metriche(args: argparse.Namespace) -> None:
    """Tutte le tabelle derivate delle metriche (prompt S1-06 e T2.5): posizioni di gruppo e partito, statistiche
    personali, profilo per tema e affinità, per Camera, Senato e Parlamento."""
    con = db.connect()
    try:
        db.init_db(con)
        metrics.esegui(con)
    finally:
        con.close()


def step_controlli(args: argparse.Namespace) -> None:
    run_id = datetime.now().strftime("%Y%m%dT%H%M%S")
    con = db.connect()
    try:
        checks.esegui_controlli(con, run_id)
    finally:
        con.close()


def step_export(args: argparse.Namespace) -> None:
    """JSON del sito e dataset pubblico (T2.7, prompt S2-06), dall'ultimo run dei controlli: se ha bloccanti lo step
    fallisce e non scrive nulla (D-54). DB in sola lettura; mozioni con la cache del client SPARQL."""
    con = db.connect(read_only=True)
    try:
        export_sito.esporta(con, refresh=args.refresh)
        export_open.esporta(con, refresh=args.refresh)
    finally:
        con.close()


def step_atti_cache(args: argparse.Namespace) -> None:
    """Solo scaricamento in cache degli atti Camera (T2.1, parte 1): nessuna trasformazione."""
    atti_cache.esegui(args)


def step_assegnazioni_cache(args: argparse.Namespace) -> None:
    """Solo scaricamento in cache delle assegnazioni alle commissioni della Camera (D-58 punto 2), sulle finestre degli
    atti in cache (fino a --fino o all'ultimo giorno della cache degli atti); le pagine già in cache non si richiedono."""
    atti_cache.scarica_assegnazioni(args.fino or config.atti_camera_cache_fino())


# Ordine di esecuzione di --all: i controlli prima dell'export, che legge il loro ultimo run (D-54).
STEPS: dict[str, Callable[[argparse.Namespace], None]] = {
    "init": step_init,
    "test-sparql": step_test_sparql,
    "anagrafica": step_anagrafica,
    "votazioni": step_votazioni,
    "senato-d61": step_senato_d61,
    "atti": step_atti,
    "tipi": step_tipi,
    "temi": step_temi,
    "applica-override": step_applica_override,
    "principali": step_principali,
    "categorie-d39-qa": step_categorie_d39_qa,
    "tipi-qa": step_tipi_qa,
    "metodo-qa": step_metodo_qa,
    "metriche": step_metriche,
    "metriche-qa": step_metriche_qa,
    "controlli": step_controlli,
    "export": step_export,
    "atti-cache": step_atti_cache,
    "assegnazioni-cache": step_assegnazioni_cache,
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=f"ETL {config.PROGETTO_NOME}")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--all", action="store_true", help="esegue tutti gli step in ordine")
    g.add_argument("--step", choices=list(STEPS), help="esegue un solo step")
    p.add_argument("--ramo", choices=RAMI, help="limita a un ramo (default: entrambi)")
    p.add_argument("--since", type=date.fromisoformat, help="aggiornamento incrementale da AAAA-MM-GG")
    p.add_argument("--fino", type=date.fromisoformat,
                   help="votazioni: ultima data del periodo (default oggi); utile per ricaricare dalla cache senza nuove query")
    p.add_argument("--anno", help="votazioni: un solo anno (AAAA) o 'auto' = primo anno non ancora caricato")
    p.add_argument("--refresh", action="store_true", help="ignora la cache SPARQL su disco")
    args = p.parse_args(argv)
    args.rami = [args.ramo] if args.ramo else RAMI
    if args.anno and not (args.anno == "auto" or (args.anno.isdigit() and len(args.anno) == 4)):
        p.error("--anno vuole AAAA oppure 'auto'")
    if args.anno and args.since:
        p.error("--anno e --since sono alternativi")
    if args.since and args.since < config.DATA_INIZIO_LEGISLATURA:
        p.error(f"--since precede l'inizio della legislatura ({config.DATA_INIZIO_LEGISLATURA})")
    return args


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = parse_args(argv)
    da_eseguire = [s for s in STEPS if s not in ("atti-cache", "assegnazioni-cache", "tipi-qa", "metodo-qa", "metriche-qa", "senato-d61", "applica-override",
                                              "categorie-d39-qa")] if args.all else [args.step]
    for nome in da_eseguire:
        log.info("== step %s (rami: %s%s)", nome, ",".join(args.rami), f", since {args.since}" if args.since else "")
        try:
            STEPS[nome](args)
        except Exception:
            log.exception("step %s fallito", nome)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
