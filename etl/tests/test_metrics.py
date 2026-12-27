"""Metriche di base (prompt 06): regole di docs/04_METODOLOGIA.md su casi costruiti a mano.

Le funzioni pure fissano le regole; i test sul DB temporaneo (mai il DB reale) verificano che il
calcolo SQL dia gli stessi risultati e rispetti il perimetro (D-35, D-41, D-45, D-47, D-48, D-50).
"""

import pytest

import db
import metrics

# ---------- funzioni pure ----------------------------------------------------

@pytest.mark.parametrize("f, c, a, nv, membri, attesa", [
    (10, 0, 0, 0, 10, "favorevole"),   # compatto
    (0, 9, 1, 0, 10, "contrario"),
    (4, 4, 2, 0, 10, "diviso"),        # nessuna scelta oltre il 50%, prime due a 0 punti
    (5, 5, 0, 0, 10, "diviso"),        # pareggio
    (1, 0, 0, 0, 10, "assente"),       # 10% dei membri presente
    (2, 0, 0, 0, 10, "favorevole"),    # 20% esatto: non è assente
    (45, 30, 25, 0, 100, "favorevole"),  # maggioranza relativa con 15 punti di distacco
    (5, 4, 1, 0, 10, "favorevole"),    # 50% esatto non supera la soglia, ma il distacco è di 10 punti
    (50, 41, 9, 0, 100, "diviso"),     # 50% e 9 punti di distacco
    (51, 49, 0, 0, 100, "favorevole"),  # oltre il 50%, anche con 2 punti di distacco
    (2, 3, 0, 0, 30, "assente"),       # 5 presenti su 30 membri (gli assenti contano tra i membri)
    (3, 3, 0, 0, 30, "diviso"),        # 6 presenti su 30: 20% esatto, non assente; pareggio
    (4, 0, 0, 6, 10, "favorevole"),    # i non votanti sono presenti: 40% favorevoli, 40 punti sui contrari
    (0, 0, 0, 10, 10, "non_votante"),  # tutti presenti non votanti (D-55)
    (0, 0, 0, 2, 10, "non_votante"),   # 20% esatto di presenti, nessun F/C/A
    (0, 0, 0, 1, 10, "assente"),       # sotto la soglia "assente" prima della regola non_votante
])
def test_posizione(f, c, a, nv, membri, attesa):
    assert metrics.posizione(f, c, a, nv, membri) == attesa


@pytest.mark.parametrize("f, c, a, nv, membri, missioni, attesa", [
    (7, 0, 0, 0, 44, 12, "favorevole"),  # 7 presenti su 32 membri senza missioni: 21,9%, non assente
    (7, 0, 0, 0, 44, 0, "assente"),      # senza missioni 7 su 44 (15,9%) sarebbe assente
    (0, 0, 0, 0, 5, 5, None),            # tutti in missione: nessuna posizione (motivo tutti_in_missione)
    (1, 0, 0, 0, 6, 5, "favorevole"),    # un solo membro senza missione, presente
    (0, 0, 0, 2, 12, 2, "non_votante"),  # 2 presenti su 10 membri senza missioni, nessun F/C/A
])
def test_posizione_missioni_fuori_dalla_soglia(f, c, a, nv, membri, missioni, attesa):
    assert metrics.posizione(f, c, a, nv, membri, missioni) == attesa


def test_non_votante_non_e_una_posizione_netta():
    """D-55: non_votante fuori da allineamento e (da S2) affinità, che usano POSIZIONI_NETTE."""
    assert "non_votante" not in metrics.POSIZIONI_NETTE
    assert set(metrics.POSIZIONI_NETTE) == {"favorevole", "contrario", "astenuto"}


def test_posizione_senza_membri_errore():
    with pytest.raises(ValueError):
        metrics.posizione(0, 0, 0, 0, 0)


def test_agreement_index():
    assert metrics.agreement_index(10, 0, 0) == 1
    assert metrics.agreement_index(3, 3, 3) == 0
    assert metrics.agreement_index(6, 4, 0) == pytest.approx((6 - 2) / 10)
    assert metrics.agreement_index(0, 0, 0) is None


def test_presenza_due_varianti_e_null():
    assert metrics.pct_presenza(80, 100, 20) == 100
    assert metrics.pct_presenza(80, 100, 20, missioni_come_assenze=True) == 80
    assert metrics.pct_presenza(0, 5, 5) is None  # solo missioni: nessun denominatore, mai 0
    assert metrics.pct_missioni(20, 100) == 20
    assert metrics.pct_missioni(5, 5) == 100  # sempre in missione: valore reale, non dato mancante (D-138 D)
    assert metrics.pct_missioni(0, 0) is None
    assert metrics.pct_allineamento(0, 0) is None


# ---------- calcolo SQL su DB temporaneo -------------------------------------

@pytest.fixture
def con(tmp_path):
    c = db.connect(tmp_path / "test.duckdb")
    db.init_db(c)
    # isolamento: nessuna presidenza o periodo senza gruppo dai CSV reali
    c.execute("DELETE FROM presidenza_assemblea_manuale")
    c.execute("DELETE FROM periodo_senza_gruppo")
    c.executemany("INSERT INTO gruppo (id, ramo, nome_ufficiale) VALUES (?, 'camera', ?)",
                  [("g1", "Gruppo 1"), ("g2", "Gruppo 2")])
    yield c
    c.close()


