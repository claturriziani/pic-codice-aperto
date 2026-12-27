"""Classificazione tematica senza LLM (T2.3, D-63): regole su casi costruiti a mano, idempotenza su un DB di prova
e invarianti sul DB caricato."""

from datetime import date

import pytest

import classify_temi as ct
import config
import db

TEMI = ct.leggi_temi()


# ---------- parole chiave ----------

@pytest.mark.parametrize("termine, testo, atteso", [
    ("farmaci", "spesa farmaceutica", True),            # prefisso di 6 lettere
    ("DEF", "definizione dei criteri", False),          # parola corta: serve l'uguaglianza
    ("DEF", "Documento di economia e finanza (DEF)", True),
    ("SSN", "SANITA'; SSN", True),
    ("personale sanitario", "personale del servizio sanitario", True),
    ("personale sanitario", "servizio sanitario nazionale", False),  # tutte le parole piene
    ("liste d'attesa", "riduzione delle liste di attesa", True),
])
def test_termine_presente(termine, testo, atteso):
    assert ct.termine_presente(termine, ct.normalizza_testo(testo)) is atteso


def test_termini_separatori_e_parentesi():
    assert ct.termini("legge di bilancio; DEF/NADEF; PNRR (governance e risorse)") == [
        "legge di bilancio", "DEF", "NADEF", "PNRR"]
    assert ct.termini(None) == []


def test_ordina_candidati_parita_e_confidenza():
    ordinati, conf = ct.ordina_candidati(["lavoro-welfare", "sanita"], TEMI, "titolo senza parole chiave")
    assert [t for t, _ in ordinati] == ["lavoro-welfare", "sanita"] and conf is None  # ordine della mappatura
    ordinati, conf = ct.ordina_candidati(["lavoro-welfare", "sanita"], TEMI, "vaccini e farmaci; pensioni")
    assert ordinati[0] == ("sanita", 2) and conf == pytest.approx(2 / 3, abs=1e-3)


# ---------- provvedimenti ----------

def _d(commissioni=(), descrittori=(), titoli=("Titolo",)):
    return {"commissioni": list(commissioni), "descrittori": list(descrittori), "titoli": list(titoli)}


MAPPA = {"2ª (Giustizia)": ["giustizia-sicurezza"], "10ª (X)": ["lavoro-welfare", "sanita"],
         "Riunite 2ª 10ª": ["giustizia-sicurezza", "lavoro-welfare", "sanita"]}


def test_un_candidato_regola_commissione():
    r = ct.classifica_provvedimento(_d(["2ª (Giustizia)"]), MAPPA, TEMI)
    assert (r["tema_id"], r["metodo"], r["stato"], r["confidenza"]) == ("giustizia-sicurezza", "regola_commissione",
                                                                        "assegnato", None)


def test_piu_candidati_in_revisione():
    r = ct.classifica_provvedimento(_d(["10ª (X)"], ["VACCINAZIONI"], ["Disposizioni sui vaccini"]), MAPPA, TEMI)
    assert (r["tema_id"], r["metodo"], r["stato"]) == ("sanita", "teseo_parole_chiave", "da_revisionare")
    assert r["candidati"] == "sanita:1; lavoro-welfare:0"


def test_due_commissioni_unione_dei_candidati():
    r = ct.classifica_provvedimento(_d(["2ª (Giustizia)", "10ª (X)"]), MAPPA, TEMI)
    assert r["stato"] == "da_revisionare" and r["candidati"].split("; ")[0] == "giustizia-sicurezza:0"


@pytest.mark.parametrize("d, motivo", [
    (_d(), "nessuna_commissione_ne_teseo"),
    (_d(descrittori=["LAVORO"]), "nessuna_commissione"),
    (_d(["9ª (non in mappa)"]), "commissione_non_mappata"),
])
def test_senza_segnale_tema_null_con_motivo(d, motivo):
    r = ct.classifica_provvedimento(d, MAPPA, TEMI)
    assert r["tema_id"] is None and r["stato"] == "non_assegnato" and r["motivo_nullo"] == motivo


