"""Atti, firme, navetta e collegamenti votazione -> atto (T2.1), su dati costruiti a mano e DB temporaneo."""

from datetime import date

import pytest

import checks
import config
import db
import extract_atti
import transform_atti as ta

S = "http://dati.senato.it/ddl/"
C = "http://dati.camera.it/ocd/attocamera.rdf/ac19_"
NAT = "http://dati.camera.it/ocd/natura.rdf/"


def _fase(n, fase, ramo, data, id_ddl="1", natura="ordinaria", **extra):
    return {"ddl": f"{S}{n}", "idDdl": id_ddl, "fase": fase, "ramo": ramo, "natura": natura,
            "titolo": f"Titolo {fase}", "dataPresentazione": data, **extra}


# S.13 -> C.715 -> S.13-B -> C.715-B (riforma costituzionale, DATA_NOTES)
FASI_RAW = [
    _fase(10, "S.13", "S", "2022-10-13", natura="costituzionale", numeroLegge="1", dataLegge="2023-09-26"),
    _fase(11, "C.715", "C", "2022-12-13", natura="costituzionale", numeroLegge="1", dataLegge="2023-09-26"),
    _fase(12, "S.13-B", "S", "2023-04-04", natura="costituzionale"),
    _fase(13, "C.715-B", "C", "2023-05-18", natura="costituzionale"),
    _fase(20, "C.643-BIS", "C", "2023-01-10", id_ddl="2", natura="di conversione di decreto-legge"),
    _fase(30, "S.99", "S", "2023-02-01", id_ddl="3"),
]


def _camera_raw():
    atti = [
        {"atto": f"{C}715", "numero": "715", "data": "20221213", "titolo": " Modifica &lt;em&gt;bis&lt;/em&gt; (715) ",
         "natura": f"{NAT}disegno_legge_costituzionale", "iniziativa": "Governo"},
        {"atto": f"{C}715-B", "numero": "715-B", "data": "20230518", "titolo": "T", "natura": f"{NAT}disegno_legge_costituzionale",
         "iniziativa": "Governo"},
        {"atto": f"{C}643-bis", "numero": "643-bis", "data": "20230110", "titolo": "Conversione",
         "natura": f"{NAT}disegno_legge_ordinario", "iniziativa": "Mista (Governo, Parlamentare)"},
        {"atto": f"{C}900", "numero": "900", "data": "20230301", "titolo": "Solo Camera",
         "natura": f"{NAT}proposta_legge_ordinaria", "iniziativa": "Parlamentare"},
    ]
    stati = [
        {"atto": f"{C}900", "stato": "si1", "stato_titolo": "Da assegnare", "stato_data": "20230301"},
        {"atto": f"{C}900", "stato": "si2", "stato_titolo": "Assegnato", "stato_data": "20230401"},
        {"atto": f"{C}715", "stato": "si3", "stato_titolo": "A", "stato_data": "20230101"},
        {"atto": f"{C}715", "stato": "si4", "stato_titolo": "B", "stato_data": "20230101"},
    ]
    firm = [
        {"atto": f"{C}900", "ruolo": "http://dati.camera.it/ocd/altro_firmatario", "firmatario": "dep/d1_19"},
        {"atto": f"{C}900", "ruolo": "http://dati.camera.it/ocd/primo_firmatario", "firmatario": "dep/d1_19"},
        {"atto": f"{C}900", "ruolo": "http://dati.camera.it/ocd/altro_firmatario", "firmatario": "dep/d2_19"},
        {"atto": f"{C}900", "ruolo": "http://dati.camera.it/ocd/altro_firmatario", "firmatario": "dep/d999_19"},
        {"atto": f"{C}715", "ruolo": "http://dati.camera.it/ocd/primo_firmatario", "firmatario": "nodeID://b1"},
    ]
    return {"atti.rq": atti + atti[:1], "atti_firmatari.rq": firm, "atti_stati.rq": stati}