def _persona(con, pid, ramo="camera"):
    con.execute("INSERT INTO persona (id, nome, cognome) VALUES (?, 'Test', ?) ON CONFLICT DO NOTHING", [pid, pid])
    con.execute("INSERT INTO mandato (id, persona_id, ramo, data_inizio) VALUES (?, ?, ?, DATE '2022-10-13')",
                [f"m_{pid}_{ramo}", pid, ramo])


def _votazione(con, vid, modalita="nominale", tipo="altro", data="2023-01-10", ramo="camera"):
    con.execute("""INSERT INTO votazione (id, ramo, data, oggetto, tipo, modalita, fonte_uri)
                   VALUES (?, ?, ?, 'prova', ?, ?, 'test://')""", [vid, ramo, data, tipo, modalita])


def _voto(con, vid, pid, espressione, gruppo="g1", presidente_turno=None):
    stato = "registrato" if gruppo else "nessun_gruppo_registrato"
    con.execute("""INSERT INTO voto (votazione_id, persona_id, espressione, gruppo_id, presidente_turno, stato_gruppo)
                   VALUES (?, ?, ?, ?, ?, ?)""", [vid, pid, espressione, gruppo, presidente_turno, stato])


def _gruppo_al_voto(con, vid, espressioni, gruppo="g1", prefisso=None):
    """Una persona per espressione, tutte nel gruppo; restituisce gli id."""
    prefisso = prefisso or gruppo
    ids = []
    for i, e in enumerate(espressioni):
        pid = f"{prefisso}_p{i}"
        if not con.execute("SELECT 1 FROM persona WHERE id = ?", [pid]).fetchone():
            _persona(con, pid)
        _voto(con, vid, pid, e, gruppo)
        ids.append(pid)
    return ids


def _pos(con, vid, gruppo="g1"):
    r = con.execute("SELECT posizione FROM posizione_gruppo WHERE votazione_id = ? AND gruppo_id = ?",
                    [vid, gruppo]).fetchone()
    return r[0] if r else None


def _stat(con, pid, ramo="camera"):
    r = con.execute("""SELECT n_votazioni, n_presenze, n_assenze, n_missioni, pct_presenza,
                              pct_presenza_missioni_assenze, n_votazioni_allineamento, n_voti_diversi_gruppo,
                              pct_allineamento_gruppo, motivo_non_calcolato, pct_missioni
                       FROM statistiche_persona WHERE persona_id = ? AND ramo = ?""", [pid, ramo]).fetchone()
    cols = ["n_votazioni", "n_presenze", "n_assenze", "n_missioni", "pct_presenza", "pct_presenza_mis",
            "n_all", "n_diversi", "pct_all", "motivo", "pct_missioni"]
    return dict(zip(cols, r)) if r else None


CASI = {
    "compatto": ["favorevole"] * 10,
    "diviso": ["favorevole"] * 4 + ["contrario"] * 4 + ["astenuto"] * 2,
    "pareggio": ["favorevole"] * 5 + ["contrario"] * 5,
    "assente": ["favorevole"] + ["assente"] * 6 + ["missione"] * 3,
    "soglia_50": ["favorevole"] * 5 + ["contrario"] * 4 + ["astenuto"],
    "relativa": ["contrario"] * 45 + ["favorevole"] * 30 + ["astenuto"] * 25,
    "non_votanti": ["astenuto"] * 4 + ["non_votante"] * 6,
    "solo_non_votanti": ["non_votante"] * 9 + ["assente"] * 11 + ["missione"] * 6,
    "missioni_soglia": ["favorevole"] * 7 + ["assente"] * 25 + ["missione"] * 12,
    "tutti_in_missione": ["missione"] * 4,
}


def test_sql_coincide_con_le_funzioni_pure(con):
    for nome, espressioni in CASI.items():
        _votazione(con, nome)
        _gruppo_al_voto(con, nome, espressioni, prefisso=nome)
    metrics.esegui(con)
    for nome, espressioni in CASI.items():
        conta = {e: espressioni.count(e) for e in set(espressioni)}
        f, c, a, nv, mis = (conta.get(k, 0) for k in ("favorevole", "contrario", "astenuto", "non_votante", "missione"))
        attesa = metrics.posizione(f, c, a, nv, len(espressioni), mis)
        assert _pos(con, nome) == attesa, nome
        ai = con.execute("SELECT agreement_index FROM posizione_gruppo WHERE votazione_id = ?", [nome]).fetchone()[0]
        assert ai == pytest.approx(metrics.agreement_index(f, c, a)) if f + c + a else ai is None
    assert _pos(con, "compatto") == "favorevole"
    assert _pos(con, "diviso") == "diviso"
    assert _pos(con, "pareggio") == "diviso"
    assert _pos(con, "assente") == "assente"
    assert _pos(con, "relativa") == "contrario"
    assert _pos(con, "solo_non_votanti") == "non_votante"
    assert _pos(con, "missioni_soglia") == "favorevole"
    assert _pos(con, "tutti_in_missione") is None


