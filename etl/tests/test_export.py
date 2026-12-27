"""Export del sito e dataset pubblico (T2.7, prompt S2-06): D-54 (niente export con bloccanti), esclusione dei voti
Openpolis dagli open data (D-27, D-44, D-61), schema dei JSON e tipi TypeScript, dimensioni, valori null con motivo,
niente colori né testi interni, dizionario dei dati completo, mozioni (D-70)."""

import json
import re
from pathlib import Path

import duckdb
import pyarrow.parquet as pq
import pytest
from pydantic import ValidationError

import config
import db
import export_dizionario as D
import export_open
import export_schema as S
import export_sito
import metrics
import mozioni

OP = "camera_2024_0396_fiducia_c2164"  # votazione con voti Openpolis (D-27); la nota approvata è in note_anomalie.csv
UFF = "camera_2024_0400_001"


# nome del titolare del sito (web/src/lib/site.ts): non deve mai comparire negli export
NOME_TITOLARE = re.search(r'TITOLARE[^}]*?nome: "(\w+)', (config.ROOT / "web" / "src" / "lib" / "site.ts").read_text(encoding="utf-8")).group(1)


@pytest.fixture
def con(tmp_path, monkeypatch):
    c = db.connect(tmp_path / "test.duckdb")
    db.init_db(c)
    c.execute("DELETE FROM presidenza_assemblea_manuale")
    c.execute("DELETE FROM periodo_senza_gruppo")
    c.execute("INSERT INTO gruppo (id, ramo, nome_ufficiale, sigla) VALUES ('g1', 'camera', 'Gruppo 1', 'G1')")
    c.execute("DELETE FROM mappa_gruppo_partito")
    c.execute("DELETE FROM mappa_persona_partito")
    c.execute("""INSERT INTO mappa_gruppo_partito VALUES ('g1', NULL, 'fdi', 'partito', DATE '2022-10-13', NULL,
                 'test://mappa', 'nota interna')""")
    c.execute("UPDATE partito SET colore_hex = '#A1B2C3'")
    for i in range(1, 4):
        c.execute("INSERT INTO persona (id, nome, cognome, id_openpolis) VALUES (?, 'Nome', ?, 'op123')", [f"p{i}", f"P{i}"])
        c.execute("INSERT INTO mandato (id, persona_id, ramo, data_inizio) VALUES (?, ?, 'camera', DATE '2022-10-13')",
                  [f"m{i}", f"p{i}"])
        c.execute("""INSERT INTO adesione_gruppo (persona_id, gruppo_id, data_inizio, fonte_uri)
                     VALUES (?, 'g1', DATE '2022-10-13', 'test://a')""", [f"p{i}"])
    c.execute("""INSERT INTO atto (id, ramo, tipo, numero, titolo, data_presentazione, id_ddl_senato, fonte_uri,
                                   nota_collegamento)
                 VALUES ('camera_ac_1', 'camera', 'ddl', '1', 'Titolo ufficiale', DATE '2024-01-01', '999',
                         'test://atto', 'nota interna')""")
    for vid, fonte, uri, note in [(UFF, "camera_sparql", "test://ufficiale", None),
                                  (OP, "openpolis", "https://openpolis/api", "titolo Openpolis interno")]:
        c.execute("""INSERT INTO votazione (id, ramo, data, numero, oggetto, tipo, modalita, esito, favorevoli, contrari,
                                            astenuti, is_principale, fonte_id, fonte_uri, note)
                     VALUES (?, 'camera', DATE '2024-12-10', 1, 'Votazione finale – Titolo ufficiale', 'finale',
                             'nominale', 'approvata', 2, 1, 0, TRUE, ?, ?, ?)""", [vid, fonte, uri, note])
        for p, e in [("p1", "favorevole"), ("p2", "favorevole"), ("p3", "contrario")]:
            c.execute("INSERT INTO voto VALUES (?, ?, ?, 'g1', NULL, NULL, 'registrato')", [vid, p, e])
        c.execute("INSERT INTO votazione_principale VALUES (?, 'finale_legge', '999', 'fonte', NULL, NULL)", [vid])
        c.execute("INSERT INTO votazione_tema VALUES (?, 'sanita', 'ereditato', '999', NULL)", [vid])
        c.execute("INSERT INTO votazione_atto VALUES (?, 'test://atto', 'camera_ac_1', NULL, ?, 'incerto, nota interna')",
                  [vid, "fonte" if fonte != "openpolis" else "decisione_documentata"])
        c.execute("INSERT INTO conteggio_fonte VALUES (?, 2, 1, 0, NULL)", [vid])
    c.execute("INSERT INTO votazione_mancante_fonte VALUES (?, 'camera', DATE '2024-12-10', 396, 'fiducia', "
              "'descrizione Openpolis', 'manual_19_396_1', 'openpolis', DATE '2026-10-18')", [OP])
    c.execute("INSERT INTO provvedimento_tema (provvedimento_id, tema_id, metodo, stato, nota_override) "
              "VALUES ('999', 'sanita', 'override', 'assegnato', 'nota interna')")
    c.execute("INSERT INTO sync_log (id, passo, fine, esito) VALUES ('s1', 'votazioni', TIMESTAMP '2026-10-22 22:00', 'ok')")
    metrics.esegui(c)
    c.execute("INSERT INTO controllo_qualita VALUES ('20261101T000000', 'prova', NULL, 'warning', 'solo warning')")

    monkeypatch.setattr(config, "SITE_DIR", tmp_path / "site")
    monkeypatch.setattr(config, "OPEN_DIR", tmp_path / "open")
    soglie = tmp_path / "sensibilita_soglie.csv"
    soglie.write_text("variante,ramo,gruppo_id,gruppo,posizioni,cambiate,pct_cambiate,allineamento_base,"
                      "allineamento_variante,allineamento_delta,affinita_coppie,affinita_delta_medio,affinita_delta_max\n"
                      "maggioranza 45%,camera,TOTALE,TOTALE,1,0,0,100,100,0,0,0,0\n")
    monkeypatch.setattr(config, "SENSIBILITA_SOGLIE_CSV", soglie)
    monkeypatch.setattr(mozioni, "_query", lambda ramo, refresh: None)  # fonte non raggiungibile, nessuna rete
    yield c
    c.close()


