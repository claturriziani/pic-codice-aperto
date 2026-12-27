"""Votazioni e voti (T1.7/T1.8): regole di normalizzazione, caricamento su DB temporaneo, D-27.

Nessun test qui usa la rete: Openpolis è sostituito da dati di prova (monkeypatch).
"""

from collections import Counter
from datetime import date

import pytest

import checks
import completezza
import config
import db
import openpolis_client
import transform_votazioni as tv

D = date.fromisoformat
URI_V = "http://dati.camera.it/ocd/votazione.rdf/vs19_100_001"
URI_D = "http://dati.camera.it/ocd/deputato.rdf/d{}_19"
GR = "http://dati.camera.it/ocd/gruppoParlamentare.rdf/gr{}"


# ---------- Regole -----------------------------------------------------------

def test_espressioni_camera():
    e = lambda coppie: tv.espressione_camera(coppie)[0]  # noqa: E731
    assert e({("Favorevole", None)}) == "favorevole"
    assert e({("Astensione", None)}) == "astenuto"
    assert e({("Non ha votato", "In missione")}) == "missione"
    assert e({("Non ha votato", "Non ha partecipato")}) == "assente"
    assert e({("Non ha votato", None)}) == "non_votante"
    assert e({("Ha votato", None)}) == "voto_segreto"
    assert tv.espressione_camera({("Favorevole", None)})[1] is False


def test_presidente_di_turno_d45():
    # senza voto espresso: 'presidente'
    assert tv.espressione_camera({("Non ha votato", "Presidente di turno")}) == ("presidente", True)
    # con un voto espresso (fiducie per appello nominale, es. vs19_027_119): conta il voto, resta la presidenza
    assert tv.espressione_camera({("Favorevole", None), ("Non ha votato", "Presidente di turno")}) == ("favorevole", True)
    assert tv.espressione_camera({("Contrario", "Presidente di turno")}) == ("contrario", True)


def test_espressione_sconosciuta_ferma_l_etl():
    with pytest.raises(tv.ValoreSconosciutoError):
        tv.espressione_camera({("Boh", None)})
    with pytest.raises(tv.ValoreSconosciutoError):
        tv.espressione_camera({("Favorevole", None), ("Contrario", None)})


def test_voti_camera_conteggio_fonte_prima_della_normalizzazione():
    righe = [
        {"votazione": URI_V, "deputato": URI_D.format(1), "espressione": "Favorevole", "gruppo": GR.format(1)},
        {"votazione": URI_V, "deputato": URI_D.format(1), "espressione": "Favorevole", "gruppo": GR.format(1)},  # duplicato
        {"votazione": URI_V, "deputato": URI_D.format(2), "espressione": "Favorevole", "nota": "Presidente di turno"},
        {"votazione": URI_V, "deputato": URI_D.format(3), "espressione": "Non ha votato", "nota": "In missione"},
    ]
    persone = {URI_D.format(i): f"p{i}" for i in (1, 2, 3)}
    voti, conteggi = tv.voti_camera(righe, {URI_V: "v1"}, persone)
    assert sorted(voti) == [("v1", "p1", "favorevole", "camera_gr1", False), ("v1", "p2", "favorevole", None, True),
                            ("v1", "p3", "missione", None, False)]
    # il presidente di turno con voto espresso conta (D-45): fonte e nostri danno 2 favorevoli
    assert conteggi["v1"] == Counter({"favorevoli": 2})


def test_voti_camera_deputato_sconosciuto_ferma_l_etl():
    righe = [{"votazione": URI_V, "deputato": URI_D.format(9), "espressione": "Favorevole"}]
    with pytest.raises(tv.ValoreSconosciutoError):
        tv.voti_camera(righe, {URI_V: "v1"}, {})


def test_votazioni_camera_tipi_e_flag():
    raw = [{"votazione": URI_V, "data": "20240105", "seduta": "http://dati.camera.it/ocd/seduta.rdf/s19_100",
            "tipo": "Articolo", "fiducia": "1", "finale": "0", "segreta": "0", "approvato": "1",
            "titolo": "Votazione ", "descrizione": "ART. 1", "favorevoli": "200", "atti": ["a1"], "aic": []}]
    sedute, votazioni, avvisi = tv.normalizza_votazioni_camera(raw)
    v = votazioni[0]
    assert v["id"] == "camera_2024_0100_001" and v["seduta_id"] == "camera_s0100"
    assert (v["tipo"], v["tipo_fonte"], v["fiducia_fonte"], v["finale_fonte"]) == ("fiducia", "Articolo", True, False)
    assert v["esito"] == "approvata" and v["favorevoli"] == 200 and v["contrari"] is None
    assert v["oggetto"] == "Votazione – ART. 1" and v["atti_fonte"] == ["a1"] and not avvisi


def test_votazioni_camera_tipo_sconosciuto():
    raw = [{"votazione": URI_V, "data": "20240105", "tipo": "Nuovo tipo"}]
    with pytest.raises(tv.ValoreSconosciutoError):
        tv.normalizza_votazioni_camera(raw)


def test_valori_in_conflitto_restano_null():
    raw = [{"votazione": URI_V, "data": "20240105", "tipo": "Articolo", "favorevoli": "200",
            "_conflitti": {"favorevoli": {"200", "201"}}}]
    _, votazioni, avvisi = tv.normalizza_votazioni_camera(raw)
    assert votazioni[0]["favorevoli"] is None and avvisi


def _v_senato(**kw):
    base = {"id": "senato_2023_0100_001", "data": D("2023-03-01"), "modalita": "nominale",
            "_presidenti": [], "_votanti_segreta": []}
    return {**base, **kw}