def _senato_raw():
    return {
        "ddl": FASI_RAW,
        "firmatari": [
            {"ddl": f"{S}30", "tipo": "Parlamentare", "senatore": "sen/1", "primo": "1", "dataAggiunta": "2023-02-01"},
            {"ddl": f"{S}30", "tipo": "Parlamentare", "senatore": "sen/2", "primo": "0", "dataAggiunta": "2023-02-01",
             "dataRitiro": "2023-03-01"},
            {"ddl": f"{S}10", "tipo": "Governativa", "presentatore": "Governo"},
        ],
        "teseo": [{"ddl": f"{S}30", "etichetta": "SCUOLA"}, {"ddl": f"{S}30", "etichetta": "ARTE"}],
        "assegnazioni": [
            {"ddl": f"{S}30", "organo": "comm/7", "etichetta": "7&ordf; (Cultura)", "tipoCommissione": "primaria",
             "sede": "referente", "dataAssegnazione": "2023-02-10"},
            {"ddl": f"{S}30", "organo": "comm/5", "etichetta": "5&ordf; (Bilancio)", "tipoCommissione": "consultiva",
             "dataAssegnazione": "2023-02-10"},
            {"ddl": f"{S}11", "organo": "comm/1", "tipoCommissione": "primaria"},  # fase della Camera: ignorata
        ],
        "votazioni_atti": [
            {"votazione": "sv/1", "atto": f"{S}30", "classe": "http://dati.senato.it/osr/Ddl"},
            {"votazione": "sv/2", "atto": "http://dati.senato.it/documento/9", "classe": "http://dati.senato.it/osr/Documento"},
            {"votazione": "sv/3", "atto": f"{S}11", "classe": "http://dati.senato.it/osr/Ddl"},
            {"votazione": "sv/non-caricata", "atto": f"{S}30", "classe": "http://dati.senato.it/osr/Ddl"},
        ],
    }


# ---------- funzioni pure ----------

D = date(2024, 6, 1)  # data delle votazioni di prova

def _num(*numeri):
    return {n: f"camera_ac_{n}" for n in numeri}


def test_pulisci_titolo_toglie_entita_doppie_e_tag():
    assert ta.pulisci_titolo(" Modifica &lt;em&gt;bis&lt;/em&gt; dell&amp;rsquo;art.  1 ") == "Modifica bis dell’art. 1"


def test_trimestri_coprono_gli_anni_interi():
    t = extract_atti.trimestri(date(2022, 1, 1), date(2022, 12, 31))
    assert t == [(date(2022, 1, 1), date(2022, 3, 31)), (date(2022, 4, 1), date(2022, 6, 30)),
                 (date(2022, 7, 1), date(2022, 9, 30)), (date(2022, 10, 1), date(2022, 12, 31))]


def test_url_normattiva():
    assert ta.url_normattiva("59", date(2026, 4, 27), "ddl") == \
        "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:legge:2026-04-27;59"
    assert "legge.costituzionale:2023-09-26;1" in ta.url_normattiva("1", date(2023, 9, 26), "ddl_costituzionale")
    assert ta.url_normattiva(None, date(2023, 9, 26), "ddl") is None


def test_abbinamento_fasi_camera_esatto_e_maiuscole_annotate():
    fasi = ta.fasi_senato(FASI_RAW)
    ab = ta.abbina_fasi_camera(fasi, _num("715", "715-B", "643-bis", "900"))
    assert ab[f"{S}11"] == ("camera_ac_715", None)
    assert ab[f"{S}13"] == ("camera_ac_715-B", None)
    n, nota = ab[f"{S}20"]
    assert n == "camera_ac_643-bis" and "maiuscole" in nota


def test_numero_camera_diverso_dall_id_dell_uri():
    # testi unificati: dc:identifier "536-891-910-B", URI ac19_536-B (DATA_NOTES)
    ids = ta.id_per_numero_camera([{"atto": f"{C}536-B", "numero": "536-891-910-B"}])
    fasi = ta.fasi_senato([_fase(40, "C.536-891-910-B", "C", "2024-01-01", id_ddl="4")])
    assert ta.abbina_fasi_camera(fasi, ids) == {f"{S}40": ("camera_ac_536-B", None)}


