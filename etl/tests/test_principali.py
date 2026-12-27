"""Votazioni principali (T2.6, D-39): regola, raggruppamento per provvedimento, step su un DB di prova e invarianti sul
DB caricato."""

import re

import pytest

import config
import db
import principali as pr


# ---------- provvedimento ----------

def _v(vid, tipo="finale", ramo="senato", provv=(), metodi=None, uris=(), motivi=(), oggetto="", oggetto_fiducia=None):
    return {"votazione_id": vid, "ramo": ramo, "tipo": tipo, "oggetto": oggetto, "provvedimenti": list(provv),
            "metodi": list(metodi or ["fonte"] * len(provv)), "atto_uris": list(uris), "motivi": list(motivi),
            "oggetto_fiducia": oggetto_fiducia}


def test_fiducia_e_finale_dello_stesso_atto_e_navetta():
    g = pr.raggruppa([_v("s_fid", "fiducia", provv=["52000"], metodi=["numero_oggetto"]), _v("s_fin", provv=["52000"]),
                      _v("c_fin", ramo="camera", provv=["52000"])])
    assert {g[k]["provvedimento_id"] for k in g} == {"52000"}
    assert g["s_fid"]["metodo_collegamento"] == "numero_oggetto" and g["c_fin"]["metodo_collegamento"] == "fonte"


def test_testo_unificato_unisce_i_provvedimenti_con_l_id_minore():
    g = pr.raggruppa([_v("a", provv=["52010", "51990"]), _v("b", ramo="camera", provv=["52010"]), _v("c", provv=["9999"])])
    assert g["a"]["provvedimento_id"] == g["b"]["provvedimento_id"] == "51990"
    assert g["c"]["provvedimento_id"] == "9999"  # confronto numerico, non alfabetico (9999 < 51990 ma resta a sé)


def test_mozioni_dal_riferimento_della_fonte():
    assert pr.id_mozione("camera", ["http://dati.camera.it/ocd/aic.rdf/aic1_00249_19"], "") == "camera_mozione_1-00249"
    assert pr.id_mozione("senato", [], "Mozione n.62, Patuanelli e altri, di sfiducia") == "senato_mozione_62"
    assert pr.id_mozione("senato", [], "Questione di fiducia Governo Meloni") is None
    g = pr.raggruppa([_v("m", "sfiducia", ramo="camera", uris=["http://dati.camera.it/ocd/aic.rdf/aic1_00392_19"],
                         motivi=["atto_indirizzo_controllo"])])
    assert g["m"] == {"provvedimento_id": "camera_mozione_1-00392", "metodo_collegamento": "riferimento_mozione",
                      "motivo_non_collegato": None}


def test_senza_collegamento_certo_nessun_provvedimento():
    g = pr.raggruppa([_v("f", "fiducia", oggetto="DDL. n. 1561. Votazione questione di fiducia"),
                      _v("n", ramo="camera", motivi=["atto_non_caricato"])])
    assert g["f"] == {"provvedimento_id": None, "metodo_collegamento": None,
                      "motivo_non_collegato": "nessun_riferimento_all_atto"}
    assert g["n"]["provvedimento_id"] is None and g["n"]["motivo_non_collegato"] == "atto_non_caricato"


def test_fiducia_iniziale_al_governo_senza_riferimenti():
    # D-69: provvedimento a sé con id dalla votazione; la Camera resta sulla mozione 1-00002
    g = pr.raggruppa([_v("senato_2022_0004_001", "fiducia", oggetto="Votazione Questione di fiducia Governo Meloni",
                         oggetto_fiducia="governo"),
                      _v("camera_2022_0004_001", "fiducia", ramo="camera", oggetto_fiducia="governo",
                         uris=["http://dati.camera.it/ocd/aic.rdf/aic1_00002_19"])])
    assert g["senato_2022_0004_001"]["provvedimento_id"] == "fiducia_senato_2022_0004_001"
    assert g["senato_2022_0004_001"]["metodo_collegamento"] == "votazione_fiducia_governo"
    assert g["camera_2022_0004_001"]["provvedimento_id"] == "camera_mozione_1-00002"
    # una fiducia su un atto senza collegamento non diventa un provvedimento a sé
    assert pr.raggruppa([_v("f", "fiducia", oggetto_fiducia="articolo_unico")])["f"]["provvedimento_id"] is None