def test_voti_senato_assenti_e_presidente():
    uri = "http://dati.senato.it/votazione/19-100-1"
    righe = [{"votazione": uri, "senatore": "s1", "espressione": "http://dati.senato.it/osr/favorevole"},
             {"votazione": uri, "senatore": "s2", "espressione": "http://dati.senato.it/osr/inCongedoMissione"}]
    persone = {"s1": "p1", "s2": "p2", "s3": "p3", "s4": "p4"}
    in_carica = {D("2023-03-01"): {"p1", "p2", "p3", "p4"}}
    voti, conteggi, _ = tv.voti_senato(righe, {uri: _v_senato(_presidenti=["s4"])}, persone, in_carica)
    assert sorted(voti) == [("senato_2023_0100_001", "p1", "favorevole", None, False),
                            ("senato_2023_0100_001", "p2", "missione", None, False),
                            ("senato_2023_0100_001", "p3", "assente", None, False),
                            ("senato_2023_0100_001", "p4", "presidente", None, True)]
    assert conteggi["senato_2023_0100_001"] == Counter({"favorevoli": 1})


def test_voti_senato_presidente_che_vota_d48():
    uri = "http://dati.senato.it/votazione/19-54-1"
    righe = [{"votazione": uri, "senatore": "s1", "espressione": "http://dati.senato.it/osr/favorevole"},
             {"votazione": uri, "senatore": "s2", "espressione": "http://dati.senato.it/osr/contrario"}]
    persone = {"s1": "p1", "s2": "p2"}
    voti, conteggi, _ = tv.voti_senato(righe, {uri: _v_senato(modalita="appello", _presidenti=["s1"])}, persone,
                                       {D("2023-03-01"): {"p1", "p2"}})
    assert sorted(voti) == [("senato_2023_0100_001", "p1", "favorevole", None, True),
                            ("senato_2023_0100_001", "p2", "contrario", None, False)]
    assert conteggi["senato_2023_0100_001"] == Counter({"favorevoli": 1, "contrari": 1})


def test_voti_senato_segreta():
    uri = "http://dati.senato.it/votazione/19-100-2"
    persone = {"s1": "p1", "s2": "p2"}
    voti, _, _ = tv.voti_senato([], {uri: _v_senato(modalita="segreta", _votanti_segreta=["s1"])}, persone,
                                {D("2023-03-01"): {"p1", "p2"}})
    assert sorted(v[2] for v in voti) == ["assente", "voto_segreto"]


def test_tipi_senato_verifica_e_controprova():
    raw = [{"votazione": "http://dati.senato.it/votazione/19-123-1", "seduta": "s", "numeroSeduta": "123",
            "data": "2023-11-14", "numero": "1", "label": "Verifica", "tipoVotazione": "verifica numero legale",
            "esito": ""},
           {"votazione": "http://dati.senato.it/votazione/19-123-4", "seduta": "s", "numeroSeduta": "123",
            "data": "2023-11-14", "numero": "4", "label": "Controprova", "tipoVotazione": "controprova",
            "esito": "respinto"}]
    _, votazioni, _ = tv.normalizza_votazioni_senato(raw)
    assert [(v["tipo"], v["modalita"], v["esito"]) for v in votazioni] == [
        ("verifica_numero_legale", "nominale", None), ("controprova", "nominale", "respinta")]
    assert "verifica_numero_legale" in config.TIPI_SENZA_VOTI


# ---------- Caricamento su DB temporaneo ------------------------------------

@pytest.fixture
def con(tmp_path):
    c = db.connect(tmp_path / "test.duckdb")
    db.init_db(c)
    for i in range(1, 5):
        c.execute("INSERT INTO persona (id, nome, cognome, uri_camera) VALUES (?, 'T', ?, ?)",
                  [f"p{i}", f"P{i}", URI_D.format(i)])
        c.execute("INSERT INTO mandato (id, persona_id, ramo, data_inizio) VALUES (?, ?, 'camera', DATE '2022-10-13')",
                  [f"m{i}", f"p{i}"])
    c.execute("INSERT INTO gruppo (id, ramo, nome_ufficiale) VALUES ('camera_gr1', 'camera', 'Uno'), ('camera_gr2', 'camera', 'Due')")
    for i in range(1, 5):
        c.execute("INSERT INTO adesione_gruppo (persona_id, gruppo_id, data_inizio) VALUES (?, 'camera_gr2', DATE '2022-10-13')",
                  [f"p{i}"])
    yield c
    c.close()


def _raw_camera(n=1):
    return [{"votazione": f"http://dati.camera.it/ocd/votazione.rdf/vs19_100_{k:03d}", "data": "20240105",
             "seduta": "http://dati.camera.it/ocd/seduta.rdf/s19_100", "tipo": "Articolo", "favorevoli": "1",
             "contrari": "0", "astenuti": "0", "atti": [], "aic": []} for k in range(1, n + 1)]


