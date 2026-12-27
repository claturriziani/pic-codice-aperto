"""Dataset pubblico (T2.7, prompt S2-06): data/processed/open/, CC BY-SA 4.0 (D-11), solo da fonti ufficiali.

- Escluse tutte le righe delle votazioni con `fonte_id = 'openpolis'` (D-27, D-44, D-61): votazioni, voti, posizioni,
  temi, votazioni principali e note di quelle votazioni. Restano il loro elenco in `votazioni_mancanti_fonte` e il
  collegamento all'atto ufficiale (`votazioni_atti`, metodo `decisione_documentata`, D-69). I numeri esclusi si
  rileggono dal DB e vanno nel README.
- Nessuna colonna interna: `votazione.note`, `votazione.atto_id` (D-56), `votazione_atto.nota`, `atto.nota_collegamento`,
  `provvedimento_tema.nota_override` e colonne `*_regola` (D-65), `persona.id_openpolis`, le colonne `note` delle mappature,
  chi ha approvato o verificato (le scelte sono «della redazione», regola 10 di CLAUDE.md), i colori.
- Ogni tabella in CSV e Parquet; i voti solo in Parquet, partizionati per ramo e anno.
- `manifest.json`: file, righe, byte, sha256, data; `README.md` con il dizionario dei campi (export_dizionario.py) e
  `LICENSE.txt`.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
from datetime import date, datetime
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow.parquet as pq

import config
import export_dizionario as D
import mozioni as moz
from metrics import TIPI_ESCLUSI, _sql_lista
from export_sito import (SQL_ANOMALIE_FONTE, Contesto, _composizione, _kpi, carica_votazioni, coesione,
                         composizione_alla_data, periodi_partito, provvedimenti, run_controlli)

log = logging.getLogger("export_open")

UFFICIALI = "SELECT id FROM votazione WHERE fonte_id <> 'openpolis'"

# nome del file -> SELECT. L'ordine è quello del README.
TABELLE: dict[str, str] = {
    "fonti": "SELECT id, nome, url, licenza, attribuzione FROM fonte WHERE id <> 'openpolis' ORDER BY id",
    "persone": """SELECT id, nome, cognome, nome_fonte, cognome_fonte, genere, data_nascita, luogo_nascita, foto_url,
                         uri_camera, uri_senato, fonte_id, fonte_uri FROM persona ORDER BY id""",
    "mandati": """SELECT id, persona_id, ramo, tipo, data_inizio, data_fine, motivo_fine, circoscrizione, collegio, sistema,
                         lista_elezione, fonte_id, fonte_uri FROM mandato ORDER BY persona_id, data_inizio""",
    "gruppi": """SELECT g.id, g.ramo, g.nome_ufficiale, g.sigla, COALESCE(b.nome_breve, g.sigla) AS nome_breve, g.data_inizio, g.data_fine, g.fonte_id, g.fonte_uri
                 FROM gruppo g LEFT JOIN gruppo_nome_breve b ON b.gruppo_id = g.id ORDER BY g.id""",
    "gruppi_denominazioni": """SELECT gruppo_id, nome, sigla, data_inizio, data_fine, fonte_id, fonte_uri
                               FROM gruppo_denominazione ORDER BY gruppo_id, data_inizio""",
    "adesioni": """SELECT persona_id, gruppo_id, componente, data_inizio, data_fine, fonte_id, fonte_uri
                   FROM adesione_gruppo ORDER BY persona_id, data_inizio""",
    "periodi_senza_gruppo": """SELECT persona_id, ramo, data_inizio, data_fine, fonte_uri FROM periodo_senza_gruppo
                               ORDER BY persona_id, data_inizio""",
    "presidenze_assemblea": """SELECT persona_id, ramo, data_inizio, data_fine, fonte_uri FROM presidenza_assemblea
                               ORDER BY ramo, data_inizio""",
    "incarichi": """SELECT id, persona_id, tipo, organo, ruolo, data_inizio, data_fine, fonte_id, fonte_uri FROM incarico
                    ORDER BY persona_id, data_inizio NULLS LAST, id""",
    "sedute": "SELECT id, ramo, numero, data, fonte_uri FROM seduta ORDER BY ramo, data, id",
    "votazioni": f"""SELECT id, ramo, seduta_id, data, numero, oggetto, array_to_string(atti_fonte, ' | ') AS atti_fonte, tipo,
                            tipo_fonte, finale_fonte, fiducia_fonte, modalita, esito, presenti, votanti, favorevoli,
                            contrari, astenuti, maggioranza, is_principale, sezione,
                            tipo IN ({_sql_lista(TIPI_ESCLUSI)}) AS esclusa_dal_conteggio, fonte_id, fonte_uri
                     FROM votazione WHERE id IN ({UFFICIALI}) ORDER BY ramo, data, numero, id""",
    "voti_non_attribuiti": f"""SELECT votazione_id, uri_fonte, espressione_fonte, nota_fonte, gruppo_fonte_id
                               FROM voto_non_attribuito WHERE votazione_id IN ({UFFICIALI}) ORDER BY ALL""",
    "atti": """SELECT id, ramo, tipo, numero, titolo, data_presentazione, iniziativa, iniziativa_fonte, natura_fonte, stato,
                      atto_collegato_id, id_ddl_senato, legge_numero, legge_data, url_normattiva, descrittori, tipo_fonte_uri,
                      fonte_id, fonte_uri FROM atto ORDER BY id""",
    "atti_commissioni": """SELECT atto_id, commissione_uri, commissione_nome, tipo, sede, data_assegnazione, fonte_id,
                                  fonte_uri FROM atto_commissione ORDER BY ALL""",
    "firme": "SELECT atto_id, persona_id, tipo, data_firma, data_ritiro FROM firma_atto ORDER BY atto_id, persona_id",
    # comprese le righe `decisione_documentata` delle votazioni escluse (D-69; precisazione dell'01/11/2026): id della
    # votazione (in votazioni_mancanti_fonte) e atto ufficiale, nessun dato Openpolis
    "votazioni_atti": """SELECT votazione_id, atto_uri, atto_id, metodo, motivo_non_collegato FROM votazione_atto
                         ORDER BY votazione_id, atto_uri""",
    "votazioni_documenti": f"""SELECT votazione_id, documento_id, numero_romano, numero, tipo_documento, titolo, metodo,
                                      fonte_uri FROM votazione_documento WHERE votazione_id IN ({UFFICIALI}) ORDER BY ALL""",
    "temi": "SELECT id, nome, descrizione, ordine FROM tema ORDER BY ordine",
    "provvedimenti_temi": """SELECT provvedimento_id, tema_id, tema_secondario_id, metodo, stato, confidenza, motivo_nullo,
                                    tema_fuso_da, tema_secondario_fuso_da
                             FROM provvedimento_tema ORDER BY provvedimento_id""",
    "votazioni_temi": f"""SELECT votazione_id, tema_id, metodo, provvedimento_id, motivo_nullo FROM votazione_tema
                          WHERE votazione_id IN ({UFFICIALI}) ORDER BY votazione_id""",
    # votazioni senza tema (D-67 esteso): stesso elenco del catalogo del sito; riferimenti di mozioni e immunità in
    # mozioni_votazioni e votazioni_documenti
    "votazioni_senza_tema": f"""SELECT z.id AS votazione_id, z.ramo, z.data, z.tipo, vt.motivo_nullo, z.sezione, z.esito,
                                       z.fonte_id, z.fonte_uri
                                FROM votazione z JOIN votazione_tema vt ON vt.votazione_id = z.id
                                WHERE vt.tema_id IS NULL AND z.id IN ({UFFICIALI}) ORDER BY z.ramo, z.data, z.numero, z.id""",
    # conteggi delle pagine dei temi: tipo della classificazione per regola, votazione principale come tipo a sé
    "temi_tipi_votazione": """WITH x AS (
                                  SELECT vt.tema_id, z.ramo, CASE WHEN z.is_principale THEN 'principale' ELSE z.tipo END AS tipo
                                  FROM votazione z JOIN votazione_tema vt ON vt.votazione_id = z.id WHERE vt.tema_id IS NOT NULL)
                              SELECT tema_id, ramo, tipo, count(*) AS n_votazioni FROM (
                                  SELECT * FROM x UNION ALL SELECT tema_id, 'parlamento', tipo FROM x)
                              GROUP BY ALL ORDER BY tema_id, ramo, tipo""",
    "votazioni_principali": f"""SELECT votazione_id, categoria, provvedimento_id, metodo_collegamento, motivo_non_collegato
                                FROM votazione_principale WHERE votazione_id IN ({UFFICIALI}) ORDER BY votazione_id""",
    "schede": """SELECT provvedimento_id, titolo_chiaro, cosa_prevede, contesto, aggiornata_il FROM scheda_editoriale
                 WHERE stato = 'pubblicata' ORDER BY provvedimento_id""",
    "note_anomalie": f"""SELECT tipo_oggetto, oggetto_id, nota, approvata_il FROM nota_anomalia
                         WHERE stato = 'approvata' AND NOT (tipo_oggetto = 'votazione' AND oggetto_id NOT IN ({UFFICIALI}))
                         ORDER BY ALL""",
    "partiti": """SELECT p.id, p.nome, p.sigla, b.nome_breve, p.coalizione_2022_id FROM partito p
                  LEFT JOIN partito_nome_breve b ON b.id = p.id ORDER BY p.id""",
    "coalizioni": "SELECT id, nome, tipo, ordine FROM coalizione ORDER BY tipo, ordine",
    "governi": "SELECT id, nome, data_inizio, data_fine FROM governo ORDER BY data_inizio",
    "partiti_governo": """SELECT partito_id, governo_id, ruolo, data_inizio, data_fine, fonte_uri FROM partito_governo
                          ORDER BY partito_id, data_inizio""",
    "gruppi_partiti": """SELECT gruppo_id, componente, partito_id, stato_partito, data_inizio, data_fine, fonte_uri
                         FROM mappa_gruppo_partito ORDER BY gruppo_id, componente NULLS FIRST, data_inizio""",
    "persone_partiti": """SELECT persona_id, partito_id, stato_partito, data_inizio, data_fine, fonte_uri
                          FROM mappa_persona_partito ORDER BY persona_id, data_inizio""",
    "posizioni_gruppi": f"""SELECT * FROM posizione_gruppo WHERE votazione_id IN ({UFFICIALI})
                            ORDER BY votazione_id, gruppo_id""",
    "posizioni_partiti": f"""SELECT * FROM posizione_partito WHERE votazione_id IN ({UFFICIALI})
                             ORDER BY votazione_id, partito_id""",
    "posizioni_coalizioni": f"""SELECT * FROM posizione_coalizione WHERE votazione_id IN ({UFFICIALI})
                                ORDER BY votazione_id, coalizione_id""",
    "statistiche_persone": """SELECT * EXCLUDE (calcolato_il, n_atti_primo_firmatario, n_atti_cofirmatario) FROM statistiche_persona ORDER BY persona_id, ramo""",
    "presenze_mensili": "SELECT * FROM presenza_mensile ORDER BY persona_id, ramo, mese",
    "profili_tema": "SELECT * FROM profilo_tema ORDER BY ALL",
    "affinita": "SELECT * FROM affinita ORDER BY soggetto_tipo, ramo, tema_id NULLS FIRST, a_id, b_id",
    "votazioni_mancanti_fonte": """SELECT votazione_id, ramo, data, seduta, rilevata_da, rilevata_il
                                   FROM votazione_mancante_fonte ORDER BY ramo, data, votazione_id""",
    "anomalie_fonte": f"""SELECT a.*, n.nota FROM ({SQL_ANOMALIE_FONTE}) a
                          LEFT JOIN nota_anomalia n ON n.tipo_oggetto = 'votazione' AND n.oggetto_id = a.votazione_id
                               AND n.stato = 'approvata' ORDER BY a.ramo, a.data, a.votazione_id""",
}

# Mappature editoriali in CSV letti così come sono, senza le colonne interne (note, chi ha verificato).
MAPPATURE_CSV: dict[str, tuple[str, list[str]]] = {
    "commissioni_temi": ("commissioni_temi.csv", ["commissione_nome", "temi_candidati", "corrispondenza",
                                                  "n_provvedimenti_con_voti"]),
    "fiducie_da_resoconto": ("fiducie_da_resoconto.csv", ["votazione_id", "fonte_uri", "verificato_il"]),
    "correzioni_nomi": ("correzioni_nomi.csv", ["persona_id", "campo", "valore_fonte", "valore_corretto", "fonte"]),
}

# Le metriche aggregate (statistiche, profili, affinità) comprendono i voti delle votazioni Openpolis, come nel sito
# (D-27, punto 3-bis): il README lo dichiara. Le righe per votazione (posizioni) le escludono.


def _scrivi(con: duckdb.DuckDBPyConnection, nome: str, sql: str, manifest: list[dict]) -> None:
    for fmt, opz in (("csv", "FORMAT CSV, HEADER"), ("parquet", "FORMAT PARQUET, COMPRESSION ZSTD")):
        path = config.OPEN_DIR / f"{nome}.{fmt}"
        con.execute(f"COPY ({sql}) TO '{path}' ({opz})")
    n = con.execute(f"SELECT count(*) FROM ({sql})").fetchone()[0]
    for fmt in ("csv", "parquet"):
        manifest.append(_voce(config.OPEN_DIR / f"{nome}.{fmt}", n))


def _voce(path: Path, righe: int | None) -> dict:
    h = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"file": str(path.relative_to(config.OPEN_DIR)), "righe": righe, "byte": path.stat().st_size, "sha256": h}


def _df(con: duckdb.DuckDBPyConnection, nome: str, df: pd.DataFrame, manifest: list[dict]) -> None:
    con.register("_df_export", df)
    try:
        _scrivi(con, nome, "SELECT * FROM _df_export", manifest)
    finally:
        con.unregister("_df_export")


def numeri_openpolis(con: duckdb.DuckDBPyConnection) -> dict:
    """Votazioni e voti con fonte Openpolis, riletti dal DB (esclusi dal dataset)."""
    rs = con.execute("""SELECT v.id, v.ramo, v.data, v.fonte_uri, count(x.persona_id) FROM votazione v
                        LEFT JOIN voto x ON x.votazione_id = v.id WHERE v.fonte_id = 'openpolis'
                        GROUP BY ALL ORDER BY v.data""").fetchall()
    # totali verificati dalla redazione sul resoconto stenografico ufficiale (config.TOTALI_RESOCONTO)
    return {"votazioni": [{"id": r[0], "ramo": r[1], "data": r[2], "voti": r[4],
                           "resoconto": config.TOTALI_RESOCONTO.get(r[0], {}).get("fonte_uri")} for r in rs],
            "n_votazioni": len(rs), "n_voti": sum(r[4] for r in rs),
            "per_ramo": {ramo: {"votazioni": sum(1 for r in rs if r[1] == ramo),
                                "voti": sum(r[4] for r in rs if r[1] == ramo)} for ramo in ("camera", "senato")}}


def esporta(con: duckdb.DuckDBPyConnection, refresh: bool = False) -> dict:
    """Scrive il dataset in una cartella nuova; restituisce il manifest."""
    run_id = run_controlli(con)
    ctx = Contesto(con, run_id, refresh)
    if not config.SENSIBILITA_SOGLIE_CSV.exists():
        raise FileNotFoundError(f"{config.SENSIBILITA_SOGLIE_CSV} mancante: lanciare --step metodo-qa")
    if config.OPEN_DIR.exists():
        shutil.rmtree(config.OPEN_DIR)
    config.OPEN_DIR.mkdir(parents=True)
    manifest: list[dict] = []

    for nome, sql in TABELLE.items():
        _scrivi(con, nome, sql, manifest)

    # voti: solo Parquet, partizionati per ramo e anno (milioni di righe)
    voti_dir = config.OPEN_DIR / "voti"
    con.execute(f"""
        COPY (SELECT v.votazione_id, z.data, v.persona_id, v.espressione, v.gruppo_id, v.gruppo_fonte_id, v.stato_gruppo,
                     v.presidente_turno, z.fonte_id, z.fonte_uri, z.ramo, year(z.data) AS anno
              FROM voto v JOIN votazione z ON z.id = v.votazione_id
              WHERE z.fonte_id <> 'openpolis' ORDER BY z.data, v.votazione_id, v.persona_id)
        TO '{voti_dir}' (FORMAT PARQUET, COMPRESSION ZSTD, PARTITION_BY (ramo, anno))""")
    for path in sorted(voti_dir.rglob("*.parquet")):
        n = con.execute(f"SELECT count(*) FROM read_parquet('{path}')").fetchone()[0]
        manifest.append(_voce(path, n))

    for nome, (file, colonne) in MAPPATURE_CSV.items():
        _df(con, nome, pd.read_csv(config.MAPPATURE_DIR / file, usecols=colonne, dtype=str)[colonne], manifest)
    _df(con, "sensibilita_soglie", pd.read_csv(config.SENSIBILITA_SOGLIE_CSV), manifest)

    vot = carica_votazioni(con)
    righe_aic = moz._query("camera", refresh)
    provv = provvedimenti(con, vot, moz.schede_camera(righe_aic) if righe_aic is not None else None)
    ufficiali = {r[0] for r in con.execute(UFFICIALI).fetchall()}
    _df(con, "provvedimenti", pd.DataFrame([{
        "provvedimento_id": p["id"], "tipo": p["tipo"], "titolo": p["titolo"], "titolo_fonte_uri": p["titolo_fonte_uri"],
        "atti": " | ".join(a["atto_id"] or a["atto_uri"] for a in p["atti"]),
        "votazioni_principali": " | ".join(t["votazione_id"] for t in p["percorso"] if t["votazione_id"] in ufficiali)}
        for p in sorted(provv.values(), key=lambda p: p["id"])],
        columns=["provvedimento_id", "tipo", "titolo", "titolo_fonte_uri", "atti", "votazioni_principali"]), manifest)
    mz = moz.mozioni(con, refresh=refresh)
    _df(con, "mozioni", pd.DataFrame([{
        "mozione_id": m["id"], "ramo": m["ramo"], "numero": m["numero"], "titolo": m["titolo"],
        "titolo_fonte_uri": m["titolo_fonte_uri"], "primo_firmatario": m["primo_firmatario"],
        "primo_firmatario_persona_id": m["primo_firmatario_persona_id"],
        "primo_firmatario_fonte_uri": m["primo_firmatario_fonte_uri"], "motivo_primo_firmatario": m["motivo_primo_firmatario"],
        "testo_uri": m["testo_uri"], "atti_fonte_uri": " | ".join(m["atti_fonte_uri"])} for m in mz],
        columns=["mozione_id", "ramo", "numero", "titolo", "titolo_fonte_uri", "primo_firmatario",
                 "primo_firmatario_persona_id", "primo_firmatario_fonte_uri", "motivo_primo_firmatario", "testo_uri",
                 "atti_fonte_uri"]),
        manifest)
    _df(con, "mozioni_votazioni", pd.DataFrame(
        [{"mozione_id": m["id"], "votazione_id": v["id"]} for m in mz for v in m["votazioni"] if v["id"] in ufficiali],
        columns=["mozione_id", "votazione_id"]), manifest)
    _df(con, "mozioni_firmatari_senato", pd.DataFrame(
        [{"mozione_id": m["id"], "atto_uri": a["atto_uri"], "data_presentazione": a["data_presentazione"],
          "firmatario": f["testo"], "senatore_uri": f["senatore_uri"]}
         for m in mz for a in m["firmatari"] for f in a["firmatari"]],
        columns=["mozione_id", "atto_uri", "data_presentazione", "firmatario", "senatore_uri"]), manifest)

    # composizione e KPI della home e delle pagine di ramo (D-38, D-74)
    comp = _composizione(con, ctx)
    _df(con, "composizione_rami", pd.DataFrame([{
        "ramo": c["ramo"], "alla_data": c["alla_data"], "in_carica": c["in_carica"], "seggi_totali": c["seggi_totali"],
        "seggi_vacanti": c["seggi_vacanti"], "vacanti_dal": c["vacanti_dal"], "vacanti_fonte_uri": " | ".join(c["vacanti_fonte_uri"])}
        for c in comp.values()]), manifest)
    _df(con, "seggi_gruppi", pd.DataFrame([{"ramo": c["ramo"], "alla_data": c["alla_data"], "gruppo_id": g["gruppo_id"],
                                             "seggi": g["seggi"]} for c in comp.values() for g in c["gruppi"]]), manifest)
    # D-92 (b): composizione dopo le elezioni 2022 e alla data dei dati, dalle adesioni con date
    brevi = dict(con.execute("SELECT gruppo_id, nome_breve FROM gruppo_nome_breve").fetchall())
    date_comp = (("elezioni_2022", config.DATA_COMPOSIZIONE_2022), ("oggi", ctx.aggiornato_il))
    cd = [(rif, composizione_alla_data(con, ramo, d, brevi)) for rif, d in date_comp for ramo in ("camera", "senato")]
    _df(con, "composizione_rami_date", pd.DataFrame([{
        "ramo": c["ramo"], "data": c["alla_data"], "riferimento": rif, "in_carica": c["in_carica"],
        "seggi_totali": c["seggi_totali"], "seggi_vacanti": c["seggi_vacanti"], "senza_gruppo": len(c["senza_gruppo"])}
        for rif, c in cd]), manifest)
    _df(con, "composizione_gruppi_date", pd.DataFrame([{
        "ramo": c["ramo"], "data": c["alla_data"], "riferimento": rif, "gruppo_id": g["gruppo_id"], "nome": g["nome"],
        "sigla": g["sigla"], "seggi": g["seggi"]} for rif, c in cd for g in c["gruppi"]]), manifest)
    _df(con, "kpi_rami", pd.DataFrame([{k: v for k, v in r.items() if k not in ("etichette", "motivo")}
                                        for r in _kpi(con).values()]), manifest)

    # valori derivati mostrati sul sito: medie di coesione, periodi di partito delle persone, soglie delle posizioni
    _df(con, "coesione", pd.DataFrame([
        {"soggetto_tipo": tipo, "soggetto_id": s, **{k: r[k] for k in ("ramo", "media_tutte", "n_votazioni_tutte",
                                                                     "media_principali", "n_votazioni_principali")}}
        for tipo, tabella, colonna, parl in (("gruppo", "posizione_gruppo", "gruppo_id", False),
                                             ("partito", "posizione_partito", "partito_id", True),
                                             ("coalizione", "posizione_coalizione", "coalizione_id", True))
        for s, rs in coesione(con, tabella, colonna, con_parlamento=parl).items() for r in rs]), manifest)
    _df(con, "persone_partiti_periodi", pd.DataFrame(periodi_partito(con),
        columns=["persona_id", "ramo", "partito_id", "stato_partito", "dal", "al", "n_voti"]), manifest)
    _df(con, "soglie", pd.DataFrame([
        {"soglia": "maggioranza_gruppo", "valore": config.SOGLIA_MAGGIORANZA_GRUPPO},
        {"soglia": "divario_diviso", "valore": config.SOGLIA_DIVARIO_DIVISO},
        {"soglia": "presenza_gruppo", "valore": config.SOGLIA_PRESENZA_GRUPPO},
        {"soglia": "anomalie_fonte", "valore": config.SOGLIA_ANOMALIE_FONTE}]), manifest)

    op = numeri_openpolis(con)
    colonne = {v["file"]: _colonne(config.OPEN_DIR / v["file"]) for v in manifest if v["file"].endswith(".parquet")}
    (config.OPEN_DIR / "README.md").write_text(D.readme(ctx, manifest, colonne, op), encoding="utf-8")
    (config.OPEN_DIR / "LICENSE.txt").write_text(D.LICENZA, encoding="utf-8")
    for f in ("README.md", "LICENSE.txt"):
        manifest.append(_voce(config.OPEN_DIR / f, None))
    # D-92 (g), U1: descrizione, perimetro e colonne di ogni file, per la pagina Dati
    for v in manifest:
        v.update(D.voce_manifest(v["file"], colonne))
    out = {"generato_il": datetime.now().isoformat(timespec="seconds"), "aggiornato_il": ctx.aggiornato_il.isoformat(),
           "ultimo_dato": {k: v.isoformat() if v else None for k, v in ctx.ultimo_dato.items()}, "run_controlli": run_id,
           "licenza": "CC BY-SA 4.0", "votazioni_openpolis_escluse": op["n_votazioni"], "voti_openpolis_esclusi": op["n_voti"],
           "file": manifest}
    (config.OPEN_DIR / "manifest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("dataset pubblico: %d file; esclusi %d votazioni e %d voti Openpolis", len(manifest), op["n_votazioni"],
             op["n_voti"])
    return out


def _colonne(path: Path) -> list[str]:
    return pq.read_schema(path).names