def test_tutti_in_missione_null_con_motivo(con):
    _votazione(con, "v1")
    _gruppo_al_voto(con, "v1", ["missione"] * 3)
    metrics.esegui(con)
    r = con.execute("""SELECT n_membri, missione, posizione, agreement_index, motivo_non_calcolato
                       FROM posizione_gruppo WHERE votazione_id = 'v1'""").fetchone()
    assert r == (3, 3, None, None, "tutti_in_missione")


def test_posizione_non_votante_fuori_da_allineamento_e_coesione(con):
    _votazione(con, "nv")
    _votazione(con, "fav")
    ids = _gruppo_al_voto(con, "nv", ["non_votante"] * 3 + ["assente"])
    for pid in ids:
        _voto(con, "fav", pid, "favorevole")
    metrics.esegui(con)
    r = con.execute("SELECT posizione, agreement_index FROM posizione_gruppo WHERE votazione_id = 'nv'").fetchone()
    assert r == ("non_votante", None)  # niente Agreement Index senza voti F/C/A
    s = _stat(con, ids[0])
    assert (s["n_presenze"], s["n_all"], s["pct_all"]) == (2, 1, 100)  # conta solo la votazione 'fav'


def test_conteggi_posizione_gruppo(con):
    _votazione(con, "v1")
    _gruppo_al_voto(con, "v1", ["favorevole", "contrario", "astenuto", "non_votante", "assente", "missione"])
    metrics.esegui(con)
    r = con.execute("""SELECT n_membri, favorevoli, contrari, astenuti, non_votanti, assenti, missione
                       FROM posizione_gruppo WHERE votazione_id = 'v1'""").fetchone()
    assert r == (6, 1, 1, 1, 1, 1, 1)


def test_voto_segreto_presenza_si_posizioni_no(con):
    _votazione(con, "segreta", modalita="segreta")
    _votazione(con, "nominale")
    ids = _gruppo_al_voto(con, "segreta", ["voto_segreto", "voto_segreto", "assente"])
    for pid in ids:
        _voto(con, "nominale", pid, "favorevole")
    metrics.esegui(con)
    assert _pos(con, "segreta") is None
    s = _stat(con, ids[0])
    assert (s["n_votazioni"], s["n_presenze"], s["n_all"]) == (2, 2, 1)
    assert _stat(con, ids[2])["n_presenze"] == 1


def test_verifiche_numero_legale_e_controprove_escluse(con):
    _votazione(con, "nl", tipo="verifica_numero_legale", ramo="senato")
    _votazione(con, "cp", tipo="controprova", ramo="senato")
    _persona(con, "s1", "senato")
    _voto(con, "cp", "s1", "favorevole")
    metrics.esegui(con)
    assert con.execute("SELECT count(*) FROM posizione_gruppo").fetchone()[0] == 0
    assert _stat(con, "s1", "senato")["n_votazioni"] == 0
    assert _stat(con, "s1", "senato")["pct_presenza"] is None


def test_presidente_di_turno_con_voto_espresso_conta(con):
    """D-45/D-48: il voto espresso di chi presiede conta nelle posizioni e nell'allineamento."""
    _votazione(con, "v1")
    ids = _gruppo_al_voto(con, "v1", ["contrario", "contrario"])
    _persona(con, "pres")
    _voto(con, "v1", "pres", "favorevole", presidente_turno=True)
    metrics.esegui(con)
    r = con.execute("SELECT n_membri, favorevoli, contrari FROM posizione_gruppo WHERE votazione_id = 'v1'").fetchone()
    assert r == (3, 1, 2)
    s = _stat(con, "pres")
    assert (s["n_presenze"], s["n_all"], s["n_diversi"]) == (1, 1, 1)
    assert _stat(con, ids[0])["pct_all"] == 100


def test_presidente_di_turno_senza_voto_presente_fuori_dalle_posizioni(con):
    _votazione(con, "v1")
    _gruppo_al_voto(con, "v1", ["favorevole", "favorevole"])
    _persona(con, "pres")
    _voto(con, "v1", "pres", "presidente", presidente_turno=True)
    metrics.esegui(con)
    assert con.execute("SELECT n_membri FROM posizione_gruppo WHERE votazione_id = 'v1'").fetchone()[0] == 2
    s = _stat(con, "pres")
    assert (s["n_votazioni"], s["n_presenze"], s["pct_presenza"]) == (1, 1, 100)
    assert s["n_all"] == 0 and s["pct_all"] is None


def test_presidente_della_camera_nel_periodo_della_presidenza(con):
    """D-47/D-50: nessun voto registrato e periodo della presidenza → NULL con motivo, mai 0."""
    _votazione(con, "v1", data="2023-01-10")
    _gruppo_al_voto(con, "v1", ["favorevole", "favorevole"])
    _persona(con, "presidente_camera")  # nessun voto, come nei dati ufficiali
    _persona(con, "presidente_senato", "senato")
    _votazione(con, "s1", ramo="senato")
    _voto(con, "s1", "presidente_senato", "presidente", gruppo="g2")
    con.executemany("""INSERT INTO presidenza_assemblea_manuale (persona_id, ramo, data_inizio, fonte_uri)
                       VALUES (?, ?, DATE '2022-10-19', 'test://')""",
                    [("presidente_camera", "camera"), ("presidente_senato", "senato")])
    metrics.esegui(con)
    for pid, ramo in [("presidente_camera", "camera"), ("presidente_senato", "senato")]:
        s = _stat(con, pid, ramo)
        assert s["motivo"] == "presidenza_assemblea"
        assert all(s[k] is None for k in s if k != "motivo"), s