def test_override_prevale_e_si_riapplica_da_zero():
    base = {"tema_regola_id": "sanita", "metodo_regola": "teseo_parole_chiave", "stato_regola": "da_revisionare",
            "motivo_nullo_regola": None}
    righe = {"50001": {"provvedimento_id": "50001", **base}, "50002": {"provvedimento_id": "50002", **base}}
    ignoti = ct.applica_override(righe, [{"atto_id": "senato_ddl_1", "tema_primario": "lavoro-welfare", "note": "n"},
                                         {"atto_id": "50002", "tema_primario": "economia-fisco"},
                                         {"atto_id": "99999", "tema_primario": "sanita"}],
                                 {"senato_ddl_1": "50001"})
    assert ignoti == ["99999"]
    assert (righe["50001"]["tema_id"], righe["50001"]["metodo"], righe["50001"]["stato"]) == (
        "lavoro-welfare", "override", "assegnato")
    assert righe["50002"]["tema_id"] == "economia-fisco"
    ct.applica_override(righe, [], {})  # override tolto: si torna alle regole
    assert (righe["50001"]["tema_id"], righe["50001"]["metodo"]) == ("sanita", "teseo_parole_chiave")


def test_override_tema_fuori_lista(tmp_path, monkeypatch):
    f = tmp_path / "o.csv"
    f.write_text("atto_id,tema_primario,tema_secondario,note\n50001,inventato,,\n", encoding="utf-8")
    monkeypatch.setattr(config, "OVERRIDE_TEMI_CSV", f)
    with pytest.raises(ValueError, match="inventato"):
        ct.leggi_override(TEMI)


# ---------- ordini del giorno della Camera ----------

ATTI_C = {"1532-bis": {"id": "camera_ac_1532-bis", "ramo": "camera", "data_presentazione": date(2023, 11, 8)},
          "2911": {"id": "camera_ac_2911", "ramo": "camera", "data_presentazione": date(2026, 5, 1)},
          "1038-b": {"id": "camera_ac_1038-B", "ramo": "camera", "data_presentazione": None}}


@pytest.mark.parametrize("oggetto, data_voto, atteso", [
    ("Votazione Ordine del giorno 9/1532-BIS/12 – Ordine del giorno n. 9/1532-bis/12 ROSSI", date(2024, 1, 10),
     ("camera_ac_1532-bis", None)),
    ("Ordine del giorno n. 9/2911-A/3", date(2026, 6, 1), ("camera_ac_2911", None)),       # "-A" = testo della commissione
    ("Ordine del giorno n. 9/2911-A/3", date(2026, 4, 1), (None, "numero_odg_atto_successivo_al_voto")),
    ("Ordine del giorno n. 9/1038-B/1", date(2024, 1, 1), (None, "numero_odg_data_non_verificabile")),
    ("Ordine del giorno n. 9/889-R/1", date(2024, 1, 1), (None, "formato_odg_non_riconosciuto")),
    ("Ordine del giorno n. 9/2088-AR/4", date(2024, 1, 1), (None, "formato_odg_non_riconosciuto")),
    ("Ordine del giorno n. 9/T.U.384/2", date(2024, 1, 1), (None, "formato_odg_non_riconosciuto")),
    ("Ordine del giorno n. 9/5/9", date(2024, 1, 1), (None, "numero_odg_atto_non_caricato")),
    ("Ordini del giorno 9/1532-bis/1 e 9/2911/2", date(2026, 6, 1), (None, "formato_odg_non_riconosciuto")),
    ("Mozione 1-00039", date(2024, 1, 1), (None, None)),
])
def test_atto_da_odg(oggetto, data_voto, atteso):
    assert ct.atto_da_odg(oggetto, data_voto, ATTI_C) == atteso


# ---------- DB di prova: idempotenza ----------

