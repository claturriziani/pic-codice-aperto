import pytest

import db


@pytest.fixture
def con(tmp_path):
    c = db.connect(tmp_path / "test.duckdb")
    yield c
    c.close()


def test_init_db_crea_tutte_le_tabelle(con):
    db.init_db(con)
    tabelle = {r[0] for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
    for attesa in ["fonte", "persona", "votazione", "voto", "tema", "partito", "controllo_qualita"]:
        assert attesa in tabelle


def test_init_db_carica_i_csv(con):
    conteggi = db.init_db(con)
    assert conteggi["tema"] == 10  # D-76: fusione dei temi, da 12 a 10
    assert conteggi["fonte"] >= 4
    assert conteggi["partito"] > 0 and conteggi["coalizione"] > 0 and conteggi["partito_governo"] > 0


def test_init_db_idempotente(con):
    primo = db.init_db(con)
    assert db.init_db(con) == primo


def test_celle_vuote_diventano_null(con):
    db.init_db(con)
    # colore_hex è vuoto in partiti.csv: deve essere NULL, non ''
    assert con.execute("SELECT count(*) FROM partito WHERE colore_hex = ''").fetchone()[0] == 0
    # data_fine vuota in partiti_governo.csv = NULL ("in corso"); compilata solo per azione-iv (D-49)
    assert con.execute("SELECT list(partito_id) FROM partito_governo WHERE data_fine IS NOT NULL").fetchone()[0] == ["azione-iv"]


def test_partito_governo_ha_fonte_uri(con):
    # D-40 (c), D-49: ogni posizione di maggioranza/opposizione ha una fonte ufficiale
    db.init_db(con)
    colonne = {r[0] for r in con.execute("DESCRIBE partito_governo").fetchall()}
    assert "fonte_uri" in colonne
    assert con.execute("SELECT count(*) FROM partito_governo WHERE fonte_uri IS NULL OR fonte_uri = ''").fetchone()[0] == 0


def test_init_db_con_partiti_referenziati_da_tabelle_derivate(con):
    # T2.6: dopo le metriche posizione_partito referenzia partito; l'upsert di DuckDB su una riga referenziata che
    # riscrive una colonna con FK (coalizione_2022_id) fallisce: init_db non riscrive le righe invariate
    db.init_db(con)
    con.execute("INSERT INTO votazione (id, ramo, data, oggetto, tipo, modalita, fonte_uri) "
                "VALUES ('v1', 'camera', DATE '2023-01-01', 'x', 'finale', 'nominale', 'u')")
    pid = con.execute("SELECT id FROM partito WHERE coalizione_2022_id IS NOT NULL LIMIT 1").fetchone()[0]
    con.execute("INSERT INTO posizione_partito (votazione_id, partito_id, posizione) VALUES ('v1', ?, 'favorevole')", [pid])
    db.init_db(con)
    assert con.execute("SELECT count(*) FROM posizione_partito").fetchone()[0] == 1


def test_init_db_nota_cambiata_su_partito_referenziato(con):
    # la nota di partiti.csv è interna: un cambio del solo testo della nota su un partito già referenziato da
    # posizione_partito non deve far fallire init_db (DuckDB non aggiorna righe referenziate)
    db.init_db(con)
    con.execute("INSERT INTO votazione (id, ramo, data, oggetto, tipo, modalita, fonte_uri) "
                "VALUES ('v1', 'camera', DATE '2023-01-01', 'x', 'finale', 'nominale', 'u')")
    pid = con.execute("SELECT id FROM partito WHERE coalizione_2022_id IS NOT NULL LIMIT 1").fetchone()[0]
    con.execute("UPDATE partito SET note = 'testo precedente della nota' WHERE id = ?", [pid])
    con.execute("INSERT INTO posizione_partito (votazione_id, partito_id, posizione) VALUES ('v1', ?, 'favorevole')", [pid])
    db.init_db(con)
    assert con.execute("SELECT count(*) FROM posizione_partito").fetchone()[0] == 1


def test_scheda_editoriale_per_provvedimento(con):
    # D-39, D-40 (aggiornamento del 20/10/2026): una scheda per provvedimento
    db.init_db(con)
    colonne = [r[0] for r in con.execute("DESCRIBE scheda_editoriale").fetchall()]
    assert colonne[0] == "provvedimento_id" and "votazione_id" not in colonne
    import config
    intestazione = (config.MAPPATURE_DIR / "schede_editoriali.csv").read_text(encoding="utf-8").splitlines()[0]
    assert intestazione.split(",")[0] == "provvedimento_id"