def test_caricamento_idempotente_e_gruppo_d42(con):
    righe = [
        # gruppo sul voto descritto nell'anagrafica: vale quello
        {"votazione": URI_V, "deputato": URI_D.format(1), "espressione": "Favorevole", "gruppo": GR.format(1)},
        # gruppo sul voto non descritto (come gr4153): vale l'adesione alla data, il valore pubblicato resta
        {"votazione": URI_V, "deputato": URI_D.format(2), "espressione": "Non ha votato", "nota": "In missione",
         "gruppo": GR.format(4153)},
        {"votazione": URI_V, "deputato": URI_D.format(3), "espressione": "Non ha votato", "nota": "Non ha partecipato"},
        {"votazione": URI_V, "deputato": URI_D.format(4), "espressione": "Non ha votato", "nota": "Non ha partecipato"},
    ]
    for _ in range(2):  # rilanciare non duplica nulla
        out = tv.carica_periodo(con, "camera", D("2024-01-01"), D("2024-12-31"), _raw_camera(), iter([righe]))
    assert out["votazioni"] == 1 and out["voti"] == 4
    assert con.execute("SELECT persona_id, gruppo_id, gruppo_fonte_id FROM voto ORDER BY 1").fetchall() == [
        ("p1", "camera_gr1", "camera_gr1"), ("p2", "camera_gr2", "camera_gr4153"),
        ("p3", "camera_gr2", None), ("p4", "camera_gr2", None)]
    assert con.execute("SELECT favorevoli, contrari, astenuti FROM conteggio_fonte").fetchone() == (1, 0, 0)


def test_salto_di_numerazione_senza_riscontro_non_e_mancante(con):
    raw = _raw_camera(3)
    raw.pop(1)
    tv.carica_periodo(con, "camera", D("2024-01-01"), D("2024-12-31"), raw, iter([[]]))
    assert completezza.votazioni_mancanti_camera(con, D("2024-01-01"), D("2024-12-31"), [], {}) == []


def test_numerazione_e_openpolis_trovano_le_mancanti(con):
    raw = _raw_camera(3)
    raw.pop(1)  # manca la n. 2
    tv.carica_periodo(con, "camera", D("2024-01-01"), D("2024-12-31"), raw, iter([[]]))
    elenco = [{"identifier": "vs19_100_004", "sitting": {"date": "2024-01-05", "number": 100}, "title": "quarta",
               "sub_vote_type": "ODG"},
              {"identifier": "manual_19_337_1", "sitting": {"date": "2024-07-29", "number": 337}, "title": "dup"}]
    elenco.append({"identifier": "vs19_100_002", "sitting": {"date": "2024-01-05", "number": 100}, "title": "seconda"})
    righe = completezza.votazioni_mancanti_camera(con, D("2024-01-01"), D("2024-12-31"), elenco, {(100, 5): D("2024-01-05")})
    assert sorted((r["votazione_id"], r["rilevata_da"]) for r in righe) == [
        ("camera_2024_0100_002", "numerazione"), ("camera_2024_0100_004", "openpolis"), ("camera_2024_0100_005", "dump")]


# ---------- D-27 (test d'integrazione, Openpolis finto) ----------------------

def _openpolis_finto(monkeypatch, voti_nominali, n=(2, 1, 0), id_ok=("vs19_376_006",)):
    membri = [{"slug": f"m{i}", "ocd_identifier": f"http://dati.camera.it/ocd/persona.rdf/p{i}"} for i in range(1, 5)]

    def votazione(id_op, refresh=False):
        return {"sitting": {"date": "2024-11-05", "number": 376}, "original_title": "prova", "is_final": True,
                "is_confidence": False, "outcome": "Approvata", "n_ayes": n[0], "n_nos": n[1], "n_abstained": n[2],
                "n_present": 3, "n_voting": 3, "n_majority": 2, "bills": [],
                "members_votes": voti_nominali if id_op in id_ok else []}

    monkeypatch.setattr(openpolis_client, "membri", lambda ramo, refresh=False: membri)
    monkeypatch.setattr(openpolis_client, "votazione", votazione)


def _mv(slug, voto):
    return {"vote": voto, "membership": {"slug": slug}}


def test_d27_carica_con_fonte_openpolis(con, monkeypatch):
    _openpolis_finto(monkeypatch, [_mv("m1", "AYE"), _mv("m2", "AYE"), _mv("m3", "NO"), _mv("m4", "MIS")])
    esiti = completezza.carica_d27(con)
    assert esiti["camera_2024_0376_006"].startswith("caricata")
    assert esiti["camera_2024_0376_017"].startswith("NON caricata")  # nessun voto nominale
    v = con.execute("SELECT fonte_id, fonte_uri, tipo, favorevoli FROM votazione WHERE id = 'camera_2024_0376_006'").fetchone()
    assert v[0] == "openpolis" and v[1].endswith("/votings/vs19_376_006/") and v[2:] == ("finale", 2)
    assert con.execute("SELECT count(*) FROM voto WHERE votazione_id = 'camera_2024_0376_006'").fetchone()[0] == 4
    # rilanciare non duplica
    completezza.carica_d27(con)
    assert con.execute("SELECT count(*) FROM voto WHERE votazione_id = 'camera_2024_0376_006'").fetchone()[0] == 4


def test_d27_non_carica_se_la_somma_non_torna(con, monkeypatch):
    _openpolis_finto(monkeypatch, [_mv("m1", "AYE"), _mv("m2", "NO"), _mv("m3", "NO"), _mv("m4", "MIS")])
    esiti = completezza.carica_d27(con)
    assert "somma dei voti" in esiti["camera_2024_0376_006"]
    assert con.execute("SELECT count(*) FROM votazione WHERE fonte_id = 'openpolis'").fetchone()[0] == 0


def test_d27_non_carica_se_una_persona_non_si_abbina(con, monkeypatch):
    _openpolis_finto(monkeypatch, [_mv("m1", "AYE"), _mv("m2", "AYE"), _mv("m3", "NO"), _mv("sconosciuto", "MIS")])
    assert "non abbinate" in completezza.carica_d27(con)["camera_2024_0376_006"]


