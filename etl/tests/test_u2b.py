"""U2b (D-100, decisioni della redazione del 07/11/2026): formula «Votazione finale» del testo breve, nomi con «d'» minuscola
nel titolo breve, percorsi dei membri dei gruppi in tre blocchi, catalogo e posizioni dei gruppi su tutte le votazioni.
Casi costruiti a mano e invarianti sull'export reale (saltati se manca)."""

import json
import re
from datetime import date, timedelta

import pytest

import config
import db
import export_sito
import testo_breve as tb
from tipografia import titolo_tipografico


# ---------- testo breve: formula intera ----------

FINALI = [
    "Votazione finale – DDL 3118 - VOTO FINALE",
    "Votazione finale – DDL 2628-A E ABB - VOTO FINALE",
    "Votazione finale – PDL 2822-B - VOTO FINALE",
    "Votazione finale – DOC VIII N 7 - VOTO FINALE",
    "Votazione finale – TU DDL 1168 E ABB-A - VOTO FINALE",
    "Votazione finale – TU PDL 2360 E ABB-A - VOTO FINALE",
    # varianti della fonte viste nel ricontrollo completo della Camera del 21/11/2026
    "Votazione finale – PDL COST 976-B - VOTO FINALE",
    "Votazione finale – DDL COST 2564-A E ABB - VOTO FINALE",
    "Votazione finale – DOC II, N 11 - VOTO FINALE",
    "Votazione finale – TU PDL 1928 E ABB-A/R - VOTO FINALE",
]


@pytest.mark.parametrize("oggetto", FINALI)
def test_voto_finale_ripetuto(oggetto):
    assert tb.accorcia(oggetto) == ("Votazione finale", ["voto_finale_ripetuto"])


@pytest.mark.parametrize("oggetto", FINALI + ["Votazione finale – DDL 3118 - VOTO FINALE di prova",
                                              "Votazione finale DDL n. 1324 – Disposizioni in materia",
                                              "Votazione finale | Votazione finale PDL n. 1987 – X | PDL 1987-A - VOTO FINALE"])
def test_formula_intera_toglie_solo_la_coda(oggetto):
    """Proprietà: il testo breve è l'oggetto o il suo inizio parola per parola (nessuna parola nuova o spostata)."""
    breve, _ = tb.accorcia(oggetto)
    assert oggetto.split()[:len(breve.split())] == breve.split()
    assert set(breve.split()) <= set(oggetto.split())


def test_formule_intere_documentate():
    for f in config.TESTO_BREVE_FORMULE_INTERE:
        assert f["regex"].startswith("^") and f["regex"].endswith("$") and "(?P<tieni>" in f["regex"]
        assert f["descrizione"]


def test_voto_finale_sui_dati_reali():
    file = sorted((config.SITE_DIR / "votazioni" / "archivio").glob("[0-9]*.json"))
    if not file:
        pytest.skip("export del sito non presente")
    vs = [v for f in file for v in json.loads(f.read_text(encoding="utf-8"))["votazioni"]]
    finali = [v for v in vs if v["oggetto"].endswith(" - VOTO FINALE") and v["oggetto"].startswith("Votazione finale – ")]
    assert finali and all(v["oggetto_breve"] == "Votazione finale" for v in finali)


# ---------- titolo breve: «d'» minuscola ----------

def test_nomi_con_d_minuscola():
    assert "Fratelli d'Italia" in config.TITOLI_NOMI_CON_D_MINUSCOLA
    t = "Mozione di fiducia 1/00002 presentata da FOTI TOMMASO (FRATELLI D'ITALIA) in data 25/10/2022"
    assert titolo_tipografico(t) == "Mozione di fiducia 1/00002 presentata da Foti Tommaso (Fratelli d'Italia) in data 25/10/2022"
    assert titolo_tipografico("CIVICI D'ITALIA - NOI MODERATI") == "Civici d'Italia - Noi Moderati"


def test_cognomi_con_d_restano_maiuscoli():
    assert titolo_tipografico("S. 983. - Senatori D'ELIA ed altri") == "S. 983. - Senatori D'Elia ed altri"
    assert titolo_tipografico("Deputati D'ORSO e altri") == "Deputati D'Orso e altri"
    # solo i nomi interi dell'elenco: «D'Italia» da solo non cambia
    assert titolo_tipografico("UNITA' D'ITALIA") == "Unita' D'Italia"


def test_regola_d_non_aggiunge_parole():
    t = "Mozione presentata da ROSSI MARIO (FRATELLI D'ITALIA)"
    assert len(titolo_tipografico(t).split()) == len(t.split())
    assert titolo_tipografico(t).lower() == t.lower()