# ---------- step su DB di prova ----------

@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "VOTAZIONI_PRINCIPALI_CSV", tmp_path / "votazioni_principali.csv")
    c = db.connect(tmp_path / "t.duckdb")
    db.init_db(c)
    voti = [  # id, ramo, tipo, oggetto, categoria_d39
        ("v_fin", "senato", "finale", "Votazione finale", "finale_legge"),
        ("v_fid", "senato", "fiducia", "DDL n. 10. Votazione questione di fiducia", "fiducia"),
        ("v_cam", "camera", "finale", "Votazione finale", "finale_conversione"),
        ("v_doc", "senato", "finale", "Votazione finale", "finale_senza_atto"),          # osr:Documento: fuori
        ("v_moz", "camera", "finale", "Votazione finale – Mozione n. 1-00089", "finale_senza_atto"),  # nessun atto: fuori
        ("v_nc", "camera", "finale", "Votazione finale DDL n. 0005", "finale_senza_atto"),  # atto non caricato: dentro
        ("v_sfi", "senato", "sfiducia", "Mozione n.62, di sfiducia individuale", "sfiducia"),
        ("v_em", "senato", "emendamento", "Em. 1.1", None),
    ]
    c.executemany("INSERT INTO votazione (id, ramo, data, oggetto, tipo, modalita, fonte_uri) "
                  "VALUES (?, ?, DATE '2023-05-01', ?, ?, 'nominale', 'https://fonte/' || ?)",
                  [(v[0], v[1], v[3], v[2], v[0]) for v in voti])
    c.executemany("INSERT INTO classificazione_votazione (votazione_id, tipo, regola, categoria_d39) VALUES (?, ?, 'r', ?)",
                  [(v[0], v[2], v[4]) for v in voti])
    c.execute("INSERT INTO atto (id, ramo, tipo, numero, titolo, id_ddl_senato, fonte_uri) VALUES "
              "('senato_ddl_1', 'senato', 'ddl', 'S.10', 'Disposizioni', '50010', 'u1'), "
              "('camera_ac_1', 'camera', 'dl_conversione', '20', 'Conversione', '50010', 'u2')")
    c.execute("INSERT INTO votazione_atto (votazione_id, atto_uri, atto_id, motivo_non_collegato, metodo) VALUES "
              "('v_fin', 'u1', 'senato_ddl_1', NULL, 'fonte'), ('v_fid', 'u1', 'senato_ddl_1', NULL, 'numero_oggetto'), "
              "('v_cam', 'u2', 'camera_ac_1', NULL, 'fonte'), ('v_doc', 'doc', NULL, 'documento_senato', 'fonte'), "
              "('v_nc', 'ac19_5', NULL, 'atto_non_caricato', 'fonte')")
    c.execute("INSERT INTO votazione_tema (votazione_id, tema_id, motivo_nullo) VALUES "
              "('v_fin', 'sanita', NULL), ('v_fid', 'sanita', NULL), ('v_cam', 'sanita', NULL), "
              "('v_nc', NULL, 'nessun_segnale_ufficiale'), ('v_sfi', NULL, 'nessun_segnale_ufficiale')")
    c.execute("INSERT INTO provvedimento_tema (provvedimento_id, tema_id, stato, principale) VALUES ('50010', 'sanita', 'assegnato', FALSE)")
    yield c
    c.close()


def test_step_principali(con):
    pr.esegui(con)
    principali = dict(con.execute("SELECT votazione_id, provvedimento_id FROM votazione_principale").fetchall())
    assert principali == {"v_fin": "50010", "v_fid": "50010", "v_cam": "50010", "v_nc": None,
                          "v_sfi": "senato_mozione_62"}
    assert {r[0] for r in con.execute("SELECT id FROM votazione WHERE is_principale").fetchall()} == set(principali)
    assert con.execute("SELECT principale FROM provvedimento_tema").fetchone()[0] is True
    righe = config.VOTAZIONI_PRINCIPALI_CSV.read_text(encoding="utf-8").splitlines()
    assert righe[0].split(",") == pr.COLONNE_CSV and len(righe) == 6
    # idempotente; dopo un ricaricamento delle votazioni (is_principale FALSE) lo step lo reimposta
    prima = con.execute("SELECT * FROM votazione_principale ORDER BY 1").fetchall()
    con.execute("UPDATE votazione SET is_principale = TRUE WHERE id = 'v_em'")
    pr.esegui(con)
    assert con.execute("SELECT * FROM votazione_principale ORDER BY 1").fetchall() == prima
    assert not con.execute("SELECT is_principale FROM votazione WHERE id = 'v_em'").fetchone()[0]