def test_d27_resta_l_ufficiale_se_la_camera_la_pubblica(con, monkeypatch):
    _openpolis_finto(monkeypatch, [_mv("m1", "AYE"), _mv("m2", "AYE"), _mv("m3", "NO"), _mv("m4", "MIS")])
    raw = [{"votazione": "http://dati.camera.it/ocd/votazione.rdf/vs19_376_006", "data": "20241105",
            "seduta": "http://dati.camera.it/ocd/seduta.rdf/s19_376", "tipo": "Finale atto Camera", "atti": [], "aic": []}]
    tv.carica_periodo(con, "camera", D("2024-01-01"), D("2024-12-31"), raw, iter([[]]))
    esiti = completezza.carica_d27(con)
    assert "pubblicata dalla Camera come camera_2024_0376_006" in esiti["camera_2024_0376_006"]
    assert con.execute("SELECT fonte_id FROM votazione WHERE id = 'camera_2024_0376_006'").fetchone()[0] == "camera_sparql"


def test_export_parquet_esclude_openpolis(con, monkeypatch, tmp_path):
    import step_votazioni
    monkeypatch.setattr(config, "PROCESSED_DIR", tmp_path / "processed")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    _openpolis_finto(monkeypatch, [_mv("m1", "AYE"), _mv("m2", "AYE"), _mv("m3", "NO"), _mv("m4", "MIS")])
    completezza.carica_d27(con)
    righe = [{"votazione": URI_V, "deputato": URI_D.format(1), "espressione": "Favorevole"}]
    tv.carica_periodo(con, "camera", D("2024-01-01"), D("2024-01-31"), _raw_camera(), iter([righe]))
    step_votazioni.esporta_parquet(con, "camera", [2024])
    path = tmp_path / "processed" / "open" / "voti" / "ramo=camera" / "anno=2024" / "voti.parquet"
    fonti = con.execute(f"SELECT DISTINCT fonte_id FROM '{path}'").fetchall()
    assert fonti == [("camera_sparql",)]


def test_voto_con_deputato_non_valido_non_si_attribuisce(con):
    righe = [{"votazione": URI_V, "deputato": URI_D.format(1), "espressione": "Favorevole"},
             {"votazione": URI_V, "deputato": URI_D.format(0), "espressione": "Favorevole", "gruppo": GR.format(1)}]
    tv.carica_periodo(con, "camera", D("2024-01-01"), D("2024-12-31"), _raw_camera(), iter([righe]))
    assert con.execute("SELECT count(*) FROM voto").fetchone()[0] == 1
    assert con.execute("SELECT uri_fonte, espressione_fonte, gruppo_fonte_id FROM voto_non_attribuito").fetchall() == [
        (URI_D.format(0), "Favorevole", "camera_gr1")]
    # la fonte pubblica 2 favorevoli: conteggio_fonte li conta entrambi
    assert con.execute("SELECT favorevoli FROM conteggio_fonte").fetchone()[0] == 2
    import checks
    checks.controllo_voto_non_attribuito(con, "r1")
    assert con.execute("SELECT gravita FROM controllo_qualita WHERE controllo = 'voto_non_attribuito'").fetchall() == [("warning",)]


def test_piu_tipi_sulla_stessa_votazione_nessuna_scelta():
    raw = [{"votazione": URI_V, "data": "20241105", "tipo": "Altre", "titolo": "Votazione ", "descrizione": "EM 1.23",
            "_conflitti": {"tipo": {"Altre", "Emendamento"}, "descrizione": {"EM 1.23", "Emendamento 1.23"},
                           "titolo": {"Votazione ", "Votazione Emendamento 1.23"}}}]
    _, votazioni, avvisi = tv.normalizza_votazioni_camera(raw)
    v = votazioni[0]
    assert (v["tipo"], v["tipo_fonte"]) == ("altro", "Altre | Emendamento")
    assert "Emendamento 1.23" in v["oggetto"] and "EM 1.23" in v["oggetto"] and avvisi


def test_anno_auto_sceglie_il_primo_anno_non_caricato(con):
    import step_votazioni
    assert step_votazioni.anno_auto(con, "senato", D("2026-10-20")) == 2022
    con.execute("INSERT INTO sync_log (id, passo, esito) VALUES ('votazioni_senato_2022', 'votazioni_senato_2022', 'ok')")
    con.execute("INSERT INTO sync_log (id, passo, esito) VALUES ('votazioni_senato_2023_parziale', 'votazioni_senato_2023_parziale', 'ok')")
    assert step_votazioni.anno_auto(con, "senato", D("2026-10-20")) == 2023
    for anno in range(2023, 2027):
        con.execute("INSERT INTO sync_log (id, passo, esito) VALUES (?, ?, 'ok')", [f"votazioni_senato_{anno}"] * 2)
    assert step_votazioni.anno_auto(con, "senato", D("2026-10-20")) is None


def test_presidente_del_senato_non_e_atteso_d50(con):
    # D-50: nel periodo della presidenza (vista presidenza_assemblea, da presidenze_assemblea.csv) il
    # Presidente del Senato non è tra gli attesi, quindi l'ETL non gli ricava 'assente'
    for i in (1, 2):
        con.execute("INSERT INTO mandato (id, persona_id, ramo, data_inizio) VALUES (?, ?, 'senato', DATE '2022-10-13')",
                    [f"s{i}", f"p{i}"])
    con.execute("DELETE FROM presidenza_assemblea_manuale")
    con.execute("INSERT INTO presidenza_assemblea_manuale VALUES ('p1', 'senato', DATE '2022-10-13', NULL, 'https://www.senato.it/x', NULL)")
    attesi = tv.in_carica_per_data(con, "senato", [D("2022-10-12"), D("2023-01-10")])
    assert attesi[D("2023-01-10")] == {"p2"}
    assert con.execute("SELECT ramo, fonte_uri FROM presidenza_assemblea WHERE persona_id = 'p1'").fetchall() == [
        ("senato", "https://www.senato.it/x")]


