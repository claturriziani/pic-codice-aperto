"""Mappatura gruppo → partito (D-40, D-49): CSV approvati, vincoli dello schema, vista voto_partito e
controlli. DB temporaneo con righe di prova, mai il DB reale."""

import csv

import duckdb
import pytest

import checks
import config
import db


@pytest.fixture
def con(tmp_path):
    c = db.connect(tmp_path / "test.duckdb")
    db.init_db(c)
    # solo le righe di prova: le mappature reali restano fuori dai test sulla vista
    c.execute("DELETE FROM mappa_gruppo_partito")
    c.execute("DELETE FROM mappa_persona_partito")
    c.executemany("INSERT INTO persona (id, nome, cognome) VALUES (?, 'Test', ?)", [("p1", "Uno"), ("p2", "Due"), ("p3", "Tre")])
    c.execute("INSERT INTO gruppo (id, ramo, nome_ufficiale) VALUES ('misto', 'camera', 'Misto'), ('g1', 'camera', 'G1')")
    c.execute("INSERT INTO adesione_gruppo (persona_id, gruppo_id, componente, data_inizio) VALUES "
              "('p1', 'misto', NULL, DATE '2022-10-13'), ('p2', 'misto', 'COMP', DATE '2022-10-13'), "
              "('p3', 'g1', NULL, DATE '2022-10-13')")
    c.execute("INSERT INTO votazione (id, ramo, data, oggetto, tipo, modalita, fonte_uri) "
              "VALUES ('v1', 'camera', DATE '2023-01-10', 'prova', 'altro', 'nominale', 'test://')")
    c.executemany("INSERT INTO voto (votazione_id, persona_id, espressione, gruppo_id, stato_gruppo) "
                  "VALUES ('v1', ?, 'favorevole', ?, 'registrato')", [("p1", "misto"), ("p2", "misto"), ("p3", "g1")])
    yield c
    c.close()


def _mappa_gruppo(con, gruppo, componente, partito, stato="partito", inizio="2022-10-13", fine=None):
    con.execute("INSERT INTO mappa_gruppo_partito (gruppo_id, componente, partito_id, stato_partito, data_inizio, "
                "data_fine, fonte_uri) VALUES (?, ?, ?, ?, ?, ?, 'test://')", [gruppo, componente, partito, stato, inizio, fine])


def _risolti(con):
    return {r[0]: r[1:] for r in con.execute(
        "SELECT persona_id, stato_partito, partito_id, origine FROM voto_partito").fetchall()}


def test_stato_esplicito_obbligatorio(con):
    # mai un NULL silenzioso: senza partito serve lo stato 'misto_nessuna_componente', e viceversa
    with pytest.raises(duckdb.ConstraintException):
        _mappa_gruppo(con, "misto", None, None, stato="partito")
    with pytest.raises(duckdb.ConstraintException):
        _mappa_gruppo(con, "misto", None, "fdi", stato="misto_nessuna_componente")


def test_vista_risolve_componente_misto_e_persona(con):
    _mappa_gruppo(con, "misto", None, None, stato="misto_nessuna_componente")
    _mappa_gruppo(con, "misto", "COMP", "avs")
    _mappa_gruppo(con, "g1", None, "pd")
    con.execute("INSERT INTO mappa_persona_partito (persona_id, partito_id, stato_partito, data_inizio, fonte_uri) "
                "VALUES ('p3', 'm5s', 'partito', DATE '2023-01-01', 'test://')")
    assert _risolti(con) == {
        "p1": ("misto_nessuna_componente", None, "gruppo"),
        "p2": ("partito", "avs", "gruppo"),
        "p3": ("partito", "m5s", "persona"),  # la persona prevale sul gruppo
    }


def test_voto_senza_mappatura_blocca(con):
    _mappa_gruppo(con, "misto", "COMP", "avs")
    checks.controllo_voti_senza_partito(con, "r1")
    bloccanti = {r[0] for r in con.execute(
        "SELECT oggetto_id FROM controllo_qualita WHERE gravita = 'bloccante'").fetchall()}
    assert bloccanti == {"p1 misto", "p3 g1"}


def test_mappature_sovrapposte_bloccano(con):
    _mappa_gruppo(con, "g1", None, "azione-iv", fine="2023-11-19")
    _mappa_gruppo(con, "g1", None, "azione", inizio="2023-11-19")
    checks.controllo_mappe_partito_sovrapposte(con, "r1")
    assert con.execute("SELECT count(*) FROM controllo_qualita WHERE gravita = 'bloccante'").fetchone()[0] == 1