def test_controllo_votazioni_principali(con):
    import checks
    pr.esegui(con)
    checks.controllo_votazioni_principali(con, "r1")
    q = dict(((r[0], r[1]), r[2]) for r in con.execute(
        "SELECT controllo, oggetto_id, gravita FROM controllo_qualita WHERE run_id = 'r1'").fetchall())
    assert q[("principale_tema", "v_nc")] == "warning"           # tema NULL con motivo
    assert q[("principale_senza_provvedimento", "v_nc")] == "warning"
    assert q[("principale_senza_scheda", "provvedimenti principali")] == "warning"
    assert "bloccante" not in q.values()
    # tema NULL senza motivo e fonte_uri vuota: bloccanti
    con.execute("UPDATE votazione_tema SET motivo_nullo = NULL WHERE votazione_id = 'v_sfi'")
    con.execute("UPDATE votazione SET fonte_uri = '' WHERE id = 'v_fin'")
    checks.controllo_votazioni_principali(con, "r2")
    bloccanti = {(r[0], r[1]) for r in con.execute(
        "SELECT controllo, oggetto_id FROM controllo_qualita WHERE run_id = 'r2' AND gravita = 'bloccante'").fetchall()}
    assert bloccanti == {("principale_tema", "v_sfi"), ("principale_senza_fonte_uri", "v_fin")}


# ---------- invarianti sul DB caricato (sola lettura) ----------

@pytest.fixture(scope="module")
def dbreale():
    if not config.DB_PATH.exists():
        pytest.skip("DB non presente")
    c = db.connect(read_only=True)
    try:
        n = c.execute("SELECT count(*) FROM votazione_principale").fetchone()[0]
    except Exception:  # noqa: BLE001 - schema senza la tabella: step non eseguito
        n = 0
    if not n:
        c.close()
        pytest.skip("step principali non eseguito")
    yield c
    c.close()


def test_is_principale_coincide_con_la_regola(dbreale):
    assert dbreale.execute("""
        SELECT count(*) FROM votazione v FULL JOIN (SELECT votazione_id FROM votazione_principale) p ON p.votazione_id = v.id
        WHERE v.is_principale IS DISTINCT FROM (p.votazione_id IS NOT NULL)""").fetchone()[0] == 0
    assert dbreale.execute(f"SELECT count(*) FROM ({pr.SQL_REGOLA})").fetchone()[0] == \
        dbreale.execute("SELECT count(*) FROM votazione_principale").fetchone()[0]


def test_tutte_le_fiducie_e_sfiducie_sono_principali(dbreale):
    assert dbreale.execute("SELECT count(*) FROM votazione WHERE tipo IN ('fiducia', 'sfiducia') AND NOT is_principale"
                           ).fetchone()[0] == 0


def test_mozioni_di_sfiducia_hanno_un_provvedimento(dbreale):
    # D-56 aggiunta (c): ogni mozione di sfiducia votata è un provvedimento a sé
    assert dbreale.execute("""SELECT count(*) FROM votazione v LEFT JOIN votazione_principale p ON p.votazione_id = v.id
                              WHERE v.tipo = 'sfiducia' AND p.provvedimento_id IS NULL""").fetchone()[0] == 0