def test_presidenze_csv_ha_fonte_ufficiale(con):
    righe = con.execute("SELECT persona_id, ramo, data_inizio, fonte_uri FROM presidenza_assemblea_manuale").fetchall()
    assert righe == [("ignazio-la-russa", "senato", D("2022-10-13"),
                      "https://www.senato.it/composizione/senatori/elenco-alfabetico/scheda-attivita?did=1275")]


def _giorno_subentro(con, espressioni):
    """Seduta 70 del 31/05/2023 con 4 votazioni; `espressioni`: persona -> {numero: espressione}.
    p1 inizia il mandato quel giorno, p2 e p3 lo finiscono, p4 è in carica da prima e resta."""
    for pid, inizio, fine in (("p1", "2023-05-31", None), ("p2", "2022-10-13", "2023-05-31"),
                              ("p3", "2022-10-13", "2023-05-31"), ("p4", "2022-10-13", None)):
        con.execute("INSERT INTO mandato (id, persona_id, ramo, data_inizio, data_fine) VALUES (?, ?, 'senato', ?, ?)",
                    [f"s_{pid}", pid, inizio, fine])
    con.execute("INSERT INTO seduta (id, ramo, numero, data) VALUES ('senato_s0070', 'senato', 70, DATE '2023-05-31')")
    for n in range(1, 5):
        con.execute("INSERT INTO votazione (id, ramo, seduta_id, data, numero, oggetto, tipo, modalita, fonte_id, fonte_uri) "
                    "VALUES (?, 'senato', 'senato_s0070', DATE '2023-05-31', ?, 'x', 'altro', 'nominale', 'senato_sparql', ?)",
                    [f"senato_2023_0070_{n:03d}", n, f"http://dati.senato.it/votazione/19-70-{n}"])
    tv.crea_staging(con)
    tv.aggiungi_staging(con, [(f"senato_2023_0070_{n:03d}", pid, espressioni.get(pid, {}).get(n, "assente"), None, False)
                              for pid in ("p1", "p2", "p3", "p4") for n in range(1, 5)])
    tolte = tv.escludi_giorni_subentro(con)
    rimaste = con.execute("SELECT persona_id, list(right(votazione_id, 1)::INT ORDER BY votazione_id) "
                          "FROM voto_stg GROUP BY 1").fetchall()
    return tolte, dict(rimaste)


def test_d62_giorno_di_inizio_non_conta_le_votazioni_prima_della_prima_espressione(con):
    tolte, rimaste = _giorno_subentro(con, {"p1": {3: "favorevole"}})
    assert rimaste["p1"] == [3, 4]  # 1 e 2 precedono il primo voto: né presenza né assenza; 4 resta assenza
    assert "p3" not in rimaste and rimaste["p4"] == [1, 2, 3, 4]


def test_d62_giorno_di_fine_non_conta_le_votazioni_dopo_l_ultima_espressione(con):
    tolte, rimaste = _giorno_subentro(con, {"p2": {2: "missione"}})
    assert rimaste["p2"] == [1, 2]  # 1 resta assenza, 3 e 4 seguono l'ultima espressione


def test_d62_senza_espressioni_nel_giorno_non_conta_nessuna_votazione(con):
    tolte, rimaste = _giorno_subentro(con, {"p2": {1: "contrario"}})
    assert "p3" not in rimaste and "p1" not in rimaste  # fine e inizio senza espressioni
    assert rimaste["p4"] == [1, 2, 3, 4]  # chi non inizia né finisce il mandato quel giorno non cambia
    assert tolte == 4 + 4 + 3


def test_d62_il_controllo_membri_non_segnala_le_votazioni_non_contate(con):
    _giorno_subentro(con, {"p1": {3: "favorevole"}})
    tv.staging_a_voto(con)
    checks.controllo_membri_votazione(con, "r")
    assert con.execute("SELECT count(*) FROM controllo_qualita WHERE oggetto_id IN ('p1', 'p3')").fetchone()[0] == 0


# ---------- D-61 (Senato, Openpolis finto) -----------------------------------

CFG_D61 = {"id": "senato_2023_0090_fiducia_s803", "tipo": "fiducia", "numero": 1, "totali": (2, 1, 1),
           "presenti": 4, "votanti": 4, "maggioranza": 3, "seduta_uri": "http://dati.senato.it/sedutaassemblea/23997",
           "resoconto": "https://www.senato.it/resoconto"}


def _openpolis_senato_finto(monkeypatch, con, voti_nominali, n=(2, 1, 1), presenti=(4, 4, 3), osr_abbinati=5):
    for i in range(1, 6):
        con.execute("INSERT INTO persona (id, nome, cognome, uri_senato) VALUES (?, 'T', ?, ?)",
                    [f"s{i}", f"S{i}", f"http://dati.senato.it/senatore/{i}"])
        con.execute("INSERT INTO mandato (id, persona_id, ramo, data_inizio) VALUES (?, ?, 'senato', DATE '2022-10-13')",
                    [f"ms{i}", f"s{i}"])
    membri = [{"slug": f"m{i}", "osr_identifier": f"http://dati.senato.it/senatore/{i}" if i <= osr_abbinati else None}
              for i in range(1, 6)]

    def votazione(id_op, refresh=False):
        return {"sitting": {"date": "2023-07-20", "number": 90}, "original_title": "Conversione in legge",
                "outcome": "Approvata", "n_ayes": n[0], "n_nos": n[1], "n_abstained": n[2], "n_present": presenti[0],
                "n_voting": presenti[1], "n_majority": presenti[2], "members_votes": voti_nominali}

    monkeypatch.setattr(openpolis_client, "membri", lambda ramo, refresh=False: membri)
    monkeypatch.setattr(openpolis_client, "votazione", votazione)
    monkeypatch.setattr(config, "D61_VOTAZIONI", {"manual_19_90_1": CFG_D61})