def test_navetta_lettura_successiva_nell_altro_ramo_poi_precedente():
    fasi = ta.fasi_senato(FASI_RAW)
    nav = ta.navetta(fasi, ta.abbina_fasi_camera(fasi, _num("715", "715-B")))
    assert nav["senato_ddl_10"]["atto_collegato_id"] == "camera_ac_715"
    assert nav["camera_ac_715"]["atto_collegato_id"] == "senato_ddl_12"
    assert nav["senato_ddl_12"]["atto_collegato_id"] == "camera_ac_715-B"
    assert nav["camera_ac_715-B"]["atto_collegato_id"] == "senato_ddl_12"  # ultima lettura: la precedente
    assert nav["senato_ddl_30"]["atto_collegato_id"] is None  # solo Senato
    assert {nav[k]["id_ddl_senato"] for k in ("senato_ddl_10", "camera_ac_715", "camera_ac_715-B")} == {"1"}


def test_navetta_lettura_camera_non_caricata_resta_null_con_nota():
    fasi = ta.fasi_senato(FASI_RAW)
    nav = ta.navetta(fasi, ta.abbina_fasi_camera(fasi, _num("715")))  # 715-B non in cache
    assert nav["senato_ddl_12"]["atto_collegato_id"] is None
    assert "C.715-B non tra gli atti caricati" in nav["senato_ddl_12"]["nota"]


def test_normalizza_camera_tipo_legge_stato_iniziativa():
    fasi = ta.fasi_senato(FASI_RAW)
    raw = _camera_raw()
    atti, conflitti = ta.normalizza_camera(raw, fasi, ta.abbina_fasi_camera(fasi, _num("715", "715-B", "643-bis", "900")))
    per_id = {a["id"]: a for a in atti}
    assert len(atti) == 4  # righe duplicate della fonte contate una volta
    a715 = per_id["camera_ac_715"]
    assert a715["tipo"] == "ddl_costituzionale" and a715["titolo"] == "Modifica bis (715)"
    assert a715["legge_numero"] == "1" and a715["legge_data"] == date(2023, 9, 26) and a715["url_normattiva"]
    assert a715["stato"] == "A | B" and (f"{C}715", "stato", ["A", "B"]) in conflitti  # stessa data: tutti gli stati
    assert per_id["camera_ac_643-bis"]["tipo"] == "dl_conversione"  # natura dalla fase del Senato
    assert per_id["camera_ac_643-bis"]["iniziativa"] is None
    assert per_id["camera_ac_643-bis"]["iniziativa_fonte"] == "Mista (Governo, Parlamentare)"
    assert per_id["camera_ac_900"]["stato"] == "Assegnato" and per_id["camera_ac_900"]["legge_numero"] is None


def test_natura_non_mappata_ferma_il_caricamento():
    raw = _camera_raw()
    raw["atti.rq"][0] = {**raw["atti.rq"][0], "atto": f"{C}1", "numero": "1", "natura": f"{NAT}sconosciuta"}
    with pytest.raises(ta.ValoreNonMappatoError):
        ta.normalizza_camera(raw, {}, {})


def test_normalizza_senato_solo_fasi_s_con_teseo_e_iniziativa():
    fasi = ta.fasi_senato(FASI_RAW)
    atti = {a["id"]: a for a in ta.normalizza_senato(_senato_raw(), fasi)}
    assert set(atti) == {"senato_ddl_10", "senato_ddl_12", "senato_ddl_30"}
    assert atti["senato_ddl_30"]["descrittori"] == "ARTE; SCUOLA" and atti["senato_ddl_30"]["iniziativa"] == "parlamentare"
    assert atti["senato_ddl_10"]["iniziativa"] == "governo" and atti["senato_ddl_10"]["tipo"] == "ddl_costituzionale"
    assert atti["senato_ddl_12"]["iniziativa"] is None  # nessuna iniziativa nella fonte


def test_firme_primo_prevale_e_sconosciuti_esclusi():
    firme, sc = ta.firme_camera(_camera_raw(), {"dep/d1_19": "p1", "dep/d2_19": "p2"})
    assert {(f["persona_id"], f["tipo"]) for f in firme} == {("p1", "primo_firmatario"), ("p2", "cofirmatario")}
    assert sc == {"dep/d999_19"}
    fs, sc_s = ta.firme_senato(_senato_raw(), {"sen/1": "s1"}, {"senato_ddl_30"})
    assert [(f["persona_id"], f["tipo"]) for f in fs] == [("s1", "primo_firmatario")] and sc_s == {"sen/2"}


