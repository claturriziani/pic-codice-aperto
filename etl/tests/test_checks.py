"""Controlli di qualità su un DB temporaneo con righe di prova (mai nel DB reale). Regole: D-23."""

import pytest

import checks
import db

UFFICIALI = (2, 1, 0)
NOSTRI = ["favorevole", "favorevole", "contrario", "assente"]  # = 2/1/0
DIVERSI = (3, 1, 0)  # totali ufficiali che non tornano con NOSTRI


@pytest.fixture
def con(tmp_path):
    c = db.connect(tmp_path / "test.duckdb")
    db.init_db(c)
    c.executemany(
        "INSERT INTO persona (id, nome, cognome) VALUES (?, ?, ?)",
        [(f"p{i}", "Test", f"Persona{i}") for i in range(4)],
    )
    c.execute("INSERT INTO gruppo (id, ramo, nome_ufficiale) VALUES ('g1', 'camera', 'Gruppo di prova')")
    # le 4 persone sono in carica in entrambi i rami e aderiscono a g1: i controlli su membri e
    # gruppi non segnalano nulla, così ogni test vede solo il controllo che gli interessa
    for i in range(4):
        for ramo in ("camera", "senato"):
            c.execute("INSERT INTO mandato (id, persona_id, ramo, data_inizio) VALUES (?, ?, ?, DATE '2022-10-13')",
                      [f"m{i}{ramo}", f"p{i}", ramo])
        c.execute("INSERT INTO adesione_gruppo (persona_id, gruppo_id, data_inizio) VALUES (?, 'g1', DATE '2022-10-13')", [f"p{i}"])
    # g1 ha un partito (D-49), così il controllo voti_senza_partito non segnala nulla
    c.execute("INSERT INTO mappa_gruppo_partito (gruppo_id, partito_id, stato_partito, data_inizio, fonte_uri) "
              "VALUES ('g1', 'fdi', 'partito', DATE '2022-10-13', 'test://')")
    # il periodo di De Rosa caricato da periodi_senza_gruppo.csv non riguarda queste persone
    c.execute("DELETE FROM periodo_senza_gruppo")
    yield c
    c.close()


def _votazione(con, vid, totali, modalita="nominale", ramo="camera", principale=False):
    con.execute(
        """INSERT INTO votazione (id, ramo, data, oggetto, tipo, modalita, favorevoli, contrari, astenuti,
                                  is_principale, fonte_uri)
           VALUES (?, ?, DATE '2023-01-10', 'prova', 'altro', ?, ?, ?, ?, ?, 'test://')""",
        [vid, ramo, modalita, *totali, principale],
    )


def _voti(con, vid, espressioni=NOSTRI):
    con.executemany(
        "INSERT INTO voto (votazione_id, persona_id, espressione, gruppo_id, stato_gruppo) VALUES (?, ?, ?, 'g1', 'registrato')",
        [(vid, f"p{i}", e) for i, e in enumerate(espressioni)],
    )


def _conteggio_fonte(con, vid, totali):
    con.execute("INSERT INTO conteggio_fonte (votazione_id, favorevoli, contrari, astenuti) VALUES (?, ?, ?, ?)", [vid, *totali])


def _anomalia_fonte(con, vid, **kw):
    """Votazione in cui la fonte pubblica voti individuali (2/1/0) incoerenti con i propri totali (3/1/0)."""
    _votazione(con, vid, DIVERSI, **kw)
    _voti(con, vid)
    _conteggio_fonte(con, vid, UFFICIALI)


def _riempi(con, n, ramo="camera"):
    """n votazioni nominali coerenti (0/0/0 senza voti), per fissare il denominatore della soglia."""
    for i in range(n):
        _votazione(con, f"ok_{ramo}_{i}", (0, 0, 0), ramo=ramo)


def _righe(con, run="r1"):
    return con.execute(
        "SELECT controllo, oggetto_id, gravita FROM controllo_qualita WHERE run_id = ? ORDER BY controllo, oggetto_id", [run]
    ).fetchall()


