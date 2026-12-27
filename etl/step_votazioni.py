"""Step `votazioni` della pipeline (T1.7 Camera, T1.8 Senato).

Due fasi, entrambe riprendibili:
1. scaricamento: tutte le query (metadati e blocchi di voti) passano dalla cache su disco, quindi
   rilanciare lo step dopo un'interruzione (WAF, rete, chiusura del Mac) riparte dall'ultima query
   non ancora salvata;
2. caricamento in DuckDB dalla cache (pochi minuti), con completezza (Camera), D-27, sync_log ed
   export Parquet degli anni toccati.

Periodo: `--anno AAAA` (un anno), `--anno auto` (Senato: il primo anno non ancora caricato, per
distribuire il caricamento iniziale su più sere), `--since AAAA-MM-GG` (incrementale), altrimenti
tutta la legislatura.
"""

from __future__ import annotations

import logging
import time
from collections import Counter
from datetime import date, datetime

import duckdb

import completezza
import config
import extract_votazioni as ex
import openpolis_client
import transform_votazioni as tv

log = logging.getLogger("votazioni")

PASSO = "votazioni_{ramo}_{anno}"


def anni_legislatura(oggi: date | None = None) -> list[int]:
    return list(range(config.DATA_INIZIO_LEGISLATURA.year, (oggi or date.today()).year + 1))


def anno_auto(con: duckdb.DuckDBPyConnection, ramo: str, oggi: date | None = None) -> int | None:
    """Primo anno della legislatura senza un caricamento completo registrato in sync_log."""
    fatti = {r[0] for r in con.execute(
        "SELECT passo FROM sync_log WHERE esito IN ('ok', 'warning') AND starts_with(passo, ?)",
        [f"votazioni_{ramo}_"]).fetchall()}
    for anno in anni_legislatura(oggi):
        if PASSO.format(ramo=ramo, anno=anno) not in fatti:
            return anno
    return None


def periodo(args, con: duckdb.DuckDBPyConnection, ramo: str) -> tuple[date, date] | None:
    oggi = getattr(args, "fino", None) or date.today()
    inizio = config.DATA_INIZIO_LEGISLATURA
    if getattr(args, "anno", None):
        anno = anno_auto(con, ramo, oggi) if args.anno == "auto" else int(args.anno)
        if anno is None:
            return None
        return max(inizio, date(anno, 1, 1)), min(oggi, date(anno, 12, 31))
    if args.since:
        return args.since, oggi
    return inizio, oggi


def esporta_parquet(con: duckdb.DuckDBPyConnection, ramo: str, anni: list[int]) -> list[str]:
    """data/processed/open/voti/ramo=<r>/anno=<a>/voti.parquet, solo voti da fonti ufficiali (D-11, D-27)."""
    scritti = []
    for anno in anni:
        cartella = config.PROCESSED_DIR / "open" / "voti" / f"ramo={ramo}" / f"anno={anno}"
        cartella.mkdir(parents=True, exist_ok=True)
        path = cartella / "voti.parquet"
        con.execute(
            f"""
            COPY (
                SELECT v.votazione_id, z.data, v.persona_id, v.espressione, v.gruppo_id, v.stato_gruppo,
                       z.fonte_id, z.fonte_uri
                FROM voto v JOIN votazione z ON z.id = v.votazione_id
                WHERE z.ramo = ? AND year(z.data) = ? AND z.fonte_id <> 'openpolis'
                ORDER BY z.data, v.votazione_id, v.persona_id
            ) TO '{path}' (FORMAT PARQUET, COMPRESSION ZSTD)
            """,
            [ramo, anno],
        )
        scritti.append(str(path.relative_to(config.ROOT)))
    return scritti


