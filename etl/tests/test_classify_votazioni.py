"""Tipi di votazione (T2.2): regole dichiarative su casi costruiti a mano e invarianti sul DB caricato."""

import pytest

import checks
import classify_votazioni as cv
import config


def _s(oggetto, tipo_fonte="elettronica"):
    return {"ramo": "senato", "oggetto": oggetto, "tipo_fonte": tipo_fonte, "finale_fonte": None,
            "fiducia_fonte": None, "modalita": "nominale", "fonte_id": "senato_sparql", "tipo_attuale": "altro"}


def _c(oggetto, tipo_fonte, fiducia=False, fonte_id="camera_sparql", tipo_attuale="altro", finale=None):
    return {"ramo": "camera", "oggetto": oggetto, "tipo_fonte": tipo_fonte, "finale_fonte": finale,
            "fiducia_fonte": fiducia, "modalita": "nominale", "fonte_id": fonte_id, "tipo_attuale": tipo_attuale}


@pytest.mark.parametrize("oggetto, tipo_fonte, atteso", [
    ("Votazione Questione di fiducia Governo Meloni", "nominale con appello", "fiducia"),  # 19-4-1
    ("Disegno di legge n. 926. Votazione questione fiducia - Em.1.9000", "nominale con appello", "fiducia"),
    ("Questione di fiducia art. 1 A.S 442", "nominale con appello", "fiducia"),
    ("Mozione n.62, Patuanelli e altri, di sfiducia individuale nei confronti del Ministro del turismo",
     "nominale con appello", "sfiducia"),
    ("Votazione finale", "elettronica", "finale"),
    ("Mozione 1-00039, Boccia e altri. Votazione finale", "elettronica", "finale"),
    ("DDL n. 924-bis. Votazione finale", "elettronica", "finale"),
    ("Mozione n. 66, sui profili critici. ODG G1 (t2), Malan e altri", "elettronica", "odg"),
    ("Mozione n. 8, sulla introduzione di un salario minimo", "elettronica", "mozione"),
    ("Em. 1.1, Magni e altri", "elettronica", "emendamento"),
    ("Emm. 1.1 e 1.2", "elettronica", "emendamento"),
    ("Emm 15.3 e 15.4", "elettronica", "emendamento"),
    ("DDL n. 1234-bis. Em. 2.3, Rando e altri", "elettronica", "emendamento"),
    ("Articolo 1", "elettronica", "articolo"),
    ("Mantenimento articolo 3", "elettronica", "articolo"),
    ("DDL 562-B. Articolo 7", "elettronica", "articolo"),
    ("Disegni di legge n. 860. Articolo 1", "elettronica", "articolo"),
    ("ODG G1.100, Sironi e altri", "elettronica", "odg"),
    ("Votazione questione pregiudiziale", "elettronica", "pregiudiziale"),
    ("Votazione questione pegiudiziale", "elettronica", "pregiudiziale"),  # refuso nella fonte
    ("Proposta di non passare all'esame degli articoli", "elettronica", "procedurale"),
    ("Comunic. su Cons.europeo 14-15/12/23. Prop ris n.2 (testo 2), Boccia e altri", "elettronica", "risoluzione"),
    ("Relazione Giunta elezioni e immunità su applicabilità articolo 68, primo comma, Costituzione", "elettronica", "altro"),
    ("Coord. 1, la Relatrice", "elettronica", "altro"),
    ("Votazione annullata", "elettronica", "altro"),
    ("qualunque", "verifica numero legale", "verifica_numero_legale"),
    ("Articolo 1", "controprova", "controprova"),
])
def test_regole_senato(oggetto, tipo_fonte, atteso):
    assert cv.classifica(_s(oggetto, tipo_fonte))[0] == atteso