VOTI_D61 = [("m1", "AYE"), ("m2", "AYE"), ("m3", "NO"), ("m4", "ABST"), ("m5", "MIS")]


def test_d61_carica_con_fonte_openpolis_e_resoconto(con, monkeypatch):
    _openpolis_senato_finto(monkeypatch, con, [{"vote": v, "membership": {"slug": s}} for s, v in VOTI_D61])
    esiti = completezza.carica_d61(con)
    assert esiti[CFG_D61["id"]].startswith("caricata con 5 voti")
    v = con.execute("SELECT fonte_id, fonte_uri, tipo, favorevoli, contrari, astenuti, presenti, ramo FROM votazione "
                    f"WHERE id = '{CFG_D61['id']}'").fetchone()
    assert v == ("openpolis", "https://www.senato.it/resoconto", "fiducia", 2, 1, 1, 4, "senato")
    assert con.execute("SELECT count(*) FROM voto WHERE votazione_id = ?", [CFG_D61["id"]]).fetchone()[0] == 5
    completezza.carica_d61(con)  # rilanciare non duplica
    assert con.execute("SELECT count(*) FROM voto WHERE votazione_id = ?", [CFG_D61["id"]]).fetchone()[0] == 5


def test_d61_non_carica_se_la_somma_non_torna(con, monkeypatch):
    _openpolis_senato_finto(monkeypatch, con, [{"vote": v, "membership": {"slug": s}} for s, v in VOTI_D61[:2] + [("m3", "AYE")] + VOTI_D61[3:]])
    esiti = completezza.carica_d61(con)
    assert "somma dei voti" in esiti[CFG_D61["id"]]
    assert con.execute("SELECT count(*) FROM votazione WHERE fonte_id = 'openpolis'").fetchone()[0] == 0


def test_d61_non_carica_se_una_persona_non_si_abbina(con, monkeypatch):
    _openpolis_senato_finto(monkeypatch, con, [{"vote": v, "membership": {"slug": s}} for s, v in VOTI_D61], osr_abbinati=4)
    assert "non abbinate" in completezza.carica_d61(con)[CFG_D61["id"]]
    assert con.execute("SELECT count(*) FROM voto WHERE votazione_id = ?", [CFG_D61["id"]]).fetchone()[0] == 0


def test_d61_non_carica_se_presenti_o_votanti_non_tornano(con, monkeypatch):
    _openpolis_senato_finto(monkeypatch, con, [{"vote": v, "membership": {"slug": s}} for s, v in VOTI_D61], presenti=(5, 4, 3))
    assert "presenti/votanti/maggioranza" in completezza.carica_d61(con)[CFG_D61["id"]]


def test_d61_non_carica_se_una_persona_e_ripetuta(con, monkeypatch):
    _openpolis_senato_finto(monkeypatch, con, [{"vote": v, "membership": {"slug": s}} for s, v in VOTI_D61 + [("m1", "AYE")]])
    assert "più di un voto" in completezza.carica_d61(con)[CFG_D61["id"]]


def test_d61_resta_l_ufficiale_se_il_senato_pubblica_la_seduta(con, monkeypatch):
    _openpolis_senato_finto(monkeypatch, con, [{"vote": v, "membership": {"slug": s}} for s, v in VOTI_D61])
    completezza.carica_d61(con)
    con.execute("INSERT INTO seduta (id, ramo, numero, data) VALUES ('senato_s0090', 'senato', 90, DATE '2023-07-20') ON CONFLICT DO NOTHING")
    con.execute("INSERT INTO votazione (id, ramo, seduta_id, data, numero, oggetto, tipo, modalita, fonte_id, fonte_uri) VALUES "
                "('senato_2023_0090_001', 'senato', 'senato_s0090', DATE '2023-07-20', 1, 'x', 'altro', 'appello', 'senato_sparql', 'x')")
    esiti = completezza.carica_d61(con)
    assert "non caricati" in esiti[CFG_D61["id"]]
    assert con.execute("SELECT count(*) FROM votazione WHERE fonte_id = 'openpolis'").fetchone()[0] == 0


# ---------- oggetto delle votazioni Openpolis dal titolo ufficiale dell'atto -----------------

def test_oggetto_openpolis_dal_titolo_dell_atto_e_non_da_openpolis(con, monkeypatch):
    _openpolis_finto(monkeypatch, [_mv("m1", "AYE"), _mv("m2", "AYE"), _mv("m3", "NO"), _mv("m4", "MIS")])
    # atto non caricato: solo tipo e numero dell'atto
    completezza.carica_d27(con)
    assert con.execute("SELECT oggetto FROM votazione WHERE id = 'camera_2024_0376_006'").fetchone()[0] == "Votazione finale – A.C. 2099"
    con.execute("INSERT INTO atto (id, ramo, tipo, numero, titolo) VALUES ('camera_ac_2099', 'camera', 'ddl', '2099', 'Titolo ufficiale dell''atto')")
    completezza.carica_d27(con)
    oggetto, note = con.execute("SELECT oggetto, note FROM votazione WHERE id = 'camera_2024_0376_006'").fetchone()
    assert oggetto == "Votazione finale – Titolo ufficiale dell'atto"
    assert "prova" not in oggetto and "prova" in note  # il titolo Openpolis ("prova") resta solo nella nota interna