def _dettaglio(con, vid, run="r1"):
    return con.execute("SELECT dettaglio FROM controllo_qualita WHERE run_id = ? AND oggetto_id = ?", [run, vid]).fetchone()[0]


# ---------- confronto esatto -------------------------------------------------

def test_totali_coerenti_passano(con):
    _votazione(con, "v1", UFFICIALI)
    _voti(con, "v1")
    assert checks.esegui_controlli(con, "r1") == {}


def test_voto_segreto_non_si_controlla(con):
    _votazione(con, "v1", (200, 100, 3), modalita="segreta")
    assert checks.esegui_controlli(con, "r1") == {}


def test_totali_ufficiali_mancanti_sono_warning(con):
    _votazione(con, "v1", (None, 1, 0))
    _voti(con, "v1", ["contrario", "assente", "assente", "assente"])
    assert checks.esegui_controlli(con, "r1") == {"warning": 1}
    assert _righe(con) == [("totali_non_disponibili", "v1", "warning")]


# ---------- errore ETL: sempre bloccante --------------------------------------

def test_discrepanza_senza_conteggio_di_fonte_e_errore_etl(con):
    _votazione(con, "v1", DIVERSI)
    _voti(con, "v1")
    with pytest.raises(checks.ControlloBloccanteError):
        checks.esegui_controlli(con, "r1")
    assert _righe(con) == [("totali_errore_etl", "v1", "bloccante")]
    assert "conteggio di fonte non disponibile" in _dettaglio(con, "v1")


def test_normalizzazione_che_cambia_i_conteggi_e_errore_etl(con):
    # la fonte pubblica voti individuali coerenti con i totali, ma dopo l'ETL non tornano
    _votazione(con, "v1", DIVERSI)
    _voti(con, "v1")
    _conteggio_fonte(con, "v1", DIVERSI)
    with pytest.raises(checks.ControlloBloccanteError):
        checks.esegui_controlli(con, "r1")
    assert _righe(con) == [("totali_errore_etl", "v1", "bloccante")]


def test_nominale_senza_voti_individuali_e_errore_etl(con):
    _votazione(con, "v1", UFFICIALI)
    with pytest.raises(checks.ControlloBloccanteError):
        checks.esegui_controlli(con, "r1")
    assert _righe(con) == [("totali_errore_etl", "v1", "bloccante")]


# ---------- anomalia di fonte e soglia dello 0,5% per ramo ---------------------

def test_anomalia_di_fonte_sotto_soglia_non_blocca(con):
    _riempi(con, 199)
    _anomalia_fonte(con, "v1")  # 1 su 200 = 0,5%: non supera la soglia
    assert checks.esegui_controlli(con, "r1") == {"warning": 1}
    assert _righe(con) == [("totali_anomalia_fonte", "v1", "warning")]
    assert _dettaglio(con, "v1").startswith("anomalia di fonte")


def test_anomalie_di_fonte_oltre_soglia_bloccano(con):
    _riempi(con, 198)
    _anomalia_fonte(con, "v1")
    _anomalia_fonte(con, "v2")  # 2 su 200 = 1%
    with pytest.raises(checks.ControlloBloccanteError):
        checks.esegui_controlli(con, "r1")
    assert ("soglia_anomalie_fonte", "camera", "bloccante") in _righe(con)


def test_soglia_calcolata_per_ramo(con):
    _riempi(con, 199, ramo="camera")
    _anomalia_fonte(con, "v1", ramo="camera")  # camera: 1/200
    _riempi(con, 399, ramo="senato")
    _anomalia_fonte(con, "v2", ramo="senato")  # senato: 1/400
    assert checks.esegui_controlli(con, "r1") == {"warning": 2}


# ---------- votazioni principali: nessuna anomalia senza nota approvata (D-39) --