def test_collegamenti_solo_riferimenti_ufficiali_con_motivo():
    votazioni = [("cv1", "camera", "cu1", [f"{C}900"], "x", D),
                 ("cv2", "camera", "cu2", ["http://dati.camera.it/ocd/aic.rdf/aic1_1_19"], "Votazione – DDL 900 - ODG", D),
                 ("cv3", "camera", "cu3", [f"{C}5000"], "x", D), ("cv4", "camera", "cu4", None, "Votazione finale – Mozione", D),
                 ("sv1", "senato", "sv/1", None, "x", D), ("sv2", "senato", "sv/2", None, "x", D), ("sv3", "senato", "sv/3", None, "x", D)]
    atti = [{"id": "camera_ac_900", "ramo": "camera", "numero": "900", "fonte_uri": f"{C}900", "data_presentazione": D},
            {"id": "senato_ddl_30", "ramo": "senato", "numero": "S.99", "fonte_uri": f"{S}30", "data_presentazione": D}]
    legami = {l["votazione_id"]: l for l in ta.collegamenti(votazioni, _senato_raw(), atti)}
    assert legami["cv1"]["atto_id"] == "camera_ac_900" and legami["cv1"]["motivo_non_collegato"] is None
    assert legami["cv2"]["motivo_non_collegato"] == "atto_indirizzo_controllo"
    assert legami["cv3"]["motivo_non_collegato"] == "atto_non_caricato"
    assert "cv4" not in legami
    assert legami["sv1"]["atto_id"] == "senato_ddl_30"
    assert legami["sv2"]["motivo_non_collegato"] == "documento_senato"
    assert legami["sv3"]["motivo_non_collegato"] == "atto_non_caricato"  # fase C. pubblicata dal Senato
    assert {l["metodo"] for l in legami.values()} == {"fonte"}  # cv2 ha un riferimento ufficiale: niente numero dall'oggetto


def test_numero_dall_oggetto_solo_senza_riferimenti_e_marcato_incerto():
    atti = [{"id": "camera_ac_1632", "ramo": "camera", "numero": "1632", "fonte_uri": f"{C}1632", "data_presentazione": D},
            {"id": "camera_ac_30", "ramo": "camera", "numero": "30", "fonte_uri": f"{C}30", "data_presentazione": D},
            {"id": "senato_ddl_7", "ramo": "senato", "numero": "S.1184-bis-B", "fonte_uri": f"{S}7", "data_presentazione": D}]
    votazioni = [("c1", "camera", "u1", None, "Votazione finale – DDL 1632-A - VOTO FINALE", D),
                 ("c2", "camera", "u2", None, "Votazione finale – PDL 30-A E ABB - VOTO FINALE", D),
                 ("c3", "camera", "u3", None, "Votazione – DDL 1632 e PDL 30", D),  # due numeri: nessun collegamento
                 ("c4", "camera", "u4", None, "Votazione finale – DDL 9999 - VOTO FINALE", D),  # atto non caricato
                 ("s1", "senato", "sv/x", None, "Disegno di legge n. 1184-bis-B. Votazione finale", D)]
    legami = {l["votazione_id"]: l for l in ta.collegamenti(votazioni, {"votazioni_atti": []}, atti)}
    assert legami["c1"]["atto_id"] == "camera_ac_1632" and legami["c2"]["atto_id"] == "camera_ac_30"
    assert legami["s1"]["atto_id"] == "senato_ddl_7"
    assert "c3" not in legami and "c4" not in legami
    assert {(l["metodo"], l["nota"].startswith("incerto")) for l in legami.values()} == {("numero_oggetto", True)}