def test_presidenza_solo_nel_periodo(con):
    """Fuori dal periodo della presidenza le statistiche si calcolano sui voti restanti."""
    _votazione(con, "prima", data="2022-10-14")
    _votazione(con, "dopo", data="2023-01-10")
    _persona(con, "pres")
    _voto(con, "prima", "pres", "favorevole")
    _voto(con, "dopo", "pres", "presidente")
    con.execute("""INSERT INTO presidenza_assemblea_manuale (persona_id, ramo, data_inizio, fonte_uri)
                   VALUES ('pres', 'camera', DATE '2022-10-19', 'test://')""")
    metrics.esegui(con)
    s = _stat(con, "pres")
    assert (s["n_votazioni"], s["n_presenze"], s["pct_presenza"], s["motivo"]) == (1, 1, 100, "presidenza_assemblea")


def test_presenza_due_varianti_sql(con):
    for i, e in enumerate(["favorevole", "contrario", "assente", "missione"]):
        _votazione(con, f"v{i}")
        _persona(con, f"altro{i}")
        if i == 0:
            _persona(con, "p")
        _voto(con, f"v{i}", "p", e)
    metrics.esegui(con)
    s = _stat(con, "p")
    assert (s["n_votazioni"], s["n_presenze"], s["n_assenze"], s["n_missioni"]) == (4, 2, 1, 1)
    assert s["pct_presenza"] == pytest.approx(200 / 3)
    assert s["pct_presenza_mis"] == 50
    assert s["pct_missioni"] == 25
    # D-138 D: presenza su tutte + assenze su tutte + missioni = 100
    assert s["pct_presenza_mis"] + 100 * s["n_assenze"] / s["n_votazioni"] + s["pct_missioni"] == pytest.approx(100)


def test_sempre_in_missione_presenza_su_tutte_0_e_missioni_100(con):
    """D-138 D: chi è in missione in tutte le votazioni (oggi Giorgio Napolitano) ha presenza su tutte 0 e missioni 100;
    la presenza con le missioni escluse resta NULL (denominatore zero)."""
    for i in range(3):
        _votazione(con, f"v{i}")
        _persona(con, f"altro{i}")
        if i == 0:
            _persona(con, "m")
        _voto(con, f"v{i}", "m", "missione")
    metrics.esegui(con)
    s = _stat(con, "m")
    assert (s["pct_presenza"], s["pct_presenza_mis"], s["pct_missioni"]) == (None, 0, 100)


def test_allineamento_esclude_gruppo_diviso_o_assente(con):
    _votazione(con, "compatto")
    _votazione(con, "diviso")
    ids = _gruppo_al_voto(con, "compatto", ["favorevole", "favorevole", "favorevole", "contrario"])
    for pid, e in zip(ids, ["favorevole", "favorevole", "contrario", "contrario"]):
        _voto(con, "diviso", pid, e)
    metrics.esegui(con)
    assert _pos(con, "diviso") == "diviso"
    s = _stat(con, ids[3])
    assert (s["n_all"], s["n_diversi"], s["pct_all"]) == (1, 1, 0)
    assert _stat(con, ids[0])["pct_all"] == 100


def test_d35_voto_senza_gruppo_fuori_dalle_posizioni_dentro_le_presenze(con):
    """D-35: un voto 'nessun_gruppo_registrato' non cambia posizione_gruppo né posizione_partito e conta
    nelle statistiche personali."""
    _votazione(con, "v1")
    _gruppo_al_voto(con, "v1", ["favorevole", "favorevole", "contrario"])
    con.execute("""INSERT INTO mappa_gruppo_partito (gruppo_id, partito_id, stato_partito, data_inizio, fonte_uri)
                   VALUES ('g1', 'fdi', 'partito', DATE '2022-10-13', 'test://')""")
    metrics.esegui(con)
    prima = con.execute("SELECT * FROM posizione_gruppo ORDER BY ALL").fetchall()
    partito_prima = con.execute("SELECT partito_id, count(*) FROM voto_partito GROUP BY ALL ORDER BY ALL").fetchall()

    _persona(con, "senza_gruppo")
    _voto(con, "v1", "senza_gruppo", "contrario", gruppo=None)
    metrics.esegui(con)
    assert con.execute("SELECT * FROM posizione_gruppo ORDER BY ALL").fetchall() == prima
    # posizione_partito arriva in S2 e parte dai voti di voto_partito: il voto senza gruppo non c'è
    assert con.execute("SELECT partito_id, count(*) FROM voto_partito GROUP BY ALL ORDER BY ALL").fetchall() == partito_prima
    s = _stat(con, "senza_gruppo")
    assert (s["n_votazioni"], s["n_presenze"], s["pct_presenza"]) == (1, 1, 100)
    assert s["n_all"] == 0 and s["pct_all"] is None