def _esporta(con):
    sito = export_sito.esporta(con)
    manifest = export_open.esporta(con)
    return sito, manifest


def test_export_fallisce_con_bloccanti_e_non_scrive_nulla(con):
    con.execute("INSERT INTO controllo_qualita VALUES ('20261101T999999', 'voti_senza_partito', 'x', 'bloccante', 'x')")
    with pytest.raises(export_sito.EsportazioneBloccata, match="20261101T999999"):
        export_sito.esporta(con)
    with pytest.raises(export_sito.EsportazioneBloccata):
        export_open.esporta(con)
    assert not config.SITE_DIR.exists() and not config.OPEN_DIR.exists()


def test_export_senza_run_dei_controlli_fallisce(con):
    con.execute("DELETE FROM controllo_qualita")
    with pytest.raises(export_sito.EsportazioneBloccata, match="nessun run"):
        export_sito.esporta(con)


def test_open_data_esclude_le_votazioni_openpolis(con):
    _, manifest = _esporta(con)
    assert manifest["votazioni_openpolis_escluse"] == 1 and manifest["voti_openpolis_esclusi"] == 3
    for path in config.OPEN_DIR.rglob("*.parquet"):
        testo = duckdb.sql(f"SELECT * FROM read_parquet('{path}')").df().to_csv()
        if path.stem in ("votazioni_mancanti_fonte",):  # elenco dichiarato delle assenti (D-28): solo campi ufficiali
            assert "descrizione Openpolis" not in testo and "manual_19_396_1" not in testo
            continue
        if path.stem == "votazioni_atti":  # collegamento all'atto ufficiale registrato dalla redazione (D-69)
            assert duckdb.sql(f"SELECT DISTINCT metodo FROM read_parquet('{path}') WHERE votazione_id = '{OP}'"
                              ).fetchall() == [("decisione_documentata",)]
            continue
        assert OP not in testo, path.name
        assert "openpolis/api" not in testo, path.name
    voti = duckdb.sql(f"SELECT DISTINCT fonte_id, votazione_id FROM read_parquet('{config.OPEN_DIR}/voti/**/*.parquet')").fetchall()
    assert voti == [("camera_sparql", UFF)]
    readme = (config.OPEN_DIR / "README.md").read_text()
    assert "Sono escluse 1 votazioni" in readme and "3 voti individuali" in readme
    assert "documenti.camera.it/leg19/resoconti/assemblea/html/sed0396" in readme  # resoconto, non l'API Openpolis