def _db_prova(path):
    con = db.connect(path)
    db.init_db(con)
    con.execute("INSERT INTO atto (id, ramo, tipo, numero, titolo, data_presentazione, id_ddl_senato, descrittori, fonte_uri) VALUES "
                "('senato_ddl_1', 'senato', 'ddl', 'S.1', 'Disposizioni sui vaccini', '2023-01-01', '50001', 'VACCINAZIONI', 'u1'),"
                "('camera_ac_7', 'camera', 'ddl', '7', 'Disposizioni sui vaccini', '2022-12-01', '50001', NULL, 'u2'),"
                "('senato_ddl_2', 'senato', 'ddl', 'S.2', 'Codice penale', '2023-01-01', '50002', NULL, 'u3'),"
                "('senato_ddl_3', 'senato', 'ddl', 'S.3', 'Senza commissione', '2023-01-01', '50003', NULL, 'u4')")
    con.execute("INSERT INTO atto_commissione (atto_id, commissione_uri, commissione_nome, tipo) VALUES "
                "('senato_ddl_1', 'c10', '10ª (Affari sociali, sanità, lavoro pubblico e privato, previdenza sociale)', 'primaria'),"
                "('senato_ddl_2', 'c2', '2ª (Giustizia)', 'primaria')")
    righe = [("v1", "senato", "finale", "Votazione finale", "2023-05-01"), ("v2", "senato", "finale", "Votazione finale", "2023-05-01"),
             ("v3", "camera", "odg", "Ordine del giorno n. 9/7/1", "2023-04-01"), ("v4", "camera", "mozione", "Mozione", "2023-04-01"),
             ("v5", "senato", "verifica_numero_legale", "Verifica", "2023-04-01"), ("v6", "senato", "finale", "Votazione finale", "2023-05-02")]
    con.executemany("INSERT INTO votazione (id, ramo, tipo, oggetto, data, modalita, fonte_uri) VALUES (?, ?, ?, ?, ?, 'nominale', 'u')",
                    righe)
    con.execute("INSERT INTO votazione_atto (votazione_id, atto_uri, atto_id, metodo) VALUES "
                "('v1', 'u1', 'senato_ddl_1', 'fonte'), ('v2', 'u3', 'senato_ddl_2', 'fonte'), ('v6', 'u4', 'senato_ddl_3', 'fonte')")
    con.execute("INSERT INTO classificazione_votazione (votazione_id, tipo, regola, categoria_d39) VALUES "
                "('v2', 'finale', 'r', 'finale_legge')")
    return con


def test_step_temi_idempotente_e_completo(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "REVISIONE_TEMI_CSV", tmp_path / "revisione_temi.csv")
    monkeypatch.setattr(config, "OVERRIDE_TEMI_CSV", tmp_path / "assente.csv")
    con = _db_prova(tmp_path / "t.duckdb")
    ct.esegui(con)
    prima = con.execute("SELECT * FROM votazione_tema ORDER BY 1").fetchall()
    ct.esegui(con)
    assert con.execute("SELECT * FROM votazione_tema ORDER BY 1").fetchall() == prima
    assert con.execute("SELECT count(*) FROM provvedimento_tema").fetchone()[0] == 3
    vt = {r[0]: r[1:] for r in prima}
    assert vt["v2"] == ("giustizia-sicurezza", "ereditato", "50002", None)
    assert vt["v1"] == (None, None, "50001", "provvedimento_in_revisione")
    assert vt["v3"] == (None, None, "50001", "provvedimento_in_revisione")    # odg 9/7/1 -> atto camera_ac_7
    assert vt["v4"] == (None, None, None, "nessun_segnale_ufficiale")
    assert vt["v5"] == (None, None, None, "procedurale")
    assert vt["v6"] == (None, None, "50003", "provvedimento_senza_tema")
    revisione = (tmp_path / "revisione_temi.csv").read_text(encoding="utf-8").splitlines()
    assert len(revisione) == 3 and revisione[0].endswith("tema_scelto")

    # la redazione compila tema_scelto: si conserva; poi l'override chiude la revisione e il tema passa alle votazioni
    (tmp_path / "revisione_temi.csv").write_text("\n".join([revisione[0]] + [r + "sanita" if r.startswith("50001") else r
                                                                             for r in revisione[1:]]) + "\n", encoding="utf-8")
    ct.esegui(con)
    assert "sanita" in next(r for r in (tmp_path / "revisione_temi.csv").read_text(encoding="utf-8").splitlines()
                            if r.startswith("50001")).split(",")[-1]
    (tmp_path / "override.csv").write_text("atto_id,tema_primario,tema_secondario,note\nsenato_ddl_1,sanita,,\n",
                                           encoding="utf-8")
    monkeypatch.setattr(config, "OVERRIDE_TEMI_CSV", tmp_path / "override.csv")
    ct.esegui_override(con)
    vt = dict(con.execute("SELECT votazione_id, tema_id FROM votazione_tema").fetchall())
    assert vt["v1"] == "sanita" and vt["v3"] == "sanita"
    assert con.execute("SELECT metodo_regola, metodo FROM provvedimento_tema WHERE provvedimento_id = '50001'"
                       ).fetchone() == ("teseo_parole_chiave", "override")
    con.close()


# ---------- invarianti sul DB caricato (sola lettura) ----------

@pytest.fixture(scope="module")
def dbreale():
    if not config.DB_PATH.exists():
        pytest.skip("DB non presente")
    c = db.connect(read_only=True)
    try:
        n = c.execute("SELECT count(*) FROM provvedimento_tema").fetchone()[0]
    except Exception:  # noqa: BLE001 - schema senza la tabella: step non eseguito
        n = 0
    if not n:
        c.close()
        pytest.skip("step temi non eseguito")
    yield c
    c.close()