def test_numero_oggetto_controllo_di_coerenza_d57():
    # D-57 (a): stesso ramo e votazione non precedente alla presentazione dell'atto, altrimenti nessun collegamento
    atti = [{"id": "camera_ac_1632", "ramo": "camera", "numero": "1632", "fonte_uri": f"{C}1632",
             "data_presentazione": date(2024, 1, 10)},
            {"id": "camera_ac_31", "ramo": "camera", "numero": "31", "fonte_uri": f"{C}31", "data_presentazione": None}]
    votazioni = [("c1", "camera", "u1", None, "Votazione finale – DDL 1632-A", date(2024, 1, 9)),
                 ("c2", "camera", "u2", None, "Votazione finale – DDL 1632-A", date(2024, 1, 10)),
                 ("c3", "camera", "u3", None, "Votazione finale – PDL 31", date(2024, 1, 10))]
    legami = {l["votazione_id"]: l for l in ta.collegamenti(votazioni, {"votazioni_atti": []}, atti)}
    assert legami["c1"]["atto_id"] is None and legami["c1"]["motivo_non_collegato"] == "numero_oggetto_atto_successivo_al_voto"
    assert legami["c2"]["atto_id"] == "camera_ac_1632" and legami["c2"]["motivo_non_collegato"] is None
    assert legami["c3"]["atto_id"] is None and legami["c3"]["motivo_non_collegato"] == "numero_oggetto_data_non_verificabile"
    assert ta.incoerenza_numero_oggetto("senato", date(2024, 1, 10), atti[0]) == "numero_oggetto_altro_ramo"


@pytest.mark.parametrize("ramo, oggetto, numeri", [
    # D-69: formati delle fiducie senza riferimento all'atto
    ("camera", "Votazione – Votazione Fiducia A.C. 2911-A", {"2911"}),
    ("camera", "Votazione – DDL.n. 2920-A", {"2920"}),
    ("camera", "Votazione – Pdl art.1 C.2822-B Votaz. questione di fiducia", {"2822-B"}),
    ("camera", "Votazione – Pdl C. 2822-B art.3 Votaz. di fiducia", {"2822-B"}),
    ("senato", "Ddl n.345. Votazione questione di fiducia", {"345"}),
    ("senato", "Questione di fiducia art. 1 A.S 442", {"442"}),
    ("senato", "DDL. n. 1561. Votazione questione di fiducia", {"1561"}),
    ("senato", "DDL  n. 1944. Votazione questione di fiducia", {"1944"}),
    ("senato", "Disegno di Legge n.2047. Votazione questione di fiducia", {"2047"}),
    # nessun numero di atto: comma, articolo, emendamento
    ("camera", "Votazione – Emendamento 1.3, art. 1, c. 2", set()),
    ("senato", "Em. 3.100, art. 3, c. 5", set()),
])
def test_numeri_oggetto_formati_d69(ramo, oggetto, numeri):
    assert ta.numeri_oggetto(ramo, oggetto) == numeri


def test_numero_oggetto_formati_d69_con_controllo_di_coerenza():
    atti = [{"id": "camera_ac_2911", "ramo": "camera", "numero": "2911", "fonte_uri": f"{C}2911", "data_presentazione": D},
            {"id": "senato_ddl_8", "ramo": "senato", "numero": "S.442", "fonte_uri": f"{S}8",
             "data_presentazione": date(2030, 1, 1)}]
    votazioni = [("c1", "camera", "u1", None, "Votazione – Votazione Fiducia A.C. 2911-A", D),
                 ("s1", "senato", "sv/x", None, "Questione di fiducia art. 1 A.S 442", D)]
    legami = {l["votazione_id"]: l for l in ta.collegamenti(votazioni, {"votazioni_atti": []}, atti)}
    assert legami["c1"]["atto_id"] == "camera_ac_2911" and legami["c1"]["metodo"] == "numero_oggetto"
    assert legami["s1"]["atto_id"] is None and legami["s1"]["motivo_non_collegato"] == "numero_oggetto_atto_successivo_al_voto"


def test_votazioni_openpolis_decisione_documentata():
    # D-27, D-44, D-61: senza riferimenti nella fonte, l'atto di config.ATTO_VOTAZIONI_OPENPOLIS
    vid = "camera_2024_0396_fiducia_c2164"
    atti = [{"id": "camera_ac_2164", "ramo": "camera", "numero": "2164", "fonte_uri": f"{C}2164", "data_presentazione": D}]
    votazioni = [(vid, "camera", "u", None, "Votazione questione di fiducia – S. 1272. - \"Conversione\"", D)]
    legami = ta.collegamenti(votazioni, {"votazioni_atti": []}, atti)
    assert [(l["atto_id"], l["metodo"]) for l in legami] == [("camera_ac_2164", "decisione_documentata")]