def test_persona_senza_voti_conteggi_zero_percentuali_null(con):
    _persona(con, "nuovo")
    metrics.esegui(con)
    s = _stat(con, "nuovo")
    assert (s["n_votazioni"], s["pct_presenza"], s["pct_all"], s["motivo"]) == (0, None, None, None)


def test_idempotente(con):
    _votazione(con, "v1")
    _gruppo_al_voto(con, "v1", CASI["diviso"])
    primo = metrics.esegui(con)
    assert metrics.esegui(con) == primo


# ---------- T2.5: partiti, coalizioni, profilo per tema, affinità, parlamento ----------

def test_quote_profilo_pura():
    q = metrics.quote_profilo(["favorevole", "favorevole", "diviso", "non_votante", None])
    assert q["favorevole"] == 50 and q["diviso"] == 25 and q["non_votante"] == 25
    assert sum(q.values()) == pytest.approx(100)
    assert metrics.quote_profilo([None, None]) is None  # nessuna posizione calcolata: mai un profilo a zero
    assert metrics.quote_profilo([]) is None


def test_pct_concordanza_pura():
    assert metrics.pct_concordanza(["favorevole", "contrario", "diviso", "assente"],
                                   ["favorevole", "favorevole", "favorevole", "favorevole"]) == (2, 50)
    assert metrics.pct_concordanza(["non_votante", None], ["non_votante", None]) == (0, None)
    a = ["favorevole", "contrario", "astenuto"]
    assert metrics.pct_concordanza(a, a) == (3, 100)


@pytest.fixture
def con_partiti(con):
    """g1 e g2 (Camera) e g3 (Senato) → fdi (cdx_2022, maggioranza); g4 (Camera) → pd (csx_2022, opposizione);
    g5 (Camera) Misto senza componente. Mappature e partito_governo dei CSV reali sostituiti da quelli del test."""
    con.executemany("INSERT INTO gruppo (id, ramo, nome_ufficiale) VALUES (?, ?, ?)",
                    [("g3", "senato", "Gruppo 3"), ("g4", "camera", "Gruppo 4"), ("g5", "camera", "Misto")])
    con.execute("DELETE FROM mappa_gruppo_partito")
    con.execute("DELETE FROM mappa_persona_partito")
    con.execute("DELETE FROM partito_governo")
    con.executemany("""INSERT INTO mappa_gruppo_partito (gruppo_id, partito_id, stato_partito, data_inizio, fonte_uri)
                       VALUES (?, ?, ?, DATE '2022-10-13', 'test://')""",
                    [("g1", "fdi", "partito"), ("g2", "fdi", "partito"), ("g3", "fdi", "partito"),
                     ("g4", "pd", "partito"), ("g5", None, "misto_nessuna_componente")])
    con.executemany("""INSERT INTO partito_governo (partito_id, governo_id, ruolo, data_inizio, fonte_uri)
                       VALUES (?, 'meloni', ?, DATE '2022-10-22', 'test://')""",
                    [("fdi", "maggioranza"), ("pd", "opposizione")])
    return con


def _tema(con, vid, tema="sanita", principale=False):
    # votazioni principali: votazione.is_principale, impostato dallo step `principali` (T2.6)
    con.execute("INSERT INTO votazione_tema (votazione_id, tema_id) VALUES (?, ?)", [vid, tema])
    con.execute("UPDATE votazione SET is_principale = ? WHERE id = ?", [principale, vid])


def _profilo(con, tipo, sid, ramo="camera", tema="sanita", solo_principali=False):
    r = con.execute("""SELECT n_votazioni, pct_favorevole, pct_contrario, pct_astenuto, pct_assente, pct_non_votante,
                              pct_diviso, n_votazioni_maggioranza, pct_con_maggioranza_governo
                       FROM profilo_tema WHERE soggetto_tipo = ? AND soggetto_id = ? AND ramo = ? AND tema_id = ?
                         AND solo_principali = ?""", [tipo, sid, ramo, tema, solo_principali]).fetchone()
    cols = ["n", "f", "c", "a", "ass", "nv", "div", "n_magg", "magg"]
    return dict(zip(cols, r)) if r else None


def _pos_partito(con, vid, partito):
    return con.execute("""SELECT n_membri, favorevoli, contrari, posizione, motivo_non_calcolato FROM posizione_partito
                          WHERE votazione_id = ? AND partito_id = ?""", [vid, partito]).fetchone()


def test_posizione_partito_somma_i_gruppi_e_stesse_regole(con_partiti):
    con = con_partiti
    _votazione(con, "v1")
    _gruppo_al_voto(con, "v1", ["favorevole", "favorevole"], gruppo="g1")
    _gruppo_al_voto(con, "v1", ["contrario"] * 3, gruppo="g2")
    _votazione(con, "nv")
    _gruppo_al_voto(con, "nv", ["non_votante", "non_votante"], gruppo="g1", prefisso="nv1")
    _votazione(con, "mis")
    _gruppo_al_voto(con, "mis", ["missione", "missione"], gruppo="g1", prefisso="mis1")
    metrics.esegui(con)
    assert _pos_partito(con, "v1", "fdi") == (5, 2, 3, "contrario", None)  # 60%: oltre la maggioranza
    assert _pos_partito(con, "nv", "fdi")[3] == "non_votante"
    assert _pos_partito(con, "mis", "fdi")[3:] == (None, "tutti_in_missione")
    for nome, espressioni in CASI.items():  # stessa funzione pura delle posizioni di gruppo
        _votazione(con, f"p_{nome}")
        _gruppo_al_voto(con, f"p_{nome}", espressioni, gruppo="g4", prefisso=f"p_{nome}")
    metrics.esegui(con)
    for nome, espressioni in CASI.items():
        conta = {e: espressioni.count(e) for e in set(espressioni)}
        f, c, a, nv, mis = (conta.get(k, 0) for k in ("favorevole", "contrario", "astenuto", "non_votante", "missione"))
        assert _pos_partito(con, f"p_{nome}", "pd")[3] == metrics.posizione(f, c, a, nv, len(espressioni), mis), nome