# ---------- percorsi dei membri: casi a mano ----------

@pytest.fixture
def con(tmp_path):
    c = db.connect(tmp_path / "u2b.duckdb")
    db.init_db(c)
    c.execute("DELETE FROM periodo_senza_gruppo")
    for gid in ("g1", "g2"):
        c.execute("INSERT INTO gruppo (id, ramo, nome_ufficiale, sigla, data_inizio) VALUES (?, 'camera', ?, ?, '2022-10-18')",
                  [gid, f"Gruppo {gid}", gid.upper()])
    persone = [  # id, cognome, nome, fine del mandato
        ("a", "Zeta", "Anna", None), ("b", "Alfa", "Bruno", None), ("c", "Beta", "Carla", None),
        ("d", "Gamma", "Dario", "2024-03-01"), ("e", "Delta", "Elena", None), ("f", "Epsilon", "Franco", None)]
    for pid, cog, nom, fine in persone:
        c.execute("INSERT INTO persona (id, nome, cognome) VALUES (?, ?, ?)", [pid, nom, cog])
        c.execute("INSERT INTO mandato (id, persona_id, ramo, tipo, data_inizio, data_fine) VALUES (?, ?, 'camera', "
                  "'elettivo', DATE '2022-10-13', ?)", [f"m{pid}", pid, fine])
    ad = [
        ("a", "g1", "2022-10-18", "2023-05-01"), ("a", "g1", "2023-05-02", None),   # periodi contigui: dall'inizio
        ("b", "g1", "2022-10-18", None),                                            # dall'inizio
        ("c", "g2", "2022-10-18", "2024-01-10"), ("c", "g1", "2024-01-10", None),  # entrata dopo, da g2
        ("d", "g1", "2022-10-18", "2024-03-01"),                                    # mandato cessato
        ("e", "g1", "2022-10-18", "2023-06-30"), ("e", "g2", "2023-07-01", None),  # uscita verso g2 (giorno dopo)
        ("f", "g1", "2022-10-18", "2023-02-01"), ("f", "g2", "2023-03-15", None),  # uscita, nuova adesione dopo: solo data
    ]
    for pid, gid, ini, fine in ad:
        c.execute("INSERT INTO adesione_gruppo (persona_id, gruppo_id, data_inizio, data_fine, fonte_uri) "
                  "VALUES (?, ?, ?, ?, 'test://a')", [pid, gid, ini, fine])
    yield c
    c.close()


def test_percorsi_tre_blocchi(con):
    g = {"id": "g1", "ramo": "camera", "data_inizio": date(2022, 10, 18)}
    oggi = date(2025, 1, 1)
    membri = export_sito.membri_alla_data(con, "camera", oggi)["gruppi"]["g1"]
    p = {x["persona_id"]: x for x in export_sito.percorsi_membri(con, g, date(2022, 10, 27), membri, oggi)}
    assert p["a"]["blocco"] == "dall_inizio" and p["a"]["data_ingresso"] == date(2022, 10, 18)
    assert p["b"]["blocco"] == "dall_inizio"
    assert p["c"]["blocco"] == "entrato_dopo" and p["c"]["provenienza_gruppo_id"] == "g2"
    assert p["c"]["data_ingresso"] == date(2024, 1, 10)
    assert p["d"]["blocco"] == "uscito" and p["d"]["mandato_cessato_il"] == date(2024, 3, 1)
    assert p["d"]["destinazione_gruppo_id"] is None
    assert p["e"]["blocco"] == "uscito" and p["e"]["destinazione_gruppo_id"] == "g2"
    assert p["e"]["data_uscita"] == date(2023, 6, 30) and p["e"]["mandato_cessato_il"] is None
    # nessuna deduzione: l'adesione a g2 inizia 6 settimane dopo l'uscita
    assert p["f"]["destinazione_gruppo_id"] is None and p["f"]["mandato_cessato_il"] is None
    assert p["f"]["data_uscita"] == date(2023, 2, 1)


def test_percorsi_ordine_alfabetico_nei_blocchi(con):
    g = {"id": "g1", "ramo": "camera", "data_inizio": date(2022, 10, 18)}
    oggi = date(2025, 1, 1)
    membri = export_sito.membri_alla_data(con, "camera", oggi)["gruppi"]["g1"]
    out = export_sito.percorsi_membri(con, g, date(2022, 10, 27), membri, oggi)
    assert [x["persona_id"] for x in out] == ["b", "a", "c", "e", "f", "d"]  # Alfa, Zeta | Beta | Delta, Epsilon, Gamma


