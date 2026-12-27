"""Connessione a DuckDB e inizializzazione dello schema.

`init_db()` è idempotente: crea le tabelle mancanti (db/schema.sql) e ricarica
da zero le tabelle editoriali di riferimento a partire da data/mappature/*.csv.
I CSV editoriali si leggono e basta: l'ETL non li modifica mai.
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path

import duckdb

import config

log = logging.getLogger("db")

# Righe di base della tabella `fonte`. Licenze come da docs/01_FONTI_DATI.md:
# dove il doc dice "da verificare" il valore resta NULL.
# Senato: CC BY 3.0, verificata su https://dati.senato.it/sito/19?testo_generico=24 (2026-10-18).
# Camera: CC BY-SA 4.0, badge del piè di pagina di https://dati.camera.it/ che punta a
# https://creativecommons.org/licenses/by-sa/4.0/ (verificata il 2026-11-19).
FONTI = [
    ("camera_sparql", "Camera dei Deputati – dati.camera.it", "https://dati.camera.it/sparql", "CC BY-SA 4.0", "Camera dei Deputati"),
    ("senato_sparql", "Senato della Repubblica – dati.senato.it", "https://dati.senato.it/sparql", "CC BY 3.0", "Senato della Repubblica"),
    ("openpolis", "Openpolis (solo verifica interna, fuori dal dataset pubblico)", "https://www.openpolis.it", "CC BY-NC", "Fonte: Openpolis"),
    ("manuale", "Mappature editoriali del progetto", None, None, config.PROGETTO_NOME),
]

# tabella -> (file CSV, colonne della tabella da prendere dal CSV)
CSV_TABELLE: dict[str, tuple[str, list[str]]] = {
    "governo": ("governi.csv", ["id", "nome", "data_inizio", "data_fine"]),
    "coalizione": ("coalizioni.csv", ["id", "nome", "tipo", "ordine"]),
    "partito": ("partiti.csv", ["id", "nome", "sigla", "colore_hex", "coalizione_2022_id", "note"]),
    "partito_nome_breve": ("partiti.csv", ["id", "nome_breve"]),
    "partito_governo": ("partiti_governo.csv", ["partito_id", "governo_id", "ruolo", "data_inizio", "data_fine",
                                                 "fonte_uri"]),
    "mappa_gruppo_partito": ("gruppi_partiti.csv", ["gruppo_id", "componente", "partito_id", "stato_partito",
                                                    "data_inizio", "data_fine", "fonte_uri", "note"]),
    "mappa_persona_partito": ("persone_partiti.csv", ["persona_id", "partito_id", "stato_partito", "data_inizio",
                                                      "data_fine", "fonte_uri", "note"]),
    "tema": ("temi.csv", ["id", "nome", "descrizione", "ordine"]),
    "nota_anomalia": ("note_anomalie.csv", ["tipo_oggetto", "oggetto_id", "nota", "stato", "approvata_da", "approvata_il"]),
    "periodo_senza_gruppo": ("periodi_senza_gruppo.csv", ["persona_id", "ramo", "data_inizio", "data_fine", "fonte_uri", "note"]),
    "gruppo_nome_breve": ("gruppi_nomi_brevi.csv", ["gruppo_id", "nome_breve", "stato"]),
    "presidenza_assemblea_manuale": ("presidenze_assemblea.csv", ["persona_id", "ramo", "data_inizio", "data_fine",
                                                                  "fonte_uri", "note"]),
}

# Ordine di cancellazione (figli prima dei padri) e di inserimento (padri prima dei figli).
ORDINE_CARICAMENTO = ["fonte", "governo", "coalizione", "partito", "partito_governo", "mappa_gruppo_partito",
                      "mappa_persona_partito", "tema", "nota_anomalia", "periodo_senza_gruppo",
                      "presidenza_assemblea_manuale", "partito_nome_breve", "gruppo_nome_breve"]

# Tabelle foglia (nessuno le referenzia): si svuotano e si ricaricano da zero.
FOGLIE = ["partito_governo", "mappa_gruppo_partito", "mappa_persona_partito", "nota_anomalia", "periodo_senza_gruppo",
          "presidenza_assemblea_manuale", "partito_nome_breve", "gruppo_nome_breve"]


def _migra_mappe_partito(con: duckdb.DuckDBPyConnection) -> None:
    """T1.10: le tabelle mappa_*_partito cambiano forma (stato_partito, fonte_uri, niente FK verso
    l'anagrafica). Le versioni precedenti erano vuote: si eliminano e lo schema le ricrea."""
    for tabella in ["mappa_gruppo_partito", "mappa_persona_partito"]:
        colonne = {r[0] for r in con.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = ?", [tabella]).fetchall()}
        if colonne and "stato_partito" not in colonne:
            con.execute(f"DROP TABLE {tabella}")


def _migra_tabelle_metriche(con: duckdb.DuckDBPyConnection) -> None:
    """Prompt 06 e D-55: statistiche_persona e posizione_gruppo cambiano forma. Sono tabelle derivate,
    ricalcolate a ogni run: si eliminano e lo schema le ricrea."""
    colonne = {r[0] for r in con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'statistiche_persona'").fetchall()}
    # D-138 D: colonna pct_missioni
    if colonne and ("motivo_non_calcolato" not in colonne or "pct_missioni" not in colonne):
        con.execute("DROP TABLE statistiche_persona")
    # D-55: posizione_gruppo ammette 'non_votante' e la posizione NULL con motivo (anch'essa derivata)
    colonne = {r[0] for r in con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'posizione_gruppo'").fetchall()}
    if colonne and "motivo_non_calcolato" not in colonne:
        con.execute("DROP TABLE posizione_gruppo")
    # D-60: classificazione_votazione (derivata, step tipi) riceve la colonna sottotipo
    colonne = {r[0] for r in con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'classificazione_votazione'").fetchall()}
    if colonne and "sottotipo" not in colonne:
        con.execute("DROP TABLE classificazione_votazione")
    # T2.5: posizione_partito come posizione_gruppo (D-55), profilo_tema con pct_non_votante e pct_diviso, ramo
    # 'parlamento' in statistiche_persona, profilo_tema e affinita (affinita senza chiave primaria). Tutte derivate.
    nuove = {"posizione_partito": "motivo_non_calcolato", "profilo_tema": "pct_non_votante"}
    for tabella, colonna in nuove.items():
        colonne = {r[0] for r in con.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = ?", [tabella]).fetchall()}
        if colonne and colonna not in colonne:
            con.execute(f"DROP TABLE {tabella}")
    for tabella in ("statistiche_persona", "affinita"):
        vincolo = con.execute(
            "SELECT string_agg(constraint_text, ' ') FROM duckdb_constraints() WHERE table_name = ?", [tabella]).fetchone()[0]
        if vincolo and ("'parlamento'" not in vincolo or (tabella == "affinita" and "PRIMARY KEY" in vincolo)):
            con.execute(f"DROP TABLE {tabella}")


def _migra_temi(con: duckdb.DuckDBPyConnection) -> None:
    """T2.3 (D-63): `atto_tema` e la vecchia `votazione_tema` (con FK e metodi 'regole'/'llm') non sono mai state usate
    e sono vuote; si eliminano, lo schema crea `provvedimento_tema` e la nuova `votazione_tema` (derivate)."""
    for tabella in ("atto_tema", "votazione_tema"):
        colonne = {r[0] for r in con.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = ?", [tabella]).fetchall()}
        if colonne and "motivo_nullo" not in colonne:
            if con.execute(f"SELECT count(*) FROM {tabella}").fetchone()[0]:
                raise RuntimeError(f"{tabella} non è vuota: migrazione T2.3 da verificare a mano")
            con.execute(f"DROP TABLE {tabella}")


def _migra_atti(con: duckdb.DuckDBPyConnection) -> None:
    """T2.1: colonne nuove di `atto` e `firma_atto`. La tabella `atto` è referenziata da `votazione` e non si
    può ricreare: le colonne si aggiungono (ALTER TABLE ADD COLUMN è permesso)."""
    nuove = {"atto": ["natura_fonte TEXT", "iniziativa_fonte TEXT", "legge_data DATE", "id_ddl_senato TEXT",
                      "nota_collegamento TEXT", "tipo_fonte_uri TEXT"],
             "firma_atto": ["data_ritiro DATE"],
             # D-70: sezione a parte della votazione (mozione, immunita); la CHECK c'è solo nei DB nuovi (schema.sql)
             "votazione": ["sezione TEXT"]}
    for tabella, colonne_nuove in nuove.items():
        colonne = {r[0] for r in con.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = ?", [tabella]).fetchall()}
        if not colonne:
            continue
        for definizione in colonne_nuove:
            if definizione.split()[0] not in colonne:
                con.execute(f"ALTER TABLE {tabella} ADD COLUMN {definizione}")


def _migra_provvedimento_tema(con: duckdb.DuckDBPyConnection) -> None:
    """D-70: `provvedimento_tema.metodo` ammette 'regola_categoria'. Tabella derivata (step temi): si elimina e lo
    schema la ricrea se il vincolo non lo prevede."""
    vincolo = con.execute("SELECT string_agg(constraint_text, ' ') FROM duckdb_constraints() "
                          "WHERE table_name = 'provvedimento_tema'").fetchone()[0]
    if vincolo and "regola_categoria" not in vincolo:
        con.execute("DROP TABLE provvedimento_tema")
    # D-76: colonne della traccia della fusione dei temi
    colonne = {r[0] for r in con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'provvedimento_tema'").fetchall()}
    if colonne and "tema_fuso_da" not in colonne:
        con.execute("DROP TABLE provvedimento_tema")


def _svuota_profili_se_temi_cambiati(con: duckdb.DuckDBPyConnection, righe_temi: list[tuple]) -> None:
    """`profilo_tema` (derivata, step metriche) referenzia `tema`: DuckDB non permette di aggiornare o cancellare una
    riga di `tema` referenziata. Se temi.csv cambia (D-76, fusione dei temi) i profili si svuotano qui, fuori dalla
    transazione del caricamento, e lo step `metriche` li ricalcola."""
    if not con.execute("SELECT count(*) FROM information_schema.tables WHERE table_name = 'profilo_tema'").fetchone()[0]:
        return
    colonne = CSV_TABELLE["tema"][1]
    n = con.execute("SELECT count(*) FROM profilo_tema").fetchone()[0]
    if n and (_righe_cambiate(con, "tema", colonne, righe_temi) or con.execute(
            "SELECT count(*) FROM tema WHERE NOT list_contains(?, id)", [[r[0] for r in righe_temi]]).fetchone()[0]):
        con.execute("DELETE FROM profilo_tema")
        log.warning("temi.csv cambiato: %d righe di profilo_tema cancellate, da ricalcolare con --step metriche", n)


def _migra_schede(con: duckdb.DuckDBPyConnection) -> None:
    """T2.6 (D-39, D-40 aggiornamento del 20/10/2026): `scheda_editoriale` passa dalla chiave `votazione_id` a
    `provvedimento_id`. La tabella non è mai stata riempita: si elimina e lo schema la ricrea; se non è vuota ci si
    ferma (migrazione da verificare a mano)."""
    colonne = {r[0] for r in con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'scheda_editoriale'").fetchall()}
    if colonne and "provvedimento_id" not in colonne:
        if con.execute("SELECT count(*) FROM scheda_editoriale").fetchone()[0]:
            raise RuntimeError("scheda_editoriale non è vuota: migrazione T2.6 da verificare a mano")
        con.execute("DROP TABLE scheda_editoriale")


def _migra_periodo_senza_gruppo(con: duckdb.DuckDBPyConnection) -> None:
    """D-155: `periodo_senza_gruppo.data_fine` ammette NULL (periodo aperto). Tabella foglia ricaricata dal CSV a ogni
    init_db: si elimina e lo schema la ricrea se la colonna è ancora NOT NULL."""
    nullable = con.execute("SELECT is_nullable FROM information_schema.columns "
                           "WHERE table_name = 'periodo_senza_gruppo' AND column_name = 'data_fine'").fetchone()
    if nullable and nullable[0] == "NO":
        con.execute("DROP TABLE periodo_senza_gruppo")


def connect(path: Path | str | None = None, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    path = Path(path or config.DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path), read_only=read_only)


def _read_csv(nome_file: str, colonne: list[str]) -> list[tuple]:
    """Legge un CSV editoriale; le celle vuote diventano NULL, mai stringhe vuote o zeri."""
    path = config.MAPPATURE_DIR / nome_file
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        mancanti = set(colonne) - set(reader.fieldnames or [])
        if mancanti:
            raise ValueError(f"{nome_file}: colonne mancanti {sorted(mancanti)}")
        return [
            tuple((row[c].strip() or None) if row[c] is not None else None for c in colonne)
            for row in reader
            if any((v or "").strip() for v in row.values())
        ]


def _righe_cambiate(con: duckdb.DuckDBPyConnection, tabella: str, colonne: list[str], righe: list[tuple]) -> list[tuple]:
    """Righe del CSV nuove o diverse da quelle nel DB (confronto come testo). L'upsert di DuckDB riscrive anche le
    colonne con FK (es. partito.coalizione_2022_id) e fallisce se la riga è referenziata da una tabella derivata
    (posizione_partito, T2.5) anche a valore invariato: le righe uguali non si riscrivono.
    La colonna `note` non conta nel confronto: è interna (mai negli export) e un cambio del solo testo della nota su una
    riga referenziata farebbe fallire l'upsert. Una riga nuova o con un altro campo cambiato riscrive anche la nota."""
    da_confrontare = [i for i, c in enumerate(colonne) if c != "note"]

    def testo(r):
        return tuple(None if r[i] is None else str(r[i]) for i in da_confrontare)
    esistenti = {r[0]: testo(r) for r in con.execute(f"SELECT {', '.join(colonne)} FROM {tabella}").fetchall()}
    return [r for r in righe if esistenti.get(r[0]) != testo(r)]


def init_db(con: duckdb.DuckDBPyConnection | None = None) -> dict[str, int]:
    """Crea lo schema e (ri)carica le tabelle editoriali. Restituisce le righe caricate per tabella."""
    own = con is None
    con = con or connect()
    try:
        _migra_mappe_partito(con)
        _migra_tabelle_metriche(con)
        _migra_atti(con)
        _migra_temi(con)
        _migra_schede(con)
        _migra_provvedimento_tema(con)
        _migra_periodo_senza_gruppo(con)
        con.execute(config.SCHEMA_PATH.read_text(encoding="utf-8"))

        dati: dict[str, tuple[list[str], list[tuple]]] = {
            "fonte": (["id", "nome", "url", "licenza", "attribuzione"], FONTI),
        }
        for tabella, (file, colonne) in CSV_TABELLE.items():
            dati[tabella] = (colonne, _read_csv(file, colonne))

        # DuckDB non permette di cancellare una riga padre nella stessa transazione in cui
        # se ne cancellano i figli, e più avanti le tabelle da fonte referenzieranno questi
        # id: quindi upsert sulle tabelle con chiave `id`, cancellazione mirata delle righe
        # sparite dal CSV, e ricarica completa solo per le tabelle foglia.
        for tabella in FOGLIE:
            con.execute(f"DELETE FROM {tabella}")
        _svuota_profili_se_temi_cambiati(con, dati["tema"][1])
        con.execute("BEGIN TRANSACTION")
        try:
            for tabella in ORDINE_CARICAMENTO:
                colonne, righe = dati[tabella]
                if not righe:
                    continue
                segnaposti = ", ".join("?" * len(colonne))
                sql = f"INSERT INTO {tabella} ({', '.join(colonne)}) VALUES ({segnaposti})"
                if colonne[0] == "id":
                    aggiorna = ", ".join(f"{c} = excluded.{c}" for c in colonne[1:])
                    sql += f" ON CONFLICT (id) DO UPDATE SET {aggiorna}"
                    righe = _righe_cambiate(con, tabella, colonne, righe)
                    if not righe:
                        continue
                con.executemany(sql, righe)
            for tabella in reversed(ORDINE_CARICAMENTO):
                colonne, righe = dati[tabella]
                if colonne[0] == "id":
                    # se una riga tolta dal CSV è ancora referenziata, la FK fa fallire il run: è voluto
                    ids = [r[0] for r in righe]
                    con.execute(f"DELETE FROM {tabella} WHERE NOT list_contains(?, id)", [ids])
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise

        conteggi = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ORDINE_CARICAMENTO}
        log.info("init_db: %s", ", ".join(f"{t}={n}" for t, n in conteggi.items()))
        return conteggi
    finally:
        if own:
            con.close()