def scrivi_sync_log(con: duckdb.DuckDBPyConnection, ramo: str, anni: list[int], inizio: datetime, righe: int,
                    esito: str, messaggio: str, completi: bool) -> None:
    """Un record per anno caricato; `--anno auto` considera fatti solo gli anni completi."""
    for anno in anni:
        passo = PASSO.format(ramo=ramo, anno=anno) if completi else f"votazioni_{ramo}_{anno}_parziale"
        con.execute("DELETE FROM sync_log WHERE id = ?", [passo])
        con.execute("INSERT INTO sync_log VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    [passo, tv.FONTE[ramo], passo, inizio, datetime.now(), righe, esito, messaggio])


def conteggi_d39(con: duckdb.DuckDBPyConnection, ramo: str, da: date, a: date) -> list[tuple]:
    """Conteggi per D-39 dai soli campi strutturati della fonte (nessuna stima dal testo)."""
    return con.execute(
        """
        SELECT
          count(*) FILTER (WHERE tipo_fonte = 'Finale atto Camera')                         AS finale_dc_type,
          count(*) FILTER (WHERE finale_fonte)                                              AS finale_flag,
          count(*) FILTER (WHERE fiducia_fonte)                                             AS fiducie,
          count(*) FILTER (WHERE fiducia_fonte AND tipo_fonte = 'Articolo')                 AS fiducia_articolo,
          count(*) FILTER (WHERE fiducia_fonte AND tipo_fonte = 'Emendamento')              AS fiducia_emendamento,
          count(*) FILTER (WHERE fiducia_fonte AND tipo_fonte NOT IN ('Articolo', 'Emendamento')) AS fiducia_altro,
          count(*) FILTER (WHERE (finale_fonte OR fiducia_fonte OR tipo_fonte = 'Finale atto Camera')
                           AND len(coalesce(atti_fonte, [])) > 0)                           AS con_atto
        FROM votazione WHERE ramo = ? AND data BETWEEN ? AND ? AND fonte_id = ?
        """,
        [ramo, da, a, tv.FONTE[ramo]],
    ).fetchall()


def riepilogo(con: duckdb.DuckDBPyConnection, ramo: str, da: date, a: date) -> None:
    per_anno = con.execute(
        "SELECT year(data), count(*), count(*) FILTER (WHERE fonte_id = 'openpolis') FROM votazione "
        "WHERE ramo = ? AND data BETWEEN ? AND ? GROUP BY 1 ORDER BY 1", [ramo, da, a]).fetchall()
    voti = con.execute("SELECT count(*) FROM voto v JOIN votazione z ON z.id = v.votazione_id "
                       "WHERE z.ramo = ? AND z.data BETWEEN ? AND ?", [ramo, da, a]).fetchone()[0]
    espr = con.execute("SELECT espressione, count(*) FROM voto v JOIN votazione z ON z.id = v.votazione_id "
                       "WHERE z.ramo = ? AND z.data BETWEEN ? AND ? GROUP BY 1 ORDER BY 2 DESC", [ramo, da, a]).fetchall()
    tipi = con.execute("SELECT tipo, modalita, count(*) FROM votazione WHERE ramo = ? AND data BETWEEN ? AND ? "
                       "GROUP BY 1, 2 ORDER BY 3 DESC", [ramo, da, a]).fetchall()
    mancanti = con.execute("SELECT rilevata_da, count(*) FROM votazione_mancante_fonte WHERE ramo = ? "
                           "AND data BETWEEN ? AND ? GROUP BY 1", [ramo, da, a]).fetchall()
    log.info("RIEPILOGO %s %s..%s", ramo, da, a)
    log.info("  votazioni per anno (di cui da Openpolis, D-27): %s", per_anno)
    log.info("  righe di voto: %d; espressioni: %s", voti, espr)
    log.info("  tipo/modalità: %s", tipi)
    log.info("  votazioni assenti dalla fonte (D-28): %s", mancanti)
    if ramo == "camera":
        log.info("  conteggi D-39 (finale dc:type, flag finale, fiducie, su articolo, su emendamento, altro, con atto): %s",
                 conteggi_d39(con, ramo, da, a))


def esegui(con: duckdb.DuckDBPyConnection, args, ramo: str) -> dict:
    t0 = time.monotonic()
    inizio_run = datetime.now()
    p = periodo(args, con, ramo)
    if p is None:
        log.info("%s: tutti gli anni della legislatura risultano già caricati", ramo)
        return {}
    da, a = p
    log.info("== votazioni %s dal %s al %s", ramo, da, a)

    # fase 1: metadati (e, a blocchi, voti) dalla cache o dalla fonte
    raw = ex.estrai_votazioni(ramo, da, a, refresh=args.refresh)
    t_meta = time.monotonic()
    # fase 1 bis: si scaricano tutti i blocchi di voti prima di toccare il DB, così un'interruzione
    # non lascia il periodo a metà; la seconda passata li rilegge dalla cache
    n_blocchi = sum(1 for _ in ex.blocchi_voti(ramo, raw, refresh=args.refresh))
    t_scaricato = time.monotonic()
    log.info("%s: %d blocchi di voti scaricati o in cache in %.0f s", ramo, n_blocchi, t_scaricato - t_meta)

    # fase 2: caricamento dalla cache
    # Openpolis (solo verifica e D-27) e dump si possono rileggere a parte: la procedura notturna (D-131) rilegge
    # dalla fonte le votazioni della finestra e il dump, non Openpolis.
    ref_op = getattr(args, "refresh_openpolis", args.refresh)
    ref_dump = getattr(args, "refresh_dump", args.refresh)
    conteggi = tv.carica_periodo(con, ramo, da, a, raw, ex.blocchi_voti(ramo, raw))
    if ramo == "camera":
        elenco = openpolis_client.votazioni("camera", refresh=ref_op)
        dump = completezza.dump_votazioni(refresh=ref_dump)
        completezza.aggiorna_mancanti(con, "camera", da, a,
                                      completezza.votazioni_mancanti_camera(con, da, a, elenco, dump))
        conteggi["d27"] = completezza.carica_d27(con, refresh=ref_op)
    else:
        conteggi["mancanti_senato"] = completezza.registra_mancanti_senato(con)
        conteggi["d61"] = completezza.carica_d61(con, refresh=ref_op)
    anni = sorted({d.year for (d,) in con.execute(
        "SELECT DISTINCT data FROM votazione WHERE ramo = ? AND data BETWEEN ? AND ?", [ramo, da, a]).fetchall()})
    completi = bool(getattr(args, "anno", None)) or (not args.since)
    scrivi_sync_log(con, ramo, anni or [da.year], inizio_run, conteggi["voti"], "ok",
                    f"{conteggi['votazioni']} votazioni, {conteggi['voti']} voti ({da}..{a})", completi)
    conteggi["parquet"] = esporta_parquet(con, ramo, anni)
    riepilogo(con, ramo, da, a)
    conteggi["tempo_s"] = round(time.monotonic() - t0)
    log.info("%s: fatto in %d s (scaricamento %d s, caricamento %d s)", ramo, conteggi["tempo_s"],
             round(t_scaricato - t0), round(time.monotonic() - t_scaricato))
    return conteggi


def conteggio_espressioni(con: duckdb.DuckDBPyConnection) -> Counter:
    return Counter(dict(con.execute("SELECT espressione, count(*) FROM voto GROUP BY 1").fetchall()))