def _csv(nome):
    with (config.MAPPATURE_DIR / nome).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_csv_approvati_coerenti():
    partiti = {r["id"]: r for r in _csv("partiti.csv")}
    assert "svp" not in partiti and "impegno-civico" not in partiti  # D-49 (11)
    assert {r["coalizione_2022_id"] for r in partiti.values()} <= {r["id"] for r in _csv("coalizioni.csv")}
    for nome in ("gruppi_partiti.csv", "persone_partiti.csv", "partiti_governo.csv"):
        for r in _csv(nome):
            assert r["fonte_uri"].startswith("http"), (nome, r)
            if r.get("stato_partito", "partito") == "partito":
                assert r["partito_id"] in partiti, (nome, r)
            else:
                assert r["partito_id"] == "", (nome, r)


def test_partiti_governo_date_d49():
    righe = _csv("partiti_governo.csv")
    # D-174 (29/11/2026): si cerca la riga, non l'ultima riga del partito: un partito può avere più righe (un cambio di
    # posizione dopo una fiducia) e una scelta futura dalla dashboard aggiunge righe senza rompere questi controlli
    def riga(partito_id: str, **campi: str) -> bool:
        return any(r["partito_id"] == partito_id and all(r[k] == v for k, v in campi.items()) for r in righe)

    assert riga("azione-iv", data_fine="2023-11-19")
    assert riga("azione", data_inizio="2023-11-09") and riga("iv", data_inizio="2023-11-09")
    assert riga("futuro-nazionale-vannacci", data_inizio="2026-06-10")
    # posizione scelta dalla dashboard il 27/11/2026: data di inizio = prima fiducia della issue n. 1, prima nessuna riga
    # (dato non disponibile). Il test controlla le righe presenti, non l'assenza di righe: una scelta futura non lo rompe.
    assert riga("scn", ruolo="maggioranza", data_inizio="2026-11-25")
    assert riga("avanti-psi", ruolo="opposizione", data_inizio="2026-11-26")
    for r in righe:
        assert r["ruolo"] in {"maggioranza", "opposizione", "appoggio_esterno"} and r["data_inizio"] >= "2022-10-22", r


# ---------- periodo del partito in Parlamento (D-165) ----------

def test_periodi_in_parlamento_dal_al_e_fonte():
    from datetime import date

    import export_sito
    d = date
    mappe = [
        {"ramo": "senato", "data_inizio": d(2022, 10, 13), "data_fine": d(2023, 11, 8), "fonte_uri": "s"},
        {"ramo": "camera", "data_inizio": d(2022, 10, 18), "data_fine": d(2023, 11, 19), "fonte_uri": "c"},
    ]
    per = {p["ramo"]: p for p in export_sito.periodi_in_parlamento(mappe)}
    assert (per["camera"]["dal"], per["camera"]["al"], per["camera"]["fonte_uri_al"]) == (d(2022, 10, 18), d(2023, 11, 19), "c")
    assert (per["senato"]["al"], per["senato"]["fonte_uri_al"]) == (d(2023, 11, 8), "s")
    # Parlamento: la prima data d'inizio e l'ultima di fine tra i due rami
    assert (per["parlamento"]["dal"], per["parlamento"]["fonte_uri_dal"], per["parlamento"]["al"]) == (d(2022, 10, 13), "s", d(2023, 11, 19))
    assert not any(p["dopo_composizione_2022"] for p in per.values())


def test_periodi_in_parlamento_riga_aperta_e_ramo_assente():
    from datetime import date

    import export_sito
    mappe = [{"ramo": "camera", "data_inizio": date(2026, 5, 27), "data_fine": None, "fonte_uri": "c"},
             {"ramo": "camera", "data_inizio": date(2026, 6, 1), "data_fine": date(2026, 7, 1), "fonte_uri": "p"}]
    per = {p["ramo"]: p for p in export_sito.periodi_in_parlamento(mappe)}
    assert set(per) == {"camera", "parlamento"}  # nessuna riga al Senato: nessun periodo, mai una data inventata
    assert per["camera"]["al"] is None and per["camera"]["fonte_uri_al"] is None
    assert per["camera"]["dopo_composizione_2022"] and per["camera"]["fonte_uri_dal"] == "c"
    # la data di composizione 2022 stessa non conta come «dopo»
    assert not export_sito.periodi_in_parlamento(
        [{"ramo": "camera", "data_inizio": config.DATA_COMPOSIZIONE_2022, "data_fine": None, "fonte_uri": "x"}])[0]["dopo_composizione_2022"]
