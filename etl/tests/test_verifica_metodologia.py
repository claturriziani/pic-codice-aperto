"""Verifica della metodologia: la query parametrica delle posizioni e il confronto voto per voto."""

import pytest

import db
import metrics
import verifica_metodologia as vm
from tests.test_metrics import CASI, _gruppo_al_voto, _votazione


@pytest.fixture
def con(tmp_path):
    c = db.connect(tmp_path / "test.duckdb")
    db.init_db(c)
    c.execute("DELETE FROM presidenza_assemblea_manuale")
    c.execute("DELETE FROM periodo_senza_gruppo")
    c.execute("INSERT INTO gruppo (id, ramo, nome_ufficiale) VALUES ('g1', 'camera', 'Gruppo 1')")
    yield c
    c.close()


CASI_SOGLIE = {
    **CASI,
    "f46_c40": ["favorevole"] * 46 + ["contrario"] * 40 + ["astenuto"] * 14,
    "f52_c40": ["favorevole"] * 52 + ["contrario"] * 40 + ["astenuto"] * 8,
    "distacco_7": ["favorevole"] * 45 + ["contrario"] * 38 + ["astenuto"] * 17,
    "distacco_12": ["favorevole"] * 46 + ["contrario"] * 34 + ["astenuto"] * 20,
    "presenti_18": ["favorevole"] * 18 + ["assente"] * 82,
    "presenti_22": ["favorevole"] * 22 + ["assente"] * 78,
}


@pytest.mark.parametrize("soglie", [{}, *vm.VARIANTI.values()])
def test_query_parametrica_coincide_con_la_funzione_pura(con, soglie):
    for nome, espressioni in CASI_SOGLIE.items():
        _votazione(con, nome)
        _gruppo_al_voto(con, nome, espressioni, prefisso=nome)
    ottenute = dict(con.execute(
        f"SELECT votazione_id, posizione FROM ({metrics.sql_posizioni_gruppo(**soglie)})").fetchall())
    for nome, espressioni in CASI_SOGLIE.items():
        n = {k: espressioni.count(k) for k in ("favorevole", "contrario", "astenuto", "non_votante", "missione")}
        attesa = metrics.posizione(n["favorevole"], n["contrario"], n["astenuto"], n["non_votante"],
                                   len(espressioni), n["missione"], **soglie)
        assert ottenute[nome] == attesa, (nome, soglie)


def test_le_varianti_cambiano_i_casi_al_confine(con):
    for nome in ("f46_c40", "distacco_7", "distacco_12", "presenti_18", "presenti_22"):
        _votazione(con, nome)
        _gruppo_al_voto(con, nome, CASI_SOGLIE[nome], prefisso=nome)

    def pos(**s):
        return dict(con.execute(f"SELECT votazione_id, posizione FROM ({metrics.sql_posizioni_gruppo(**s)})").fetchall())

    base = pos()
    assert base["f46_c40"] == "diviso" and pos(soglia_maggioranza=0.45)["f46_c40"] == "favorevole"
    assert base["distacco_7"] == "diviso" and pos(soglia_divario=0.05)["distacco_7"] == "favorevole"
    assert base["distacco_12"] == "favorevole" and pos(soglia_divario=0.15)["distacco_12"] == "diviso"
    assert base["presenti_18"] == "assente" and pos(soglia_presenza=0.15)["presenti_18"] == "favorevole"
    assert base["presenti_22"] == "favorevole" and pos(soglia_presenza=0.25)["presenti_22"] == "assente"


def test_la_base_coincide_con_posizione_gruppo(con):
    for nome, espressioni in CASI.items():
        _votazione(con, nome)
        _gruppo_al_voto(con, nome, espressioni, prefisso=nome)
    metrics.esegui(con)
    diverse = con.execute(f"""SELECT count(*) FROM ({metrics.sql_posizioni_gruppo()}) b
                              FULL JOIN posizione_gruppo p USING (votazione_id, gruppo_id)
                              WHERE b.posizione IS DISTINCT FROM p.posizione""").fetchone()[0]
    assert diverse == 0


def test_confronta_voti():
    nostri = {"a": "favorevole", "b": "contrario", "c": "assente"}
    openpolis = {"a": "favorevole", "b": "assente", "d": "assente"}
    assert vm.confronta_voti(nostri, openpolis) == [
        ("b", "contrario", "assente"), ("c", "assente", vm.NESSUNA_RIGA), ("d", vm.NESSUNA_RIGA, "assente")]


def test_mappa_voti_openpolis_completa():
    assert set(vm.VOTI_OPENPOLIS.values()) <= {"favorevole", "contrario", "astenuto", "assente", "missione",
                                               "presidente", "non_votante", "voto_segreto"}


def test_paragrafo_soglie(con):
    _votazione(con, "v1")
    con.execute("INSERT INTO gruppo (id, ramo, nome_ufficiale) VALUES ('g2', 'senato', 'Per le Autonomie'), "
                "('g3', 'camera', 'MISTO')")

    def riga(variante, ramo, gruppo, posizioni, cambiate, delta=0.0):
        return {"variante": variante, "ramo": ramo, "gruppo_id": gruppo, "posizioni": posizioni,
                "cambiate": cambiate, "allineamento_delta": delta}

    righe = []
    for i, v in enumerate(vm.VARIANTI):
        righe += [riga(v, "camera", "TOTALE", 1000, 9 - i, -0.11 if i == 0 else 0.0),
                  riga(v, "senato", "TOTALE", 500, 1, 0.05),
                  riga(v, "camera", "g3", 100, 8 if i == 0 else 0), riga(v, "senato", "g2", 100, 1)]
    testo = vm.paragrafo_soglie(con, righe)
    assert "1.500 posizioni di gruppo" in testo
    assert "tra lo 0,33% e lo 0,67% delle posizioni dei due rami insieme" in testo
    assert "Alla Camera la variante con più cambiamenti (maggioranza 45%) cambia lo 0,9% delle posizioni del ramo" in testo
    assert "al massimo di 0,11 punti" in testo
    assert "solo nei gruppi Misto della Camera (fino all'8,0% delle sue posizioni)." in testo
    assert "Autonomie" not in testo  # 1% non supera la soglia del paragrafo