def test_json_del_sito_votazione_openpolis_con_fonte_e_nota(con):
    _esporta(con)
    v = json.loads((config.SITE_DIR / "votazioni" / f"{OP}.json").read_text())
    assert v["votazione"]["fonte"] == "openpolis"
    assert "non è presente nei dati aperti ufficiali" in v["votazione"]["nota_anomalia"]
    assert "openpolis" in {f["id"] for f in v["fonte"]}
    assert v["collegamenti"][0]["metodo"] == "decisione_documentata"
    assert v["collegamenti"][0]["testo_pubblico"] == config.TESTO_DECISIONE_DOCUMENTATA
    u = json.loads((config.SITE_DIR / "votazioni" / f"{UFF}.json").read_text())
    # stesso provvedimento: il percorso cita la votazione Openpolis con la sua fonte, quindi la busta la elenca
    assert {t["votazione_id"]: t["fonte"] for t in u["provvedimento"]["percorso"]} == {UFF: "camera_sparql", OP: "openpolis"}
    assert "openpolis" in {f["id"] for f in u["fonte"]}
    assert "openpolis" not in {f["id"] for f in json.loads((config.SITE_DIR / "rami" / "senato.json").read_text())["fonte"]}
    assert len(u["voti"]) == 3 and u["provvedimento"]["atti"][0]["fonte_uri"] == "test://atto"


def test_ogni_json_ha_busta_schema_e_limite(con):
    sito, _ = _esporta(con)
    modelli = {"meta.json": S.Meta, "home.json": S.Home, "parlamentari/index.json": S.IndiceParlamentari}
    for rel, n in sito.items():
        assert n <= config.EXPORT_MAX_BYTE
        d = json.loads((config.SITE_DIR / rel).read_text())
        assert {"fonte", "aggiornato_il", "ultimo_dato", "run_controlli"} <= d.keys(), rel
        assert d["run_controlli"] == "20261101T000000" and d["aggiornato_il"] == "2026-10-22"
        if rel in modelli:
            modelli[rel].model_validate(d)


def test_niente_colori_ne_testi_interni(con):
    _esporta(con)
    for path in [*config.SITE_DIR.rglob("*.json"), *config.OPEN_DIR.glob("*.csv"), config.OPEN_DIR / "README.md"]:
        testo = path.read_text()
        assert not re.search(r"#[0-9A-Fa-f]{6}\b", testo), path
        for interno in ("nota interna", "incerto", "titolo Openpolis interno", "op123", NOME_TITOLARE):
            assert interno not in testo, (path, interno)


def test_file_troppo_grande_fa_fallire_lo_step(con, monkeypatch):
    monkeypatch.setattr(config, "EXPORT_MAX_BYTE", 100)
    with pytest.raises(export_sito.FileTroppoGrande):
        export_sito.esporta(con)


def test_dizionario_descrive_ogni_colonna(con):
    _, manifest = _esporta(con)
    for v in manifest["file"]:
        if v["file"].endswith(".parquet"):
            tabella = D._tabella(v["file"])
            assert tabella in D.DIZIONARIO, tabella
            for c in pq.read_schema(config.OPEN_DIR / v["file"]).names:
                assert D.descrizione(tabella, c), (tabella, c)
    assert "| None |" not in (config.OPEN_DIR / "README.md").read_text()
    assert "scelta della redazione" in D.DIZIONARIO["provvedimenti_temi"][1]["metodo"]