def test_regole_camera_strutturate():
    sf = "Mozione n. 1-00392, presentata a norma dell&amp;#39;articolo 115, comma 3, del Regolamento, nei confronti del Ministro"
    assert cv.classifica(_c(sf, "Mozione", fiducia=True)) == ("sfiducia", "camera_sfiducia_art115")
    assert cv.classifica(_c("mozione di fiducia n. 1-00002", "Mozione", fiducia=True)) == ("fiducia", "camera_fiducia_flag")
    assert cv.classifica(_c("Articolo unico", "Articolo", fiducia=True))[0] == "fiducia"
    assert cv.classifica(_c("x", "Finale atto Camera", finale=True)) == ("finale", "camera_dc_type")
    assert cv.classifica(_c("x", "Altre | Emendamento")) == ("altro", "camera_tipi_multipli")
    assert cv.classifica(_c("x", None, fonte_id="openpolis", tipo_attuale="fiducia")) == ("fiducia", "camera_openpolis_d27")
    # la formula dell'art. 115 senza la richiesta di fiducia della fonte non basta
    assert cv.classifica(_c(sf, "Mozione", fiducia=False))[0] == "mozione"


@pytest.mark.parametrize("oggetto, atteso", [
    ("Votazione Doc. XXI – Emendamento 3.4 SANTILLO AGOSTINO (M5S) (Doc. XXII, n. 31-A)", "emendamento"),
    ("Votazione Doc. XXI – Articolo 5\n(Doc. XXII, n. 6)", "articolo"),
    ("Votazione Doc. VIII – Ordine del giono n. 9/Doc. VIII, n. 2/18", "odg"),
    ("Votazione Doc. IV – Proposta della Giunta di dichiarare che i fatti … articolo 68", "altro"),
    ("Votazione – DOC IV-TER, N 19-A", "altro"),
])
def test_d59_finale_camera_senza_flag_dal_oggetto(oggetto, atteso):
    assert cv.classifica(_c(oggetto, "Finale atto Camera", finale=False)) == (atteso, "camera_finale_senza_flag")


def test_d59_finale_camera_con_flag():
    assert cv.classifica(_c("Votazione finale DDL n. 1538", "Finale atto Camera", finale=True))[0] == "finale"


def test_d60_sfiducia_camera_comma_1_e_comma_3_con_sottotipo():
    c3 = _c("Mozione n. 1-00392, presentata a norma dell&amp;#39;articolo 115, comma 3, del Regolamento, nei confronti "
            "del Ministro del Turismo", "Mozione", fiducia=True)
    c1 = _c("Mozione n. 1-00500 di sfiducia al Governo, presentata a norma dell'articolo 115, comma 1, del Regolamento",
            "Mozione", fiducia=True)
    assert cv.classifica(c3) == ("sfiducia", "camera_sfiducia_art115")
    assert cv.classifica(c1) == ("sfiducia", "camera_sfiducia_art115")
    assert cv.sottotipo_sfiducia(c3, "sfiducia") == "dimissioni_ministro"
    assert cv.sottotipo_sfiducia(c1, "sfiducia") == "sfiducia_governo"
    fiducia = _c("mozione di fiducia Foti, Molinari, Cattaneo e Lupi n. 1-00002", "Mozione", fiducia=True)
    assert cv.classifica(fiducia)[0] == "fiducia" and cv.sottotipo_sfiducia(fiducia, "fiducia") is None


def test_d60_sottotipo_senato_dal_testo_o_null():
    sen = _s("Mozione n.62, Patuanelli e altri, di sfiducia individuale nei confronti del Ministro del turismo")
    assert cv.sottotipo_sfiducia(sen, "sfiducia") == "dimissioni_ministro"
    assert cv.sottotipo_sfiducia(_s("Mozione n. 9 di sfiducia al Governo"), "sfiducia") == "sfiducia_governo"
    assert cv.sottotipo_sfiducia(_s("Mozione n. 9 di sfiducia"), "sfiducia") is None


def test_ogni_regola_ha_nome_unico_e_tipo_ammesso():
    nomi = [r.nome for r in cv.REGOLE]
    assert len(nomi) == len(set(nomi))
    ammessi = {"finale", "fiducia", "sfiducia", "articolo", "emendamento", "odg", "mozione", "risoluzione",
               "pregiudiziale", "procedurale", "verifica_numero_legale", "controprova", "altro"}
    assert {r.tipo for r in cv.REGOLE if isinstance(r.tipo, str)} <= ammessi
    assert set(config.TIPI_CAMERA.values()) <= ammessi