def test_misto_senza_componente_fuori_da_partiti_dentro_gruppo_misto(con_partiti):
    """D-49: il Misto senza componente conta nella posizione del gruppo Misto e nel profilo personale, non nei partiti."""
    con = con_partiti
    _votazione(con, "v1")
    _tema(con, "v1")
    ids = _gruppo_al_voto(con, "v1", ["contrario"], gruppo="g5")
    _gruppo_al_voto(con, "v1", ["favorevole"], gruppo="g1")
    metrics.esegui(con)
    assert _pos(con, "v1", "g5") == "contrario"
    assert con.execute("SELECT partito_id FROM posizione_partito").fetchall() == [("fdi",)]
    assert _profilo(con, "persona", ids[0])["c"] == 100
    assert con.execute("SELECT count(*) FROM affinita WHERE soggetto_tipo = 'partito' AND 'pd' IN (a_id, b_id)"
                       ).fetchone()[0] == 0


def test_coalizioni_due_viste(con_partiti):
    con = con_partiti
    _votazione(con, "v1")
    _tema(con, "v1")
    _gruppo_al_voto(con, "v1", ["favorevole"] * 3, gruppo="g1")
    _gruppo_al_voto(con, "v1", ["contrario"] * 2, gruppo="g4")
    metrics.esegui(con)
    pos = dict(con.execute("SELECT coalizione_id, posizione FROM posizione_coalizione").fetchall())
    assert pos == {"cdx_2022": "favorevole", "maggioranza": "favorevole",
                   "csx_2022": "contrario", "opposizione": "contrario"}
    assert _profilo(con, "coalizione", "opposizione")["c"] == 100


def test_coalizione_governo_solo_con_riga_alla_data(con_partiti):
    """D-49: un partito senza riga in partito_governo alla data non è né maggioranza né opposizione."""
    con = con_partiti
    _votazione(con, "prima", data="2022-10-20")  # prima della fiducia: nessuna riga in partito_governo
    _gruppo_al_voto(con, "prima", ["favorevole"] * 3, gruppo="g1")
    metrics.esegui(con)
    assert dict(con.execute("SELECT coalizione_id, posizione FROM posizione_coalizione").fetchall()) == {
        "cdx_2022": "favorevole"}


def test_ruolo_di_governo_senza_coalizione_errore(con_partiti):
    con = con_partiti
    con.execute("""INSERT INTO partito_governo (partito_id, governo_id, ruolo, data_inizio, fonte_uri)
                   VALUES ('m5s', 'meloni', 'appoggio_esterno', DATE '2022-10-22', 'test://')""")
    with pytest.raises(ValueError, match="appoggio_esterno"):
        metrics.esegui(con)


def test_partito_governo_sovrapposto_errore(con_partiti):
    con = con_partiti
    con.execute("""INSERT INTO partito_governo (partito_id, governo_id, ruolo, data_inizio, fonte_uri)
                   VALUES ('fdi', 'meloni', 'opposizione', DATE '2023-01-01', 'test://')""")
    with pytest.raises(ValueError, match="sovrapposte"):
        metrics.esegui(con)


def test_profilo_tema_quote_e_maggioranza(con_partiti):
    con = con_partiti
    # v1: g1 favorevole, maggioranza (fdi) favorevole; v2: g1 diviso, maggioranza favorevole (g2 compatto)
    # v3: g1 contrario, maggioranza contraria; v4 senza tema: fuori
    _votazione(con, "v1")
    ids = _gruppo_al_voto(con, "v1", ["favorevole"] * 4, gruppo="g1")
    _votazione(con, "v2")
    for pid, e in zip(ids, ["favorevole", "favorevole", "contrario", "contrario"]):
        _voto(con, "v2", pid, e, "g1")
    _gruppo_al_voto(con, "v2", ["favorevole"] * 10, gruppo="g2")
    _votazione(con, "v3")
    for pid in ids:
        _voto(con, "v3", pid, "contrario", "g1")
    _votazione(con, "v4")
    for pid in ids:
        _voto(con, "v4", pid, "astenuto", "g1")
    _tema(con, "v1", principale=True)
    _tema(con, "v2")
    _tema(con, "v3")
    con.execute("INSERT INTO votazione_tema (votazione_id, tema_id, motivo_nullo) VALUES ('v4', NULL, 'procedurale')")
    metrics.esegui(con)
    p = _profilo(con, "gruppo", "g1")
    assert p["n"] == 3
    assert (p["f"], p["c"], p["div"], p["a"]) == pytest.approx((100 / 3, 100 / 3, 100 / 3, 0))
    assert (p["n_magg"], p["magg"]) == (2, 100)  # diviso fuori dal confronto
    assert _profilo(con, "gruppo", "g1", solo_principali=True)["n"] == 1
    assert _profilo(con, "gruppo", "g1", ramo="parlamento") is None  # i gruppi solo nel proprio ramo
    assert _profilo(con, "partito", "fdi", ramo="parlamento")["n"] == 3
    s = _profilo(con, "persona", ids[2])
    assert (s["n"], s["f"], s["c"], s["div"], s["n_magg"], s["magg"]) == (3, pytest.approx(100 / 3),
                                                                           pytest.approx(200 / 3), None, 3,
                                                                           pytest.approx(200 / 3))
    assert con.execute("SELECT count(*) FROM profilo_tema WHERE tema_id IS NULL").fetchone()[0] == 0
    assert metrics.votazioni_senza_tema(con) == {"camera": 1}