def test_manifest_righe_e_sha(con):
    import hashlib
    _, manifest = _esporta(con)
    for v in manifest["file"]:
        path = config.OPEN_DIR / v["file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == v["sha256"] and path.stat().st_size == v["byte"]
    assert manifest["run_controlli"] == "20261101T000000"


def test_mozioni_senza_fonte_hanno_motivo(con):
    con.execute("UPDATE votazione SET sezione = 'mozione', is_principale = FALSE WHERE id = ?", [UFF])
    con.execute("UPDATE votazione SET oggetto = 'Votazione Mozione 1_00004 – Mozione n. 1-00004' WHERE id = ?", [UFF])
    _esporta(con)
    blocco = json.loads((config.SITE_DIR / "sezioni" / "mozioni" / "camera_01.json").read_text())
    m = blocco["mozioni"][0]
    assert m["numero"] == "1-00004" and m["primo_firmatario"] is None and m["motivo"] == "fonte_non_raggiungibile"
    assert m["etichetta"] == "Atto di indirizzo al Governo, non è una legge"


def test_valore_null_senza_motivo_non_valida():
    riga = dict(soggetto_id="g1", n_membri=2, favorevoli=0, contrari=0, astenuti=0, non_votanti=0, assenti=0,
                missione=2, posizione=None, agreement_index=None)
    with pytest.raises(ValidationError, match="senza motivo"):
        S.PosizioneSoggetto.model_validate(riga)
    S.PosizioneSoggetto.model_validate({**riga, "motivo": "tutti_in_missione"})
    with pytest.raises(ValidationError):  # campi in più: errore (contratto chiuso)
        S.PosizioneSoggetto.model_validate({**riga, "motivo": "tutti_in_missione", "colore_hex": "#000000"})


def test_tipi_typescript_allineati_allo_schema():
    path = Path(config.ROOT) / S.PERCORSO_TS
    assert path.read_text(encoding="utf-8") == S.typescript(), "rigenerare con: uv run python etl/export_schema.py"


def test_numero_della_mozione():
    assert mozioni.numero_votazione("camera", ["http://dati.camera.it/ocd/aic.rdf/aic1_00249_19"], "x") == "1-00249"
    assert mozioni.numero_votazione("camera", [], "Votazione finale Mozione n. 1-00089") == "1-00089"
    assert mozioni.numero_votazione("senato", [], "Mozione n. 62, sul tema") == "1-00062"
    assert mozioni.numero_votazione("senato", [], "Mozione sulla sicurezza nei luoghi di lavoro (1-00071), Magni") == "1-00071"
    assert mozioni.numero_votazione("senato", [], "Mozioni n. 3 e n. 4") is None


def test_schede_mozioni_camera_e_senato():
    righe = [{"aic": "http://dati.camera.it/ocd/aic.rdf/aic1_00001_19", "identificativo": "1/00001", "titolo": "T",
              "primo_firmatario": "d1", "creatore": "ROSSI MARIO (G)", "testo": "t1"},
             {"aic": "http://dati.camera.it/ocd/aic.rdf/aic1_00001_19_S", "identificativo": "1/00001", "titolo": "T S",
              "primo_firmatario": "s1", "creatore": "BIANCHI ANNA (G)", "testo": "t2"}]
    sc = mozioni.schede_camera(righe)
    assert sc[("camera", "1-00001")]["primo_firmatario_testo"] == "ROSSI MARIO (G)"
    assert sc[("senato", "1-00001")]["primo_firmatario_testo"] == "BIANCHI ANNA (G)"
    sen = mozioni.schede_senato([
        {"s": "u1", "numero": "1-00062", "data": "2023-07-05", "testo": "x", "iniziativa": "i1", "presentatore": "Sen. B"},
        {"s": "u1", "numero": "1-00062", "data": "2023-07-05", "testo": "x", "iniziativa": "i2", "presentatore": "Sen. A"},
        {"s": "u2", "numero": "1-00062", "data": "2023-07-25", "testo": "y"}])
    assert [a["atto_uri"] for a in sen["1-00062"]] == ["u1", "u2"]
    assert [f["testo"] for f in sen["1-00062"][0]["firmatari"]] == ["Sen. A", "Sen. B"]