def test_oggetto_fiducia():
    assert cv.oggetto_fiducia(_c("Articolo unico del ddl di conversione", "Articolo"), "fiducia") == "articolo_unico"
    assert cv.oggetto_fiducia(_c("Emendamento 1.1", "Emendamento"), "fiducia") == "emendamento"
    assert cv.oggetto_fiducia(_c("Articolo 1", "Articolo"), "fiducia") == "articolo"
    assert cv.oggetto_fiducia(_s("Disegno di legge n. 926. Votazione questione fiducia - Em.1.9000"), "fiducia") == "emendamento"
    assert cv.oggetto_fiducia(_s("Questione di fiducia art. 1 A.S 442"), "fiducia") == "articolo"
    assert cv.oggetto_fiducia(_s("Votazione Questione di fiducia Governo Meloni"), "fiducia") == "governo"
    assert cv.oggetto_fiducia(_s("Disegno di legge n. 878 Votazione questione di fiducia"), "fiducia") is None
    assert cv.oggetto_fiducia(_s("Articolo 1"), "articolo") is None


def test_categoria_d39_dal_tipo_di_atto():
    assert cv.categoria_d39("finale", {"tipo": "dl_conversione", "titolo": "Conversione in legge"}) == "finale_conversione"
    assert cv.categoria_d39("finale", {"tipo": "ddl_costituzionale", "titolo": "x"}) == "finale_costituzionale"
    assert cv.categoria_d39("finale", {"tipo": "ddl", "titolo": "Ratifica ed esecuzione dell'Accordo"}) == "finale_ratifica"
    assert cv.categoria_d39("finale", {"tipo": "ddl", "titolo": "Disposizioni"}) == "finale_legge"
    assert cv.categoria_d39("finale", {"tipo": "ddl", "titolo": 'S. 453. - "Ratifica ed esecuzione dell’Accordo"'}) == "finale_ratifica"
    assert cv.categoria_d39("finale", {"tipo": "ddl", "titolo": 'Disposizioni per la ratifica ed esecuzione'}) == "finale_legge"
    assert cv.categoria_d39("finale", None) == "finale_senza_atto"
    assert cv.categoria_d39("sfiducia", None) == "sfiducia"
    assert cv.categoria_d39("emendamento", None) is None


def test_registra_mancanti_senato_idempotente(tmp_path):
    import completezza
    import db
    c = db.connect(tmp_path / "t.duckdb")
    db.init_db(c)
    for _ in range(2):
        completezza.registra_mancanti_senato(c)
    righe = c.execute("SELECT votazione_id, tipo, rilevata_da FROM votazione_mancante_fonte WHERE ramo = 'senato'").fetchall()
    assert righe == [("senato_2023_0090_fiducia_s803", None, "openpolis")]  # nessun tipo preso da Openpolis
    c.close()


def test_fiducia_da_verificare_conserva_le_colonne_compilate(tmp_path, monkeypatch):
    import verifica_tipi as vt
    monkeypatch.setattr(vt, "FIDUCIA_DA_VERIFICARE", tmp_path / "f.csv")
    monkeypatch.setattr(vt, "QA_DIR", tmp_path)
    monkeypatch.setattr(vt, "righe_fiducia_da_verificare", lambda con: [
        {"id": "19-360-1", "data": "2025-10-29", "seduta": 360, "oggetto": "x", "tipo_attuale": "emendamento",
         "link_seduta": "u"}])
    vt.scrivi_fiducia_da_verificare(None)
    testo = (tmp_path / "f.csv").read_text().replace("u,,,", "u,sì,1/2/3/4/5,https://r")
    (tmp_path / "f.csv").write_text(testo)
    vt.scrivi_fiducia_da_verificare(None)
    assert "u,sì,1/2/3/4/5,https://r" in (tmp_path / "f.csv").read_text()


# ---------- invarianti su tutto l'universo caricato (DB reale, sola lettura) ----------

@pytest.fixture(scope="module")
def dbreale():
    if not config.DB_PATH.exists():
        pytest.skip("DB non presente")
    import db
    c = db.connect(read_only=True)
    if not c.execute("SELECT count(*) FROM classificazione_votazione").fetchone()[0]:
        c.close()
        pytest.skip("step tipi non eseguito")
    yield c
    c.close()


