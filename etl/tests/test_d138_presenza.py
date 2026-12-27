"""D-138 D: presenza a tre valori sul DB e sull'export reali.

(1) presenza con le missioni escluse (invariata), (2) presenza su tutte le votazioni (`pct_presenza_missioni_assenze`,
presenze / votazioni), (3) votazioni in missione (`pct_missioni`, missioni / votazioni). (2) + assenze su tutte + (3) = 100.
"""

import json

import pytest

import config
import db


@pytest.fixture(scope="module")
def dbreale():
    if not config.DB_PATH.exists():
        pytest.skip("DB non presente")
    c = db.connect(read_only=True)
    colonne = {r[0] for r in c.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'statistiche_persona'").fetchall()}
    if "pct_missioni" not in colonne or not c.execute("SELECT count(*) FROM statistiche_persona").fetchone()[0]:
        c.close()
        pytest.skip("step metriche non eseguito con D-138 D")
    yield c
    c.close()


def test_tre_valori_sommano_a_100(dbreale):
    assert not dbreale.execute("""SELECT count(*) FROM statistiche_persona WHERE n_votazioni > 0 AND
        abs(pct_presenza_missioni_assenze + 100.0 * n_assenze / n_votazioni + pct_missioni - 100) > 1e-9""").fetchone()[0]
    # stesse votazioni della presenza attuale: presenze + assenze + missioni = votazioni del mandato
    assert not dbreale.execute("""SELECT count(*) FROM statistiche_persona
        WHERE n_presenze + n_assenze + n_missioni <> n_votazioni""").fetchone()[0]


def test_null_solo_senza_votazioni(dbreale):
    """NULL dove la presenza attuale è NULL per motivi diversi da «tutti in missione» (presidenza, nessuna votazione)."""
    righe = dbreale.execute("""SELECT persona_id, ramo, n_votazioni, motivo_non_calcolato, pct_presenza_missioni_assenze,
                                      pct_missioni FROM statistiche_persona
                               WHERE pct_missioni IS NULL OR pct_presenza_missioni_assenze IS NULL""").fetchall()
    for pid, ramo, n, motivo, su_tutte, missioni in righe:
        assert not n, (pid, ramo)
        assert su_tutte is None and missioni is None, (pid, ramo)
    assert all(r[3] == "presidenza_assemblea" for r in righe if r[2] is None)


def test_napolitano_presenza_su_tutte_0_missioni_100(dbreale):
    for ramo in ("senato", "parlamento"):
        r = dbreale.execute("""SELECT n_votazioni, n_missioni, pct_presenza, pct_presenza_missioni_assenze, pct_missioni
                               FROM statistiche_persona WHERE persona_id = 'giorgio-napolitano' AND ramo = ?""",
                            [ramo]).fetchone()
        assert r is not None, ramo
        n, mis, pres, su_tutte, pct_mis = r
        assert n > 0 and n == mis, ramo
        assert pres is None and su_tutte == 0 and pct_mis == 100, ramo


def test_caso_normale_dai_voti(dbreale):
    """Alberto Stefani, Camera (verificato a mano il 16/11/2026, DATA_NOTES): conteggi rifatti dalla tabella `voto` con le
    esclusioni della presenza (nessuna presidenza di Assemblea per questa persona) e le tre percentuali dalle formule."""
    conta = dict(dbreale.execute("""
        SELECT v.espressione, count(*) FROM voto v JOIN votazione z ON z.id = v.votazione_id
        WHERE v.persona_id = 'alberto-stefani' AND z.ramo = 'camera'
          AND z.modalita IN ('nominale', 'appello', 'segreta')
          AND z.tipo NOT IN ('verifica_numero_legale', 'controprova')
        GROUP BY ALL""").fetchall())
    if not conta:
        pytest.skip("persona non presente nel DB")
    n = sum(conta.values())
    mis, ass = conta.get("missione", 0), conta.get("assente", 0)
    pres = n - mis - ass
    r = dbreale.execute("""SELECT n_votazioni, n_presenze, n_assenze, n_missioni, pct_presenza,
                                  pct_presenza_missioni_assenze, pct_missioni
                           FROM statistiche_persona WHERE persona_id = 'alberto-stefani' AND ramo = 'camera'""").fetchone()
    assert r[:4] == (n, pres, ass, mis)
    assert r[4] == pytest.approx(100 * pres / (n - mis))
    assert r[5] == pytest.approx(100 * pres / n)
    assert r[6] == pytest.approx(100 * mis / n)


def test_export_profilo_ed_elenco():
    indice = config.SITE_DIR / "parlamentari" / "index.json"
    if not indice.exists():
        pytest.skip("export del sito non presente")
    voci = {v["id"]: v for v in json.loads(indice.read_text(encoding="utf-8"))["parlamentari"]}
    if "pct_missioni" not in next(iter(voci.values())):
        pytest.skip("export locale precedente a D-138 D")
    nap = voci["giorgio-napolitano"]
    assert (nap["pct_presenza"], nap["pct_presenza_missioni_assenze"], nap["pct_missioni"]) == (None, 0, 100)
    profilo = json.loads((config.SITE_DIR / "parlamentari" / "giorgio-napolitano.json").read_text(encoding="utf-8"))
    sp = next(s for s in profilo["statistiche"] if s["ramo"] == "parlamento")
    assert (sp["pct_presenza_missioni_assenze"], sp["pct_missioni"]) == (nap["pct_presenza_missioni_assenze"], 100)
