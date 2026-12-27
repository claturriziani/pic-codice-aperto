"""Controlli preliminari sui voti Openpolis delle votazioni D-27."""

from verifica_openpolis import verifica_voti_openpolis

PERSONE = {"op1": "anna-rossi", "op2": "luca-bianchi", "op3": "sara-verdi", "op4": "marco-neri"}
VOTI = [("op1", "favorevole"), ("op2", "favorevole"), ("op3", "contrario"), ("op4", "assente")]


def test_votazione_coerente_si_carica():
    assert verifica_voti_openpolis(VOTI, PERSONE, (2, 1, 0)) == []


def test_resoconto_coerente_si_carica():
    assert verifica_voti_openpolis(VOTI, PERSONE, (2, 1, 0), totali_resoconto=(2, 1, 0)) == []


def test_persona_non_abbinata_blocca():
    errori = verifica_voti_openpolis(VOTI + [("op9", "astenuto")], PERSONE, (2, 1, 1))
    assert len(errori) == 1 and "non abbinate" in errori[0] and "op9" in errori[0]


def test_persona_ripetuta_blocca():
    errori = verifica_voti_openpolis(VOTI + [("op1", "contrario")], PERSONE, (2, 2, 0))
    assert any("più di un voto" in e for e in errori)


def test_somma_diversa_dai_totali_dichiarati_blocca():
    errori = verifica_voti_openpolis(VOTI, PERSONE, (3, 1, 0))
    assert errori == ["somma dei voti F/C/A (2, 1, 0) diversa dai totali dichiarati (3, 1, 0)"]


def test_totali_diversi_dal_resoconto_bloccano():
    """Caso della fiducia del 2024-12-10: i totali Openpolis devono coincidere con il resoconto (196/103/4)."""
    errori = verifica_voti_openpolis(VOTI, PERSONE, (2, 1, 0), totali_resoconto=(2, 1, 1))
    assert any("resoconto ufficiale" in e for e in errori)


def test_nessun_voto_blocca():
    assert verifica_voti_openpolis([], PERSONE, (0, 0, 0)) == ["nessun voto nominale"]