def test_tipo_camera_con_provenienza():
    fasi = ta.fasi_senato(FASI_RAW)
    atti, _ = ta.normalizza_camera(_camera_raw(), fasi, ta.abbina_fasi_camera(fasi, _num("715", "643-bis", "900")))
    per_id = {a["id"]: a for a in atti}
    assert per_id["camera_ac_643-bis"]["tipo_fonte_uri"] == f"{S}20"  # natura dalla fase del Senato
    assert per_id["camera_ac_900"]["tipo_fonte_uri"] == f"{C}900"  # nessuna fase: natura della Camera


def test_camera_solo_dalla_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    with pytest.raises(extract_atti.CacheMancanteError):
        extract_atti.camera_da_cache(date(2023, 1, 1), date(2023, 1, 31))


# ---------- assegnazioni della Camera (D-58 punto 2, D-134) ----------

O = "http://dati.camera.it/ocd/organo.rdf/o19_"
A = "http://dati.camera.it/ocd/assegnazione.rdf/a19_"
ASSEGNAZIONI_CAMERA = {
    "assegnazioni": [
        # commissioni riunite: una riga per organo
        {"atto": f"{C}900", "assegnazione": f"{A}1", "organo": f"{O}3508", "sede": "Referente", "dataAssegnazione": "20230315",
         "etichetta": "Assegnato  alle Commissioni riunite IX Trasporti e VIII Ambiente in sede Referente il 15 marzo 2023"},
        {"atto": f"{C}900", "assegnazione": f"{A}1", "organo": f"{O}3509", "sede": "Referente", "dataAssegnazione": "20230315",
         "etichetta": "Assegnato  alle Commissioni riunite IX Trasporti e VIII Ambiente in sede Referente il 15 marzo 2023"},
        # stesso atto e organo in due assegnazioni: vale la più recente
        {"atto": f"{C}715", "assegnazione": f"{A}2", "organo": f"{O}3501", "sede": "Referente", "dataAssegnazione": "20221220"},
        {"atto": f"{C}715", "assegnazione": f"{A}3", "organo": f"{O}3501", "sede": "Referente", "dataAssegnazione": "20230105"},
        # organo senza denominazione: nome NULL, mai inventato
        {"atto": f"{C}643-bis", "assegnazione": f"{A}4", "organo": f"{O}9999", "sede": "Referente", "dataAssegnazione": "20230111"},
        # atto non caricato: ignorato
        {"atto": f"{C}5", "assegnazione": f"{A}5", "organo": f"{O}3505", "sede": "Referente", "dataAssegnazione": "20221013"},
    ],
    "organi": [{"organo": f"{O}3508", "nome": "VIII COMMISSIONE (AMBIENTE, TERRITORIO E LAVORI PUBBLICI)"},
               {"organo": f"{O}3509", "nome": "IX COMMISSIONE (TRASPORTI, POSTE E TELECOMUNICAZIONI)"},
               {"organo": f"{O}3501", "nome": "I COMMISSIONE (AFFARI COSTITUZIONALI)"},
               {"organo": f"{O}3510", "nome": "X COMMISSIONE (ATTIVITA'  PRODUTTIVE)"}],
    "pagine_mancanti": 0,
}


def test_commissioni_camera_una_riga_per_organo_con_fonte():
    righe = ta.commissioni_camera(ASSEGNAZIONI_CAMERA, {"camera_ac_900", "camera_ac_715", "camera_ac_643-bis"})
    per = {(r["atto_id"], r["commissione_uri"]): r for r in righe}
    assert set(per) == {("camera_ac_900", f"{O}3508"), ("camera_ac_900", f"{O}3509"), ("camera_ac_715", f"{O}3501"),
                        ("camera_ac_643-bis", f"{O}9999")}
    r = per[("camera_ac_900", f"{O}3509")]
    assert r == {"atto_id": "camera_ac_900", "commissione_uri": f"{O}3509",
                 "commissione_nome": "IX COMMISSIONE (TRASPORTI, POSTE E TELECOMUNICAZIONI)", "tipo": "non_indicato",
                 "sede": "referente", "data_assegnazione": date(2023, 3, 15), "fonte_id": "camera_sparql", "fonte_uri": f"{A}1"}
    assert per[("camera_ac_715", f"{O}3501")]["fonte_uri"] == f"{A}3"  # la più recente
    assert per[("camera_ac_643-bis", f"{O}9999")]["commissione_nome"] is None
    assert all(r["tipo"] != "primaria" for r in righe)  # classify_temi legge solo 'primaria' (Senato): nessun effetto sui temi