def test_votazione_principale_con_anomalia_senza_nota_blocca(con):
    _riempi(con, 999)
    _anomalia_fonte(con, "v1", principale=True)
    with pytest.raises(checks.ControlloBloccanteError):
        checks.esegui_controlli(con, "r1")
    assert _righe(con) == [("totali_anomalia_fonte", "v1", "bloccante")]
    assert "Votazione principale senza nota editoriale approvata" in _dettaglio(con, "v1")


def test_votazione_principale_con_nota_in_bozza_blocca(con):
    _riempi(con, 999)
    _anomalia_fonte(con, "v1", principale=True)
    con.execute("INSERT INTO nota_anomalia (tipo_oggetto, oggetto_id, nota, stato) VALUES ('votazione', 'v1', 'testo', 'bozza')")
    with pytest.raises(checks.ControlloBloccanteError):
        checks.esegui_controlli(con, "r1")


def test_votazione_principale_con_nota_approvata_non_blocca(con):
    _riempi(con, 999)
    _anomalia_fonte(con, "v1", principale=True)
    con.execute(
        "INSERT INTO nota_anomalia VALUES ('votazione', 'v1', 'testo', 'approvata', 'la redazione', DATE '2026-10-18')"
    )
    assert checks.esegui_controlli(con, "r1") == {"warning": 1}


# ---------- votazioni assenti dalla fonte ------------------------------------

def _mancante(con, vid, ramo="camera"):
    con.execute(
        """INSERT INTO votazione_mancante_fonte (votazione_id, ramo, data, seduta, tipo, descrizione,
                                                 id_riscontro, rilevata_da, rilevata_il)
           VALUES (?, ?, DATE '2024-11-05', 376, 'emendamento', 'prova', 'vs19_376_001', 'openpolis', DATE '2026-10-18')""",
        [vid, ramo],
    )


def test_votazione_mancante_e_warning(con):
    _mancante(con, "m1")
    assert checks.esegui_controlli(con, "r1") == {"warning": 1}
    assert _righe(con) == [("votazioni_mancanti_fonte", "m1", "warning")]


def test_votazione_ripubblicata_dalla_fonte_non_e_segnalata(con):
    _mancante(con, "m1")
    _votazione(con, "m1", (0, 0, 0))  # ora c'è, da fonte ufficiale
    assert checks.esegui_controlli(con, "r1") == {}


def test_votazione_presa_da_openpolis_resta_mancante(con):
    """D-27: una votazione mostrata con i dati di Openpolis resta assente dalla fonte ufficiale."""
    con.execute("INSERT INTO fonte (id, nome) SELECT 'openpolis', 'Openpolis' WHERE NOT EXISTS (SELECT 1 FROM fonte WHERE id = 'openpolis')")
    _mancante(con, "m1")
    _votazione(con, "m1", (0, 0, 0))
    con.execute("UPDATE votazione SET fonte_id = 'openpolis' WHERE id = 'm1'")
    assert checks.esegui_controlli(con, "r1") == {"warning": 1}
    assert _righe(con) == [("votazioni_mancanti_fonte", "m1", "warning")]


def test_votazioni_mancanti_fuori_dalla_soglia(con):
    """Molte votazioni mancanti (oltre lo 0,5% delle nominali) non fanno scattare la soglia di D-23."""
    _riempi(con, 10)
    for i in range(5):
        _mancante(con, f"m{i}")
    esito = checks.esegui_controlli(con, "r1")
    assert esito == {"warning": 5}
    assert not [r for r in _righe(con) if r[0] == "soglia_anomalie_fonte"]


def test_votazione_per_appello_nominale_si_controlla(con):
    _votazione(con, "v1", DIVERSI, modalita="appello", ramo="senato")
    _voti(con, "v1")  # 2/1/0 contro 3/1/0 ufficiali, nessun conteggio di fonte: errore ETL
    with pytest.raises(checks.ControlloBloccanteError):
        checks.esegui_controlli(con, "r1")
    assert ("totali_errore_etl", "v1", "bloccante") in _righe(con)