def test_nessun_oggetto_openpolis_negli_export(con, monkeypatch, tmp_path):
    import step_votazioni
    monkeypatch.setattr(config, "PROCESSED_DIR", tmp_path / "processed")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    _openpolis_finto(monkeypatch, [_mv("m1", "AYE"), _mv("m2", "AYE"), _mv("m3", "NO"), _mv("m4", "MIS")])
    completezza.carica_d27(con)
    step_votazioni.esporta_parquet(con, "camera", [2024])
    path = tmp_path / "processed" / "open" / "voti" / "ramo=camera" / "anno=2024" / "voti.parquet"
    ids = {r[0] for r in con.execute(f"SELECT DISTINCT votazione_id FROM '{path}'").fetchall()}
    aperti = {r[0] for r in con.execute("SELECT id FROM votazione WHERE fonte_id = 'openpolis'").fetchall()}
    assert aperti and not (ids & aperti)


def test_oggetto_d61_dal_titolo_dell_atto(con, monkeypatch):
    _openpolis_senato_finto(monkeypatch, con, [{"vote": v, "membership": {"slug": s}} for s, v in VOTI_D61])
    con.execute("INSERT INTO atto (id, ramo, tipo, numero, titolo) VALUES ('senato_ddl_57317', 'senato', 'dl_conversione', 'S.803', 'Conversione in legge del d.l. 57/2023')")
    completezza.carica_d61(con)
    assert con.execute("SELECT oggetto FROM votazione WHERE id = ?", [CFG_D61["id"]]).fetchone()[0] == \
        "Votazione questione di fiducia – Conversione in legge del d.l. 57/2023"


def test_cancella_periodo_copre_ogni_chiave_esterna_verso_votazione():
    """PIPE (D-131): ricaricare un periodo dopo le metriche non deve violare chiavi esterne verso `votazione`."""
    import inspect
    import re
    import config
    import transform_votazioni
    schema = config.SCHEMA_PATH.read_text(encoding="utf-8")
    tabelle = set()
    for m in re.finditer(r"CREATE TABLE IF NOT EXISTS (\w+) \((.*?)\n\);", schema, re.S):
        if re.search(r"REFERENCES votazione\(id\)", m.group(2)):
            tabelle.add(m.group(1))
    sorgente = inspect.getsource(transform_votazioni.cancella_periodo)
    assert tabelle and all(f"DELETE FROM {t} " in sorgente for t in tabelle), tabelle


# ---------- NOTTE-DOM: id duplicati nel ricontrollo completo della Camera (run del 15/11/2026) ----------

URI_INTRA = "http://dati.camera.it/ocd/votazione.rdf/vs19_376_012"
P_INTRA = "http://dati.intra.camera.it/ocd/"


def _ocd(**kw):
    base = {"votazione": URI_INTRA, "data": "20241105", "seduta": "http://dati.camera.it/ocd/seduta.rdf/s19_376",
            "tipo": "Articolo", "finale": "1", "approvato": "1", "favorevoli": "200", "titolo": "Votazione finale",
            "atti": ["a1"], "aic": [],
            "_conflitti": {}}
    return {**base, **kw}


def _intra(**kw):
    base = _ocd(**kw)
    base.pop("_conflitti")
    return {**base, "_conflitti": {}, "namespace_intra": True}


def test_duplicati_uri_ripetuta_elenca_l_uri():
    _, votazioni, _ = tv.normalizza_votazioni_camera(_raw_camera(1) * 2)
    with pytest.raises(ValueError) as e:
        tv.controlla_duplicati("camera", votazioni)
    msg = str(e.value)
    assert "id di votazione duplicati" in msg and "1 URI ripetute" in msg
    assert "vs19_100_001 ×2" in msg


def test_duplicati_due_uri_con_lo_stesso_id_elenca_id_e_uri():
    a = {"id": "camera_2024_0100_001", "fonte_uri": "http://dati.camera.it/ocd/votazione.rdf/vs19_100_001"}
    b = {"id": "camera_2024_0100_001", "fonte_uri": "http://dati.camera.it/ocd/votazione.rdf/vs19_100_1"}
    with pytest.raises(ValueError) as e:
        tv.controlla_duplicati("camera", [a, b])
    msg = str(e.value)
    assert "1 id con più URI" in msg and "camera_2024_0100_001" in msg
    assert a["fonte_uri"] in msg and b["fonte_uri"] in msg


def test_duplicati_elenco_limitato_ai_primi_20():
    votazioni = [{"id": f"x{i}", "fonte_uri": f"u{i}"} for i in range(30)] * 2
    with pytest.raises(ValueError) as e:
        tv.controlla_duplicati("camera", votazioni)
    msg = str(e.value)
    assert "30 URI ripetute" in msg and msg.count("×2") == 20 and "…" in msg


def test_carica_periodo_si_ferma_sui_duplicati_prima_di_toccare_il_db(con):
    tv.carica_periodo(con, "camera", D("2024-01-01"), D("2024-12-31"), _raw_camera(), iter([[]]))
    with pytest.raises(ValueError, match="vs19_100_001 ×2"):
        tv.carica_periodo(con, "camera", D("2024-01-01"), D("2024-12-31"), _raw_camera() * 2, iter([[]]))
    assert con.execute("SELECT count(*) FROM votazione").fetchone()[0] == 1  # niente cancellato