def test_commissioni_camera_spazi_del_nome_normalizzati():
    raw = {"assegnazioni": [{"atto": f"{C}900", "assegnazione": f"{A}9", "organo": f"{O}3510", "sede": "Referente"}],
           "organi": ASSEGNAZIONI_CAMERA["organi"]}
    (r,) = ta.commissioni_camera(raw, {"camera_ac_900"})
    assert r["commissione_nome"] == "X COMMISSIONE (ATTIVITA' PRODUTTIVE)" and r["data_assegnazione"] is None


def test_commissioni_camera_senza_dati_nessuna_riga():
    assert ta.commissioni_camera({}, {"camera_ac_900"}) == []


def test_assegnazioni_camera_tutto_o_niente_dalla_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    r = extract_atti.camera_assegnazioni_da_cache(date(2023, 1, 1), date(2023, 2, 28))
    assert r == {"assegnazioni": [], "organi": [], "pagine_mancanti": 3}  # gennaio, febbraio, denominazioni


def test_assegnazioni_camera_dalla_cache_completa(monkeypatch, tmp_path):
    import json
    import sparql_client
    from extract_votazioni import leggi_query
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)

    def scrivi(q, righe):
        path = sparql_client.cache_path("camera", sparql_client._normalize(q))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"results": {"bindings": [{k: {"value": v} for k, v in x.items()} for x in righe]}}))

    q = leggi_query("camera", "atti_assegnazioni.rq").replace("{da}", "20230101").replace("{a}", "20230131")
    scrivi(q.replace("{limit}", "5000").replace("{offset}", "0"), ASSEGNAZIONI_CAMERA["assegnazioni"][:2])
    scrivi(leggi_query("camera", "commissioni_denominazioni.rq"), ASSEGNAZIONI_CAMERA["organi"])
    r = extract_atti.camera_assegnazioni_da_cache(date(2023, 1, 1), date(2023, 1, 31))
    assert r["pagine_mancanti"] == 0 and len(r["assegnazioni"]) == 2 and len(r["organi"]) == 4


# ---------- caricamento e controlli su DB temporaneo ----------

@pytest.fixture
def con(tmp_path):
    c = db.connect(tmp_path / "test.duckdb")
    db.init_db(c)
    c.executemany("INSERT INTO persona (id, nome, cognome, uri_camera, uri_senato) VALUES (?, 'T', ?, ?, ?)",
                  [("p1", "Uno", "dep/d1_19", None), ("p2", "Due", "dep/d2_19", None), ("s1", "Tre", None, "sen/1")])
    for vid, ramo, uri, atti, tipo_fonte, finale, ogg in [
        ("cv1", "camera", "cu1", [f"{C}900"], "Finale atto Camera", True, "Votazione finale"),
        ("cv2", "camera", "cu2", None, "Finale atto Camera", False, "Votazione finale Doc."),
        ("sv1", "senato", "sv/1", None, None, None, "Votazione finale"),
    ]:
        c.execute("INSERT INTO votazione (id, ramo, data, oggetto, atti_fonte, tipo, tipo_fonte, finale_fonte, modalita, fonte_uri) "
                  "VALUES (?, ?, DATE '2023-05-01', ?, ?, 'altro', ?, ?, 'nominale', ?)", [vid, ramo, ogg, atti, tipo_fonte, finale, uri])
    c.execute("INSERT INTO voto (votazione_id, persona_id, espressione, stato_gruppo) VALUES ('cv1', 'p1', 'favorevole', "
              "'nessun_gruppo_registrato')")
    yield c
    c.close()