def test_profilo_persona_missione_e_presidente_fuori(con_partiti):
    con = con_partiti
    for i, e in enumerate(["favorevole", "assente", "non_votante", "missione", "presidente"]):
        _votazione(con, f"v{i}")
        _tema(con, f"v{i}")
        _gruppo_al_voto(con, f"v{i}", ["favorevole"] * 3, gruppo="g1")
        if i == 0:
            _persona(con, "p")
        _voto(con, f"v{i}", "p", e, "g1")
    _votazione(con, "segreta", modalita="segreta")
    _tema(con, "segreta")
    _voto(con, "segreta", "p", "voto_segreto", "g1")
    metrics.esegui(con)
    s = _profilo(con, "persona", "p")
    assert s["n"] == 3
    assert (s["f"], s["ass"], s["nv"]) == pytest.approx((100 / 3, 100 / 3, 100 / 3))


def test_profilo_presidente_di_assemblea_fuori_nel_periodo(con_partiti):
    con = con_partiti
    _votazione(con, "v1")
    _tema(con, "v1")
    _persona(con, "pres")
    _voto(con, "v1", "pres", "favorevole", "g1")
    con.execute("""INSERT INTO presidenza_assemblea_manuale (persona_id, ramo, data_inizio, fonte_uri)
                   VALUES ('pres', 'camera', DATE '2022-10-19', 'test://')""")
    metrics.esegui(con)
    assert con.execute("SELECT count(*) FROM profilo_tema WHERE soggetto_id = 'pres'").fetchone()[0] == 0


def test_d35_voto_senza_gruppo_fuori_da_partiti_e_profili_collettivi(con_partiti):
    """D-35 esteso: un voto 'nessun_gruppo_registrato' non cambia posizione_partito né i profili per tema di gruppo,
    partito e coalizione; entra nel profilo della persona."""
    con = con_partiti
    _votazione(con, "v1")
    _tema(con, "v1")
    _gruppo_al_voto(con, "v1", ["favorevole", "favorevole", "contrario"], gruppo="g1")
    metrics.esegui(con)
    prima_partito = con.execute("SELECT * FROM posizione_partito ORDER BY ALL").fetchall()
    prima_profili = con.execute("SELECT * FROM profilo_tema WHERE soggetto_tipo <> 'persona' ORDER BY ALL").fetchall()
    prima_coal = con.execute("SELECT * FROM posizione_coalizione ORDER BY ALL").fetchall()

    _persona(con, "senza_gruppo")
    _voto(con, "v1", "senza_gruppo", "contrario", gruppo=None)
    metrics.esegui(con)
    assert con.execute("SELECT * FROM posizione_partito ORDER BY ALL").fetchall() == prima_partito
    assert con.execute("SELECT * FROM posizione_coalizione ORDER BY ALL").fetchall() == prima_coal
    assert con.execute("SELECT * FROM profilo_tema WHERE soggetto_tipo <> 'persona' ORDER BY ALL"
                       ).fetchall() == prima_profili
    assert _profilo(con, "persona", "senza_gruppo")["c"] == 100


def test_affinita_simmetrica_con_se_stesso_100_e_solo_nette(con_partiti):
    con = con_partiti
    for vid, e1, e4 in [("v1", "favorevole", "favorevole"), ("v2", "favorevole", "contrario"),
                        ("v3", "contrario", "contrario"), ("v4", "non_votante", "contrario")]:
        _votazione(con, vid)
        _gruppo_al_voto(con, vid, [e1] * 3, gruppo="g1")
        _gruppo_al_voto(con, vid, [e4] * 3, gruppo="g4")
    _tema(con, "v1")
    _tema(con, "v2", tema="lavoro-welfare")
    metrics.esegui(con)
    aff = {(t, a, b, r, tema): (n, pct) for t, a, b, r, tema, n, pct in
           con.execute("SELECT soggetto_tipo, a_id, b_id, ramo, tema_id, n_votazioni, pct_concordanza FROM affinita").fetchall()}
    assert aff[("gruppo", "g1", "g4", "camera", None)] == (3, pytest.approx(200 / 3))  # v4: non_votante fuori
    assert aff[("gruppo", "g4", "g1", "camera", None)] == aff[("gruppo", "g1", "g4", "camera", None)]
    assert aff[("gruppo", "g1", "g1", "camera", None)] == (3, 100)
    assert aff[("gruppo", "g4", "g4", "camera", None)] == (4, 100)
    assert aff[("gruppo", "g1", "g4", "camera", "sanita")] == (1, 100)
    assert aff[("gruppo", "g1", "g4", "camera", "lavoro-welfare")] == (1, 0)
    assert aff[("partito", "fdi", "pd", "parlamento", None)] == (3, pytest.approx(200 / 3))
    assert not any(k[0] == "gruppo" and k[3] == "parlamento" for k in aff)
    assert all(n > 0 for n, _ in aff.values())
    chiavi = list(con.execute("SELECT soggetto_tipo, a_id, b_id, ramo, tema_id FROM affinita").fetchall())
    assert len(chiavi) == len(set(chiavi))