def test_presidente_di_assemblea_non_e_fuori_mandato_d50(con):
    # D-50: il Presidente del Senato, nel periodo della presidenza, non è atteso tra i votanti; se la fonte
    # lo indica come presidente della seduta, quella riga non è "fuori dal mandato"
    con.execute("DELETE FROM presidenza_assemblea_manuale")
    con.execute("INSERT INTO presidenza_assemblea_manuale VALUES ('p0', 'senato', DATE '2022-10-13', NULL, 'test://', NULL)")
    _votazione(con, "vs1", (2, 1, 0), ramo="senato")
    con.executemany(
        "INSERT INTO voto (votazione_id, persona_id, espressione, gruppo_id, stato_gruppo, presidente_turno) "
        "VALUES ('vs1', ?, ?, 'g1', 'registrato', ?)",
        [("p0", "presidente", True), ("p1", "favorevole", False), ("p2", "favorevole", False), ("p3", "contrario", False)])
    checks.controllo_membri_votazione(con, "r1")
    assert _righe(con) == []


# ---------- T2.5: metriche ---------------------------------------------------

def test_partito_governo_senza_fonte_uri_blocca(con):
    con.execute("UPDATE partito_governo SET fonte_uri = NULL WHERE partito_id = 'fdi'")
    checks.controllo_partito_governo_fonte_uri(con, "r1")
    assert [r[2] for r in _righe(con)] == ["bloccante"]


def test_partito_governo_con_fonte_uri_passa(con):
    checks.controllo_partito_governo_fonte_uri(con, "r1")
    assert _righe(con) == []


def test_metriche_invarianti_su_metriche_corrette_passano(con):
    import metrics
    _votazione(con, "v1", (2, 1, 0))
    _voti(con, "v1")
    con.execute("INSERT INTO votazione_tema (votazione_id, tema_id) VALUES ('v1', 'sanita')")
    metrics.esegui(con)
    assert con.execute("SELECT count(*) FROM profilo_tema").fetchone()[0] > 0
    checks.controllo_metriche_invarianti(con, "r1")
    assert _righe(con) == []


def test_metriche_invarianti_violate_bloccano(con):
    con.executemany(
        """INSERT INTO profilo_tema (soggetto_tipo, soggetto_id, ramo, tema_id, solo_principali, n_votazioni,
                                     pct_favorevole, pct_contrario, pct_astenuto, pct_assente, pct_non_votante,
                                     pct_diviso, n_votazioni_maggioranza, pct_con_maggioranza_governo)
           VALUES (?, ?, 'camera', 'sanita', FALSE, ?, ?, 0, 0, 0, 0, NULL, 0, NULL)""",
        [("gruppo", "g1", 3, 90.0), ("gruppo", "g2", 0, 100.0)])
    con.executemany("INSERT INTO affinita VALUES ('gruppo', ?, ?, 'camera', NULL, ?, ?)",
                    [("g1", "g2", 5, 40.0), ("g2", "g1", 5, 60.0), ("g1", "g1", 5, 80.0)])
    checks.controllo_metriche_invarianti(con, "r1")
    dettagli = {r[0] for r in con.execute("SELECT split_part(dettaglio, ':', 1) FROM controllo_qualita").fetchall()}
    assert dettagli == {"somma_quote_100", "nessuna_riga_a_zero_votazioni", "affinita_simmetrica",
                        "affinita_con_se_stesso_100"}
    assert {r[2] for r in _righe(con)} == {"bloccante"}


def test_openpolis_presenze_senato_warning_sopra_3_punti(con, monkeypatch):
    import openpolis_client
    con.execute("UPDATE persona SET uri_senato = 'osr/' || id")
    con.executemany("INSERT INTO statistiche_persona (persona_id, ramo, pct_presenza) VALUES (?, 'senato', ?)",
                    [("p0", 90.0), ("p1", 90.0), ("p2", None)])
    membri = [{"osr_identifier": "osr/p0", "n_voting": 110, "n_present": 87, "n_mission": 10},   # 87,0%: −3,0
              {"osr_identifier": "osr/p1", "n_voting": 110, "n_present": 86, "n_mission": 10},   # 86,0%: +4,0
              {"osr_identifier": "osr/p2", "n_voting": 110, "n_present": 86, "n_mission": 10}]
    monkeypatch.setattr(openpolis_client, "membri", lambda ramo: membri)
    checks.controllo_openpolis_presenze_senato(con, "r1")
    assert _righe(con) == [("openpolis_presenze_senato", "p1", "warning"), ("openpolis_presenze_senato", "p2", "info")]