def test_esegui_idempotente_e_coerente(con):
    for _ in range(2):
        r = ta.esegui(con, _camera_raw(), _senato_raw())
    assert con.execute("SELECT count(*) FROM atto").fetchone()[0] == 7
    assert con.execute("SELECT count(*) FROM firma_atto").fetchone()[0] == 3
    assert con.execute("SELECT count(*) FROM firma_atto f LEFT JOIN persona p ON p.id = f.persona_id "
                       "WHERE p.id IS NULL").fetchone()[0] == 0
    assert con.execute("SELECT count(*) FROM atto WHERE fonte_uri IS NULL").fetchone()[0] == 0
    assert con.execute("SELECT atto_collegato_id FROM atto WHERE id = 'camera_ac_715'").fetchone()[0] == "senato_ddl_12"
    assert con.execute("SELECT count(*) FROM atto_commissione").fetchone()[0] == 2
    assert dict(con.execute("SELECT votazione_id, atto_id FROM votazione_atto").fetchall()) == \
        {"cv1": "camera_ac_900", "sv1": "senato_ddl_30"}
    assert r["firmatari_sconosciuti_camera"] == ["dep/d999_19"]
    assert con.execute("SELECT count(*) FROM votazione WHERE atto_id IS NOT NULL").fetchone()[0] == 0


def test_cda_due_definizioni_camera_e_controlli(con):
    ta.esegui(con, _camera_raw(), _senato_raw())
    righe = {(r, d): (n, k, t) for r, d, n, k, t in checks.finali_con_atto(con)}
    assert righe[("camera", "dc:type Finale atto Camera")] == (2, 1, 1)
    assert righe[("camera", "flag ocd:votazioneFinale")] == (1, 1, 1)
    assert righe[("senato", 'oggetto "votazione finale" (provvisoria)')] == (1, 1, 1)
    checks.controllo_atti(con, "r1")
    checks.controllo_finali_con_atto(con, "r1")
    out = con.execute("SELECT controllo, gravita, oggetto_id FROM controllo_qualita WHERE run_id = 'r1'").fetchall()
    assert out == [("finali_con_atto", "warning", "camera: dc:type Finale atto Camera")]
    con.execute("INSERT INTO votazione_atto VALUES ('nessuna', 'u', NULL, 'atto_non_caricato', 'fonte', NULL)")
    checks.controllo_atti(con, "r2")
    assert con.execute("SELECT controllo, gravita FROM controllo_qualita WHERE run_id = 'r2'").fetchall() == \
        [("votazione_atto_orfani", "bloccante")]


def test_documenti_votazioni_d70():
    # Senato: osr:Documento collegato dalla fonte; Camera: numero nell'oggetto (il prefisso troncato "Doc. XXI –" non conta)
    legami = [{"votazione_id": "s1", "atto_uri": "http://dati.senato.it/documento/1", "motivo_non_collegato": "documento_senato"}]
    docs = [{"d": "http://dati.senato.it/documento/1", "numeroRomano": "IV-ter", "numeroDoc": "6", "tipoDoc": "T",
             "titolo": "Richiesta di deliberazione"}]
    votazioni = [("c1", "camera", "u", None, "Votazione finale – Istituzione di una Commissione (DOC. XXII, N. 7)", D),
                 ("c2", "camera", "u", None, "Votazione – DOC IV-TER, N 15-A", D),
                 ("c3", "camera", "u", None, "Votazione Doc. XXI – Emendamento 3.4", D),
                 ("s1", "senato", "u", None, "Votazione finale", D)]
    out = {(d["votazione_id"], d["documento_id"]): d for d in ta.documenti_votazioni(votazioni, legami, docs)}
    assert set(out) == {("c1", "camera_doc_XXII_7"), ("c2", "camera_doc_IV-ter_15"), ("s1", "senato_doc_IV-ter_6")}
    assert out[("s1", "senato_doc_IV-ter_6")]["metodo"] == "fonte" and out[("s1", "senato_doc_IV-ter_6")]["titolo"]
    assert out[("c1", "camera_doc_XXII_7")]["metodo"] == "numero_oggetto" and out[("c1", "camera_doc_XXII_7")]["titolo"] is None


def test_esegui_carica_le_assegnazioni_della_camera_senza_toccare_le_primarie(con):
    for _ in range(2):
        r = ta.esegui(con, _camera_raw() | ASSEGNAZIONI_CAMERA, _senato_raw())
    assert r["assegnazioni_camera"] == 4
    assert con.execute("SELECT count(*) FROM atto_commissione WHERE fonte_id = 'camera_sparql'").fetchone()[0] == 4
    assert con.execute("SELECT count(*) FROM atto_commissione WHERE tipo = 'primaria'").fetchone()[0] == 1  # solo Senato
    assert con.execute("SELECT count(*) FROM atto_commissione WHERE fonte_uri IS NULL").fetchone()[0] == 0