def test_gruppo_nato_dopo_dall_inizio_dalla_sua_data(con):
    con.execute("INSERT INTO gruppo (id, ramo, nome_ufficiale, sigla, data_inizio) VALUES ('g3', 'camera', 'G3', 'G3', '2023-11-20')")
    con.execute("INSERT INTO persona (id, nome, cognome) VALUES ('h', 'Ugo', 'Eta')")
    con.execute("INSERT INTO mandato (id, persona_id, ramo, tipo, data_inizio) VALUES ('mh', 'h', 'camera', 'elettivo', '2022-10-13')")
    con.execute("INSERT INTO adesione_gruppo VALUES ('h', 'g3', NULL, '2023-11-20', NULL, NULL, 'test://a')")
    g = {"id": "g3", "ramo": "camera", "data_inizio": date(2023, 11, 20)}
    out = export_sito.percorsi_membri(con, g, date(2022, 10, 27), ["h"], date(2025, 1, 1))
    assert out[0]["blocco"] == "dall_inizio"


def test_periodi_continui():
    ads = [{"data_inizio": date(2022, 1, 1), "data_fine": date(2022, 2, 1), "fonte_uri": "x"},
           {"data_inizio": date(2022, 2, 2), "data_fine": None, "fonte_uri": "y"}]
    assert export_sito._periodi_continui(ads) == [{"inizio": date(2022, 1, 1), "fine": None, "fonte_uri": "y"}]


# ---------- export reale ----------

def _sito(rel: str) -> dict:
    path = config.SITE_DIR / rel
    if not path.exists():
        pytest.skip("export del sito non presente")
    return json.loads(path.read_text(encoding="utf-8"))


def _gruppi() -> list[dict]:
    file = sorted((config.SITE_DIR / "gruppi").glob("*.json"))
    if not file:
        pytest.skip("export del sito non presente")
    return [json.loads(f.read_text(encoding="utf-8")) for f in file]


def test_percorsi_reali_coerenti():
    persone = {p["id"]: p for p in _sito("parlamentari/index.json")["parlamentari"]}
    gruppi = {g["id"]: g for g in _gruppi()}
    piega = lambda s: s.casefold()  # noqa: E731
    for g in gruppi.values():
        ps = g["percorsi_membri"]
        assert {p["persona_id"] for p in ps if p["blocco"] != "uscito"} == set(g["membri_oggi"]), g["id"]
        assert len({p["persona_id"] for p in ps}) == len(ps)
        for blocco in ("dall_inizio", "entrato_dopo", "uscito"):
            nomi = [persone[p["persona_id"]] for p in ps if p["blocco"] == blocco]
            chiavi = [export_sito.chiave_alfabetica(x["cognome"], x["nome"], x["id"]) for x in nomi]
            assert chiavi == sorted(chiavi), (g["id"], blocco)
        for p in ps:
            if p["blocco"] == "uscito":
                assert p["data_uscita"] is not None
                assert not (p["destinazione_gruppo_id"] and p["mandato_cessato_il"])
            else:
                assert p["data_uscita"] is None and p["destinazione_gruppo_id"] is None
            for altro in (p["provenienza_gruppo_id"], p["destinazione_gruppo_id"]):
                if altro:
                    assert altro != g["id"] and gruppi[altro]["ramo"] == g["ramo"]


def test_catalogo_e_posizioni_tutte():
    for g in _gruppi():
        f = g["file_posizioni_tutte"]
        assert f, g["id"]
        pos = _sito(f)
        assert pos["gruppo_id"] == g["id"] and pos["ramo"] == g["ramo"]
        assert len(pos["posizioni"]) == pos["n_votazioni_catalogo"]
        assert re.fullmatch(r"[FCADNSM-]*", pos["posizioni"])
        assert g["n_posizioni_tutte"] == sum(1 for c in pos["posizioni"] if c not in "-M")
    for ramo in ("camera", "senato"):
        file = sorted((config.SITE_DIR / "votazioni" / "catalogo").glob(f"{ramo}-*.json"))
        blocchi = [json.loads(x.read_text(encoding="utf-8")) for x in file]
        da = 0
        date_ = []
        for b in blocchi:
            assert b["da_indice"] == da and b["n_blocchi"] == len(blocchi)
            assert all(v["k"] is None or 0 <= v["k"] < len(b["titoli"]) for v in b["votazioni"])
            da += len(b["votazioni"])
            date_ += [v["d"] for v in b["votazioni"]]
        assert date_ == sorted(date_, reverse=True)
        assert all(x.stat().st_size <= config.EXPORT_MAX_BYTE for x in file)