def test_principali_con_fonte_uri_e_openpolis_incluse(dbreale):
    assert dbreale.execute("""SELECT count(*) FROM votazione_principale p JOIN votazione v ON v.id = p.votazione_id
                              WHERE v.fonte_uri IS NULL OR trim(v.fonte_uri) = ''""").fetchone()[0] == 0
    openpolis = {r[0] for r in dbreale.execute("SELECT id FROM votazione WHERE fonte_id = 'openpolis' AND is_principale").fetchall()}
    # D-27, D-44, D-61: le votazioni con voti Openpolis sono tra quelle di config (5). Una votazione che la fonte ufficiale
    # pubblica poi con i voti individuali passa ai voti ufficiali (NOTTE-DOM, 16/11/2026: vs19_376_006 e _017): resta
    # principale, con fonte ufficiale e voti F/C/A uguali ai totali ufficiali.
    assert openpolis <= set(config.ATTO_VOTAZIONI_OPENPOLIS)
    # La votazione ufficiale può avere un id diverso dal nostro: fiducia su C.705, pubblicata dalla Camera come
    # camera_2022_0029_150 (run del 29/11/2026); si cerca con checks.votazione_attuale_openpolis (stessa seduta e atto).
    import checks
    for vid in set(config.ATTO_VOTAZIONI_OPENPOLIS) - openpolis:
        attuale = checks.votazione_attuale_openpolis(dbreale, vid)
        r = dbreale.execute("""SELECT z.fonte_id, z.is_principale, z.favorevoli + z.contrari + z.astenuti,
                                      (SELECT count(*) FROM voto v WHERE v.votazione_id = z.id
                                         AND v.espressione IN ('favorevole', 'contrario', 'astenuto'))
                               FROM votazione z WHERE z.id = ?""", [attuale]).fetchone()
        assert r is not None and r[0] != "openpolis" and r[1] and r[2] == r[3], (vid, attuale, r)
        if attuale != vid:  # il record Openpolis non resta accanto a quello ufficiale
            assert dbreale.execute("SELECT count(*) FROM voto WHERE votazione_id = ?", [vid]).fetchone()[0] == 0, vid


def test_finali_senza_progetto_di_legge_fuori(dbreale):
    # D-39 "voti finali sulle leggi": nessuna votazione finale principale senza riferimento a un progetto di legge
    assert dbreale.execute("""
        SELECT count(*) FROM votazione_principale p WHERE p.categoria = 'finale_senza_atto' AND NOT EXISTS (
            SELECT 1 FROM votazione_atto va WHERE va.votazione_id = p.votazione_id
            AND (va.motivo_non_collegato = 'atto_non_caricato' OR va.metodo = 'numero_oggetto'))""").fetchone()[0] == 0


# ---------- categorie candidate (solo conteggi, D-39) ----------

def test_categorie_candidate_senza_voti_di_gruppo():
    import categorie_d39 as cd
    # D-39: le categorie si decidono prima di guardare i voti dei gruppi
    assert not [c for c in cd.COLONNE if re.search(r"grupp|partit|esito|posizion|favorev|contrar", c)]
    assert {m.upper() for m in cd.DOC.findall("Votazione finale – Conto consuntivo (Doc. VIII, n. 1)")} == {"VIII"}
    assert cd.MOZ_SENATO.findall("Mozione 1-00039, Boccia e altri") == ["39"]
    assert cd.MOZ_SENATO.findall("Mozione n.62, Patuanelli e altri") == ["62"]
    assert cd.CONSIGLIO_UE.search("Comunic. su Cons.europeo 26-27/10/2023. Prop ris n.1")


# ---------- D-70: Doc. II e Doc. XXII principali, sezioni ----------