def test_duplicati_di_persona_votazione_e_atto_bloccano(con):
    con.execute("UPDATE persona SET data_nascita = DATE '1970-01-01' WHERE id IN ('p0', 'p1')")
    con.execute("UPDATE persona SET cognome = 'Persona0' WHERE id = 'p1'")
    con.execute("INSERT INTO seduta (id, ramo, data) VALUES ('s1', 'camera', DATE '2023-01-10')")
    for vid in ("v1", "v2"):
        _votazione(con, vid, (0, 0, 0))
        con.execute("UPDATE votazione SET seduta_id = 's1', numero = 7 WHERE id = ?", [vid])
    for aid in ("a1", "a2"):
        con.execute("INSERT INTO atto (id, ramo, tipo, numero, titolo) VALUES (?, 'camera', 'ddl', '12', 't')", [aid])
    checks.controllo_duplicati(con, "r1")
    assert [r for r in _righe(con) if r[0] == "duplicati"] == [
        ("duplicati", "a1, a2", "bloccante"), ("duplicati", "p0, p1", "bloccante"), ("duplicati", "v1, v2", "bloccante")]


def test_nessun_duplicato_nessuna_riga(con):
    checks.controllo_duplicati(con, "r1")
    assert _righe(con) == []


# ---------- T5.1: membri in carica (D-168) ------------------------------------

def _quattro_voti(con, vid, chi=("p0", "p1", "p2", "p3")):
    con.executemany("INSERT INTO voto (votazione_id, persona_id, espressione, gruppo_id, stato_gruppo) "
                    "VALUES (?, ?, 'favorevole', 'g1', 'registrato')", [(vid, p) for p in chi])


def test_membro_in_carica_senza_voto_e_da_controllare(con):
    """D-168 punto 1 (redazione, 26/11/2026): non blocca, si pubblica e va nella dashboard come «da controllare»."""
    _votazione(con, "v1", (3, 0, 0))
    _quattro_voti(con, "v1", ("p0", "p1", "p2"))
    checks.controllo_membri_votazione(con, "r1")
    assert {(r[1], r[2]) for r in _righe(con)} == {("p3", "warning"), ("v1", "warning")}
    assert _dettaglio(con, "p3").startswith(checks.DA_CONTROLLARE)
    assert _dettaglio(con, "v1").startswith(checks.DA_CONTROLLARE + "camera: 3 voti, 4 membri")


def test_camera_giorno_di_fine_mandato_senza_riga_e_info(con):
    con.execute("UPDATE mandato SET data_fine = DATE '2023-01-10' WHERE id = 'm3camera'")
    _votazione(con, "v1", (3, 0, 0))
    _quattro_voti(con, "v1", ("p0", "p1", "p2"))
    checks.controllo_membri_votazione(con, "r1")
    assert _righe(con) == [("membri_votazione", "p3", "info")]
    assert "giorno di fine" in _dettaglio(con, "p3")


def test_votazione_documentata_e_warning(con, monkeypatch):
    monkeypatch.setattr(checks.config, "MEMBRI_SCARTI_DOCUMENTATI", {"v1": "nota di prova"})
    _votazione(con, "v1", (3, 0, 0))
    _quattro_voti(con, "v1", ("p0", "p1", "p2"))
    checks.controllo_membri_votazione(con, "r1")
    assert _righe(con) == [("membri_votazione", "v1", "warning")]
    assert not _dettaglio(con, "v1").startswith(checks.DA_CONTROLLARE)