def test_una_riga_per_votazione(dbreale):
    assert dbreale.execute("SELECT (SELECT count(*) FROM votazione), (SELECT count(DISTINCT votazione_id) FROM votazione_tema),"
                           " (SELECT count(*) FROM votazione_tema)").fetchone() == (lambda n: (n, n, n))(
        dbreale.execute("SELECT count(*) FROM votazione").fetchone()[0])


def test_temi_validi_e_null_sempre_con_motivo(dbreale):
    for tabella in ("provvedimento_tema", "votazione_tema"):
        assert not dbreale.execute(f"SELECT count(*) FROM {tabella} WHERE tema_id IS NOT NULL AND tema_id NOT IN "
                                   "(SELECT id FROM tema)").fetchone()[0]
    assert not dbreale.execute("SELECT count(*) FROM votazione_tema WHERE (tema_id IS NULL) = (motivo_nullo IS NULL)"
                               " OR (tema_id IS NULL) <> (metodo IS NULL)").fetchone()[0]
    assert not dbreale.execute("SELECT count(*) FROM provvedimento_tema WHERE stato = 'non_assegnato' AND "
                               "(tema_id IS NOT NULL OR motivo_nullo IS NULL)").fetchone()[0]


def test_votazioni_ereditano_solo_temi_assegnati(dbreale):
    assert not dbreale.execute("""
        SELECT count(*) FROM votazione_tema vt JOIN provvedimento_tema pt ON pt.provvedimento_id = vt.provvedimento_id
        WHERE vt.tema_id IS NOT NULL AND (pt.stato <> 'assegnato' OR pt.tema_id <> vt.tema_id)""").fetchone()[0]


def test_mozioni_risoluzioni_procedurali_senza_tema(dbreale):
    assert not dbreale.execute("""SELECT count(*) FROM votazione_tema vt JOIN votazione v ON v.id = vt.votazione_id
        WHERE vt.tema_id IS NOT NULL AND v.tipo IN ('mozione', 'risoluzione', 'sfiducia', 'procedurale',
        'verifica_numero_legale', 'controprova')""").fetchone()[0]


def test_documenti_doc_ii_e_doc_xxii_d70(tmp_path, monkeypatch):
    # D-70: Doc. II -> istituzioni-riforme (regola di categoria); Doc. XXII senza tema, in revisione_temi.csv
    monkeypatch.setattr(config, "REVISIONE_TEMI_CSV", tmp_path / "revisione_temi.csv")
    monkeypatch.setattr(config, "OVERRIDE_TEMI_CSV", tmp_path / "assente.csv")
    con = _db_prova(tmp_path / "t.duckdb")
    con.execute("INSERT INTO votazione (id, ramo, tipo, oggetto, data, modalita, fonte_uri) VALUES "
                "('d2', 'senato', 'finale', 'Votazione finale', DATE '2023-05-01', 'nominale', 'u'), "
                "('d22', 'camera', 'finale', 'Votazione finale – Istituzione di una Commissione (Doc. XXII, n. 7)', "
                "DATE '2023-05-01', 'nominale', 'https://voto/d22')")
    con.execute("INSERT INTO votazione_documento (votazione_id, documento_id, numero_romano, numero, titolo, metodo, fonte_uri) VALUES "
                "('d2', 'senato_doc_II_1', 'II', '1', 'Proposta di modificazione del Regolamento', 'fonte', 'https://doc/1'), "
                "('d22', 'camera_doc_XXII_7', 'XXII', '7', NULL, 'numero_oggetto', NULL)")
    ct.esegui(con)
    pt = {r[0]: r[1:] for r in con.execute("SELECT provvedimento_id, tema_id, metodo, stato, motivo_nullo FROM provvedimento_tema").fetchall()}
    assert pt["senato_doc_II_1"] == ("istituzioni-riforme", "regola_categoria", "assegnato", None)
    assert pt["camera_doc_XXII_7"] == (None, None, "non_assegnato", ct.MOTIVO_DOC_XXII)
    vt = {r[0]: r[1:] for r in con.execute("SELECT votazione_id, tema_id, provvedimento_id FROM votazione_tema").fetchall()}
    assert vt["d2"] == ("istituzioni-riforme", "senato_doc_II_1") and vt["d22"] == (None, "camera_doc_XXII_7")
    revisione = (tmp_path / "revisione_temi.csv").read_text(encoding="utf-8")
    assert "camera_doc_XXII_7" in revisione and "https://voto/d22" in revisione and "senato_doc_II_1" not in revisione
    con.close()