def test_posizioni_tutte_coincidono_con_le_principali():
    codice = export_sito.CODICE_POSIZIONE
    for g in _gruppi():
        pos = _sito(g["file_posizioni_tutte"])
        indice = {}
        for f in pos["file_catalogo"]:
            b = _sito(f)
            for j, v in enumerate(b["votazioni"]):
                indice[v["i"]] = b["da_indice"] + j
        for p in g["posizioni_principali"]:
            c = pos["posizioni"][indice[p["votazione_id"]]]
            assert c == (codice[p["posizione"]] if p["posizione"] else "M"), (g["id"], p["votazione_id"])


# ---------- nomi dei gruppi alla data (Camera: etichette degli incarichi) ----------

def test_nome_da_etichetta():
    f = export_sito.nome_da_etichetta
    assert f("PRESIDENTE del gruppo AZIONE - ITALIA VIVA - RENEW EUROPE, MATTEO RICHETTI (18.10.2022)") == \
        "AZIONE - ITALIA VIVA - RENEW EUROPE"
    assert f("SEGRETARIO del gruppo NOI MODERATI (NOI CON L'ITALIA, CORAGGIO ITALIA, UDC, ITALIA AL CENTRO)-MAIE, "
             "ROSSI MARIO (01.12.2022-05.03.2024)") == "NOI MODERATI (NOI CON L'ITALIA, CORAGGIO ITALIA, UDC, ITALIA AL CENTRO)-MAIE"
    assert f("COMMISSIONE BILANCIO (18.05.2023-28.05.2026)") is None


def test_denominazioni_camera_dagli_incarichi(con):
    righe = [
        {"gruppo": "http://dati.camera.it/ocd/gruppoParlamentare.rdf/g1", "inizio": "20221019", "incarico": "u1",
         "etichetta": "PRESIDENTE del gruppo VECCHIO NOME, ROSSI MARIO (19.10.2022)"},
        {"gruppo": "http://dati.camera.it/ocd/gruppoParlamentare.rdf/g1", "inizio": "20231120", "incarico": "u2",
         "etichetta": "TESORIERE del gruppo NUOVO NOME, BIANCHI ANNA (20.11.2023)"},
    ]
    con.execute("INSERT INTO gruppo (id, ramo, nome_ufficiale, sigla, data_inizio) VALUES ('camera_g1', 'camera', 'NOME DI OGGI', 'NDO', '2022-10-18')")
    d = export_sito.denominazioni_alla_data(con, righe_incarichi=righe)["camera_g1"]
    assert [(x["nome"], x["data_inizio"], x["data_fine"], x["origine"]) for x in d] == [
        ("VECCHIO NOME", date(2022, 10, 18), date(2023, 11, 19), "incarichi"),
        ("NUOVO NOME", date(2023, 11, 20), None, "incarichi"),
        ("NOME DI OGGI", None, None, "attuale")]
    assert d[-1]["sigla"] == "NDO" and d[0]["sigla"] is None
    al = export_sito.denominazione_al
    oggi = date(2026, 10, 22)
    assert al(d, date(2022, 10, 27), oggi)["nome"] == "VECCHIO NOME"
    assert al(d, date(2024, 1, 1), oggi)["nome"] == "NUOVO NOME"
    assert al(d, oggi, oggi)["nome"] == "NOME DI OGGI"


def test_composizione_2022_con_il_nome_alla_data():
    home = _sito("home.json")
    nomi = {g["gruppo_id"]: g for c in home["composizione_2022"] for g in c["gruppi"]}
    assert nomi["camera_gr4135"]["nome"] == "AZIONE - ITALIA VIVA - RENEW EUROPE"
    assert nomi["camera_gr4135"]["sigla"] is None          # nessuna sigla storica nella fonte: non quella di oggi
    assert nomi["camera_gr4152"]["nome"] == "NOI MODERATI"
    assert nomi["senato_gr91"]["nome"] == "Azione-ItaliaViva-RenewEurope"
    oggi = {g["gruppo_id"]: g for c in home["composizione"] for g in c["gruppi"]}
    assert oggi["camera_gr4135"]["nome"] == "AZIONE-POPOLARI EUROPEISTI RIFORMATORI-RENEW EUROPE"


def test_denominazioni_reali_coprono_il_periodo():
    for g in _gruppi():
        ds = g["denominazioni_alla_data"]
        assert ds and any(x["origine"] in ("attuale", "denominazione") and x["data_fine"] is None for x in ds), g["id"]
        datate = [x for x in ds if x["data_inizio"] is not None]
        for a, b in zip(datate, datate[1:]):
            if a["data_fine"] is not None:
                assert b["data_inizio"] == date.fromisoformat(a["data_fine"]) + timedelta(days=1) or \
                    b["data_inizio"] > a["data_fine"], g["id"]