def test_fiducie_senato_tutte_fiducia_compresa_19_4_1(dbreale):
    sbagliate = dbreale.execute(
        """SELECT id, tipo, oggetto FROM votazione WHERE ramo = 'senato'
           AND regexp_matches(lower(oggetto), '\\bfiducia\\b') AND NOT regexp_matches(lower(oggetto), '\\bsfiducia\\b')
           AND tipo <> 'fiducia'""").fetchall()
    assert sbagliate == []
    assert dbreale.execute("SELECT tipo FROM votazione WHERE fonte_uri = 'http://dati.senato.it/votazione/19-4-1'").fetchone()[0] == "fiducia"
    # le 18 votazioni del 2022-2023 con "fiducia" nell'oggetto che in T1.10 erano 'altro' (17 fiducie e la
    # mozione di sfiducia del 26/07/2023)
    assert dbreale.execute("""SELECT count(*) FROM votazione WHERE ramo = 'senato' AND tipo IN ('fiducia', 'sfiducia')
                              AND year(data) IN (2022, 2023)""").fetchone()[0] >= 18


def test_sfiducie_in_entrambi_i_rami(dbreale):
    sbagliate = dbreale.execute(
        """SELECT id, tipo FROM votazione WHERE (regexp_matches(lower(oggetto), '\\bsfiducia\\b')
           OR (ramo = 'camera' AND tipo_fonte = 'Mozione' AND lower(oggetto) LIKE '%articolo 115, comma 3, del regolamento%'))
           AND tipo <> 'sfiducia'""").fetchall()
    assert sbagliate == []
    per_ramo = dict(dbreale.execute("SELECT ramo, count(*) FROM votazione WHERE tipo = 'sfiducia' GROUP BY 1").fetchall())
    assert per_ramo.get("camera", 0) >= 1 and per_ramo.get("senato", 0) >= 1


def test_sfiducie_hanno_sottotipo_dove_l_oggetto_lo_dice(dbreale):
    assert dbreale.execute("""SELECT count(*) FROM classificazione_votazione WHERE tipo = 'sfiducia'
                              AND sottotipo IS NULL""").fetchone()[0] == 0


def test_d59_nessuna_finale_camera_senza_flag(dbreale):
    assert dbreale.execute("""SELECT count(*) FROM votazione WHERE ramo = 'camera' AND tipo = 'finale'
                              AND finale_fonte IS NOT TRUE AND fonte_id <> 'openpolis'""").fetchone()[0] == 0


def test_richiesta_fiducia_camera_sempre_fiducia_o_sfiducia(dbreale):
    assert dbreale.execute("""SELECT count(*) FROM votazione WHERE ramo = 'camera' AND fiducia_fonte
                              AND tipo NOT IN ('fiducia', 'sfiducia')""").fetchone()[0] == 0


def test_controllo_fiducie_sfiducie_senza_anomalie(dbreale):
    dbreale.execute("CREATE TEMP TABLE controllo_qualita AS SELECT * FROM main.controllo_qualita LIMIT 0")
    checks.controllo_fiducie_sfiducie(dbreale, "test")
    assert dbreale.execute("SELECT count(*) FROM temp.controllo_qualita").fetchone()[0] == 0


def test_fiducia_da_resoconto_prima_delle_altre_e_oggetto_emendamento(monkeypatch):
    monkeypatch.setattr(cv, "fiducie_da_resoconto", lambda: {"senato_2025_0360_001"})
    v = {"id": "senato_2025_0360_001", "ramo": "senato", "oggetto": "Disegno di legge n. 1578. Em. 1.9000, il Governo",
         "tipo_fonte": "nominale con appello", "fonte_id": "senato_sparql"}
    assert cv.classifica(v) == ("fiducia", "fiducia_da_resoconto")
    assert cv.oggetto_fiducia(v, "fiducia") == "emendamento"
    altra = {**v, "id": "senato_2025_0360_002"}  # stessa forma dell'oggetto, non nel file: nessuna inferenza
    assert cv.classifica(altra) == ("emendamento", "senato_emendamento")


def test_fiducie_da_resoconto_legge_il_csv_versionato():
    assert "senato_2025_0360_001" in cv.fiducie_da_resoconto()