def test_voto_fuori_dal_mandato_e_da_controllare(con):
    con.execute("UPDATE mandato SET data_fine = DATE '2022-12-31' WHERE id = 'm3camera'")
    _votazione(con, "v1", (4, 0, 0))
    _quattro_voti(con, "v1")
    checks.controllo_membri_votazione(con, "r1")
    assert ("membri_votazione", "p3", "warning") in _righe(con)
    assert _dettaglio(con, "p3").startswith(checks.DA_CONTROLLARE)


# ---------- votazioni Openpolis pubblicate poi dalla fonte ufficiale (29/11/2026) ----------

def _ufficiale_c705(con, vid="camera_2022_0029_150", tipo="fiducia"):
    con.execute("INSERT OR IGNORE INTO seduta (id, ramo, numero, data) VALUES ('camera_s0029', 'camera', 29, DATE '2022-12-28')")
    con.execute("""INSERT INTO votazione (id, ramo, data, seduta_id, oggetto, tipo, modalita, favorevoli, contrari, astenuti,
                                          is_principale, fonte_id, fonte_uri)
                   VALUES (?, 'camera', DATE '2022-12-28', 'camera_s0029', 'prova', ?, 'nominale', 206, 145, 3, TRUE,
                           'camera_sparql', 'test://')""", [vid, tipo])
    con.execute("INSERT INTO votazione_atto (votazione_id, atto_uri, atto_id, metodo) VALUES (?, 'test://ac705', 'camera_ac_705', 'fonte')", [vid])


def test_votazione_attuale_openpolis_segue_l_id_ufficiale(con):
    nostro = "camera_2022_0029_fiducia_c705"
    assert checks.votazione_attuale_openpolis(con, nostro) is None  # non caricata
    _ufficiale_c705(con, tipo="altro")
    assert checks.votazione_attuale_openpolis(con, nostro) is None  # stesso atto e seduta, ma non è una fiducia
    _ufficiale_c705(con, "camera_2022_0029_151")
    assert checks.votazione_attuale_openpolis(con, nostro) == "camera_2022_0029_151"
    _ufficiale_c705(con, "camera_2022_0029_152")
    assert checks.votazione_attuale_openpolis(con, nostro) is None  # due candidate: nessuna scelta
    _votazione(con, nostro, (206, 145, 3))
    assert checks.votazione_attuale_openpolis(con, nostro) == nostro  # il nostro id c'è ancora


def test_nota_openpolis_su_votazione_ora_ufficiale_avvisa(con):
    con.execute("DELETE FROM nota_anomalia")
    for vid in ("camera_2022_0029_fiducia_c705", "camera_2024_0376_006", "camera_2024_0396_fiducia_c2164", "v1"):
        con.execute("INSERT INTO nota_anomalia VALUES ('votazione', ?, 'testo', 'approvata', 'la redazione', DATE '2026-11-01')", [vid])
    _ufficiale_c705(con)                                               # C.705: ufficiale con un altro id
    _votazione(con, "camera_2024_0376_006", (266, 0, 0))
    con.execute("UPDATE votazione SET fonte_id = 'camera_sparql' WHERE id = 'camera_2024_0376_006'")  # stesso id, ufficiale
    _votazione(con, "v1", (0, 0, 0))                                   # non è una votazione Openpolis: nessun avviso
    # c2164 non caricata: nessuna conclusione
    checks.controllo_note_anomalie_votazioni(con, "r1")
    assert _righe(con) == [("note_anomalie_votazioni", "camera_2022_0029_fiducia_c705", "warning"),
                           ("note_anomalie_votazioni", "camera_2024_0376_006", "warning")]
    assert "camera_2022_0029_150" in _dettaglio(con, "camera_2022_0029_fiducia_c705")


def test_totali_resoconto_su_votazione_ufficiale_con_altro_id_solo_warning(con):
    _ufficiale_c705(con)
    checks.controllo_totali_resoconto(con, "r1")
    # totali uguali al resoconto ma voti individuali assenti: differenza segnalata, non bloccante
    assert _righe(con) == [("totali_resoconto", "camera_2022_0029_150", "warning")]