def test_documenti_principali_e_sezioni(con):
    con.executemany("INSERT INTO votazione (id, ramo, data, oggetto, tipo, tipo_fonte, modalita, atti_fonte, fonte_uri) "
                    "VALUES (?, ?, DATE '2023-05-01', ?, ?, ?, ?, ?, 'u')", [
        ("d_xxii", "camera", "Votazione finale – Istituzione (Doc. XXII, n. 7)", "finale", "Finale atto Camera", "nominale", None),
        ("d_ii", "senato", "Votazione finale", "finale", None, "nominale", None),
        ("d_viii", "camera", "Votazione finale – Conto consuntivo (Doc. VIII, n. 1)", "finale", "Finale atto Camera", "nominale", None),
        ("imm", "camera", "Votazione – DOC IV, N 4-A", "altro", "Finale atto Camera", "segreta", None),
        ("moz_c", "camera", "Mozione 1-00010", "mozione", "Mozione", "nominale", ["http://dati.camera.it/ocd/aic.rdf/aic1_00010_19"]),
        ("moz_s", "senato", "Mozione n. 5, Rossi e altri", "mozione", None, "nominale", None),
        ("odg_s", "senato", "Mozione n. 5. ODG G1", "odg", None, "nominale", None)])
    con.executemany("INSERT INTO classificazione_votazione (votazione_id, tipo, regola, categoria_d39) VALUES (?, ?, 'r', ?)",
                    [("d_xxii", "finale", "finale_senza_atto"), ("d_ii", "finale", "finale_senza_atto"),
                     ("d_viii", "finale", "finale_senza_atto"), ("imm", "altro", None), ("moz_c", "mozione", None),
                     ("moz_s", "mozione", None), ("odg_s", "odg", None)])
    con.execute("INSERT INTO votazione_documento (votazione_id, documento_id, numero_romano, numero, metodo) VALUES "
                "('d_xxii', 'camera_doc_XXII_7', 'XXII', '7', 'numero_oggetto'), ('d_ii', 'senato_doc_II_1', 'II', '1', 'fonte'), "
                "('d_viii', 'camera_doc_VIII_1', 'VIII', '1', 'numero_oggetto'), ('imm', 'camera_doc_IV_4', 'IV', '4', 'numero_oggetto')")
    pr.esegui(con)
    p = {r[0]: r[1:] for r in con.execute("SELECT votazione_id, categoria, provvedimento_id, metodo_collegamento "
                                         "FROM votazione_principale WHERE votazione_id LIKE 'd_%'").fetchall()}
    assert p == {"d_xxii": ("finale_doc_xxii", "camera_doc_XXII_7", "documento_numero_oggetto"),
                 "d_ii": ("finale_doc_ii", "senato_doc_II_1", "documento_fonte")}       # Doc. VIII fuori
    sezioni = dict(con.execute("SELECT id, sezione FROM votazione").fetchall())
    assert sezioni["imm"] == "immunita" and sezioni["moz_c"] == "mozione" and sezioni["moz_s"] == "mozione"
    assert sezioni["odg_s"] is None and sezioni["d_viii"] is None and sezioni["v_sfi"] is None  # principale: nessuna sezione
    assert all(s in (None, "mozione", "immunita") for s in sezioni.values())


def test_errori_totali_resoconto():
    import checks
    r = config.TOTALI_RESOCONTO["camera_2024_0396_fiducia_c2164"]
    assert (r["presenti"], r["votanti"]) == (r["favorevoli"] + r["contrari"] + r["astenuti"], r["favorevoli"] + r["contrari"])
    assert checks.errori_totali_resoconto(r, (303, 299, 196, 103, 4, 150, 196, 103, 4)) == []
    assert checks.errori_totali_resoconto(r, None) == ["votazione non caricata"]
    errori = checks.errori_totali_resoconto(r, (303, 299, 196, 103, 4, 150, 195, 103, 4))
    assert errori and "voti individuali" in errori[0]
    # tutte e 5 le votazioni con voti Openpolis; identità di presenti e votanti solo alla Camera
    assert set(config.TOTALI_RESOCONTO) == set(config.ATTO_VOTAZIONI_OPENPOLIS)
    for vid, t in config.TOTALI_RESOCONTO.items():
        v = (t["presenti"], t["votanti"], t["favorevoli"], t["contrari"], t["astenuti"], t.get("maggioranza"),
             t["favorevoli"], t["contrari"], t["astenuti"])
        assert checks.errori_totali_resoconto(t, v) == [], vid


def test_sezioni_sul_db_caricato(dbreale):
    # D-70: nessuna votazione principale in una sezione; Doc. IV sempre in immunita salvo le principali
    assert dbreale.execute("SELECT count(*) FROM votazione WHERE is_principale AND sezione IS NOT NULL").fetchone()[0] == 0
    assert dbreale.execute("""SELECT count(*) FROM votazione v WHERE NOT v.is_principale AND v.sezione IS DISTINCT FROM 'immunita'
                              AND EXISTS (SELECT 1 FROM votazione_documento d WHERE d.votazione_id = v.id
                                          AND regexp_matches(d.numero_romano, '^IV(-|$)'))""").fetchone()[0] == 0
    assert dbreale.execute("""SELECT count(*) FROM votazione_principale WHERE categoria LIKE 'finale_doc_%'
                              AND provvedimento_id NOT LIKE '%_doc_%'""").fetchone()[0] == 0