def test_unisci_intra_stessa_uri_resta_una_con_la_nota():
    import extract_votazioni as ex
    votazioni, unite = ex.unisci_intra([_ocd()], [_intra(atti=["a2"])])
    assert unite == [URI_INTRA] and len(votazioni) == 1
    v = votazioni[0]
    assert v["intra_anche"] and not v.get("namespace_intra") and v["_conflitti"] == {}
    assert v["atti"] == ["a1", "a2"]
    _, norm, avvisi = tv.normalizza_votazioni_camera(votazioni)
    assert len(norm) == 1 and not avvisi
    assert norm[0]["note"] == tv.NOTA_INTRA and norm[0]["favorevoli"] == 200
    tv.controlla_duplicati("camera", norm)  # nessun errore


def test_unisci_intra_valori_diversi_seguono_la_regola_dei_valori_multipli():
    import extract_votazioni as ex
    votazioni, _ = ex.unisci_intra([_ocd()], [_intra(favorevoli="201")])
    _, norm, avvisi = tv.normalizza_votazioni_camera(votazioni)
    assert norm[0]["favorevoli"] is None and avvisi  # nessun valore scelto
    votazioni, _ = ex.unisci_intra([_ocd()], [_intra(finale="0")])
    with pytest.raises(tv.ValoreSconosciutoError, match="finale"):
        tv.normalizza_votazioni_camera(votazioni)


def test_unisci_intra_solo_intra_resta_come_prima():
    import extract_votazioni as ex
    altra = _intra()
    altra["votazione"] = "http://dati.camera.it/ocd/votazione.rdf/vs19_377_001"
    votazioni, unite = ex.unisci_intra([_ocd()], [altra])
    assert unite == [] and len(votazioni) == 2 and votazioni[1]["namespace_intra"]


def test_voti_della_votazione_unita_letti_una_volta(monkeypatch):
    import extract_votazioni as ex
    letture = []
    monkeypatch.setattr(ex, "_voti_blocco_camera", lambda s, a, b, r: letture.append(("seduta", s, a, b)) or [])
    monkeypatch.setattr(ex, "voti_votazione_camera", lambda uri, r=False: letture.append(("uri", uri)) or [])
    votazioni, _ = ex.unisci_intra([_ocd()], [_intra()])
    list(ex.voti_camera(votazioni))
    assert [x[0] for x in letture] == ["seduta"]


def test_d27_ufficiale_con_lo_stesso_id_tiene_i_suoi_voti(con, monkeypatch):
    # NOTTE-DOM (16/11/2026): la Camera pubblica ora vs19_376_006 con i voti; prima carica_d27 li cancellava
    _openpolis_finto(monkeypatch, [_mv("m1", "AYE"), _mv("m2", "AYE"), _mv("m3", "NO"), _mv("m4", "MIS")])
    uri = "http://dati.camera.it/ocd/votazione.rdf/vs19_376_006"
    raw = [{"votazione": uri, "data": "20241105", "seduta": "http://dati.camera.it/ocd/seduta.rdf/s19_376",
            "tipo": "Finale atto Camera", "favorevoli": "2", "contrari": "0", "astenuti": "0", "atti": [], "aic": []}]
    righe = [{"votazione": uri, "deputato": URI_D.format(i), "espressione": "Favorevole"} for i in (1, 2)]
    tv.carica_periodo(con, "camera", D("2024-01-01"), D("2024-12-31"), raw, iter([righe]))
    esiti = completezza.carica_d27(con)
    assert "pubblicata dalla Camera" in esiti["camera_2024_0376_006"]
    assert con.execute("SELECT count(*) FROM voto WHERE votazione_id = 'camera_2024_0376_006'").fetchone()[0] == 2
    assert con.execute("SELECT favorevoli FROM conteggio_fonte WHERE votazione_id = 'camera_2024_0376_006'").fetchone()[0] == 2
    assert con.execute("SELECT fonte_id FROM votazione WHERE id = 'camera_2024_0376_006'").fetchone()[0] == "camera_sparql"


def test_d27_ufficiale_con_altro_id_toglie_openpolis_e_mancante(con):
    # D-173 (29/11/2026): la Camera pubblica la fiducia su C.705 come camera_2022_0029_150, id diverso dal nostro
    nostro = "camera_2022_0029_fiducia_c705"
    con.execute("""INSERT INTO votazione (id, ramo, data, oggetto, tipo, modalita, favorevoli, contrari, astenuti, fonte_id, fonte_uri)
                   VALUES (?, 'camera', DATE '2022-12-28', 'prova', 'fiducia', 'appello', 1, 0, 0, 'openpolis', 'test://')""", [nostro])
    con.execute("INSERT INTO voto (votazione_id, persona_id, espressione, stato_gruppo) VALUES (?, 'p1', 'favorevole', 'nessun_gruppo_registrato')",
                [nostro])
    con.execute("""INSERT INTO votazione_mancante_fonte (votazione_id, ramo, data, seduta, tipo, descrizione, id_riscontro,
                                                         rilevata_da, rilevata_il)
                   VALUES (?, 'camera', DATE '2022-12-28', 29, 'fiducia', 'prova', 'manual_19_29_1', 'openpolis', DATE '2026-11-28')""",
                [nostro])
    completezza._togli_openpolis_se_diversa(con, nostro, "camera_2022_0029_150")
    for tabella in ("votazione", "votazione_mancante_fonte"):
        assert con.execute(f"SELECT count(*) FROM {tabella} WHERE {'id' if tabella == 'votazione' else 'votazione_id'} = ?",
                           [nostro]).fetchone()[0] == 0, tabella
    assert con.execute("SELECT count(*) FROM voto WHERE votazione_id = ?", [nostro]).fetchone()[0] == 0