def test_statistiche_parlamento_somma_i_rami(con_partiti):
    con = con_partiti
    _persona(con, "p", "camera")
    _persona(con, "p", "senato")
    _votazione(con, "c1")
    _voto(con, "c1", "p", "favorevole", "g1")
    _votazione(con, "s1", ramo="senato")
    _voto(con, "s1", "p", "assente", "g3")
    _votazione(con, "s2", ramo="senato")
    _voto(con, "s2", "p", "missione", "g3")
    metrics.esegui(con)
    s = _stat(con, "p", "parlamento")
    assert (s["n_votazioni"], s["n_presenze"], s["n_assenze"], s["n_missioni"], s["pct_presenza"]) == (3, 1, 1, 1, 50)
    assert _stat(con, "p", "camera")["n_votazioni"] == 1


def test_presidente_di_assemblea_null_anche_in_parlamento(con):
    _persona(con, "presidente_camera")
    con.execute("""INSERT INTO presidenza_assemblea_manuale (persona_id, ramo, data_inizio, fonte_uri)
                   VALUES ('presidente_camera', 'camera', DATE '2022-10-19', 'test://')""")
    metrics.esegui(con)
    s = _stat(con, "presidente_camera", "parlamento")
    assert s["motivo"] == "presidenza_assemblea" and s["n_votazioni"] is None and s["pct_presenza"] is None
    assert s["pct_presenza_mis"] is None and s["pct_missioni"] is None  # D-138 D: NULL, mai 0


def test_invarianti_profilo_e_affinita(con_partiti):
    """Percentuali tra 0 e 100, somma delle quote = 100 ± 0,1, nessuna riga a zero votazioni."""
    con = con_partiti
    import random
    rnd = random.Random(19)
    espressioni = ["favorevole", "contrario", "astenuto", "non_votante", "assente", "missione"]
    for i in range(30):
        _votazione(con, f"v{i}", ramo="camera" if i % 3 else "senato")
        _tema(con, f"v{i}", tema=rnd.choice(["sanita", "lavoro-welfare"]), principale=i % 4 == 0)
        for g in (["g1", "g4", "g5"] if i % 3 else ["g3"]):
            _gruppo_al_voto(con, f"v{i}", [rnd.choice(espressioni) for _ in range(6)], gruppo=g, prefisso=f"{g}")
    metrics.esegui(con)
    righe = con.execute("""SELECT soggetto_tipo, n_votazioni, pct_favorevole, pct_contrario, pct_astenuto, pct_assente,
                                  pct_non_votante, coalesce(pct_diviso, 0), pct_con_maggioranza_governo
                           FROM profilo_tema""").fetchall()
    assert righe
    for tipo, n, *quote, magg in righe:
        assert n > 0
        assert sum(quote) == pytest.approx(100, abs=0.1)
        assert all(0 <= q <= 100 for q in quote) and (magg is None or 0 <= magg <= 100)
    assert con.execute("""SELECT count(*) FROM affinita
                          WHERE n_votazioni <= 0 OR pct_concordanza NOT BETWEEN 0 AND 100""").fetchone()[0] == 0
    assert con.execute("""SELECT count(*) FROM affinita a JOIN affinita b
                            ON (b.soggetto_tipo, b.a_id, b.b_id, b.ramo) = (a.soggetto_tipo, a.b_id, a.a_id, a.ramo)
                           AND b.tema_id IS NOT DISTINCT FROM a.tema_id
                          WHERE (a.n_votazioni, a.pct_concordanza) <> (b.n_votazioni, b.pct_concordanza)""").fetchone()[0] == 0
    assert con.execute("SELECT count(*) FROM affinita WHERE a_id = b_id AND pct_concordanza <> 100").fetchone()[0] == 0


def test_soggetto_senza_votazioni_nessuna_metrica_a_zero(con_partiti):
    con = con_partiti
    _persona(con, "nuovo")
    metrics.esegui(con)
    assert con.execute("SELECT count(*) FROM profilo_tema").fetchone()[0] == 0
    assert con.execute("SELECT count(*) FROM affinita").fetchone()[0] == 0
    for ramo in ("camera", "parlamento"):
        s = _stat(con, "nuovo", ramo)
        assert s["pct_presenza"] is None and s["pct_presenza_mis"] is None and s["pct_all"] is None
        assert s["pct_missioni"] is None
