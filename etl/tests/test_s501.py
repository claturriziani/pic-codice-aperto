"""S5-01: campione del controllo manuale (T5.2) e campione dei link alla fonte."""

import random
from datetime import date

import controllo_manuale
import verifica_link
import db


def _righe(n):
    return [{"id": f"v{i}", "data": date(2023 + i % 3, 1, 1), "tipo": ("finale", "articolo")[i % 2]} for i in range(n)]


def test_stratificato_copre_anni_e_tipi_ed_e_riproducibile():
    a = controllo_manuale._stratificato(_righe(60), 6, random.Random(51))
    b = controllo_manuale._stratificato(_righe(60), 6, random.Random(51))
    assert a == b and len(a) == 6
    assert len({(r["data"].year, r["tipo"]) for r in a}) == 6


def test_stratificato_con_poche_righe_non_inventa():
    assert len(controllo_manuale._stratificato(_righe(3), 10, random.Random(1))) == 3


def test_campioni_su_db_di_prova(tmp_path):
    con = db.connect(tmp_path / "t.duckdb")
    db.init_db(con)
    con.execute("INSERT INTO persona (id, nome, cognome) VALUES ('p', 'N', 'C')")
    for ramo in ("camera", "senato"):
        for i in range(30):
            vid = f"{ramo}_{i}"
            con.execute("""INSERT INTO votazione (id, ramo, data, oggetto, tipo, modalita, favorevoli, contrari, astenuti,
                           is_principale, fonte_id, fonte_uri)
                           VALUES (?, ?, ?, 'o', ?, 'nominale', 1, 0, 0, ?, ?, ?)""",
                        [vid, ramo, date(2023 + i % 3, 2, 1), ("finale", "articolo")[i % 2], i < 8,
                         f"{ramo}_sparql", f"https://example.invalid/{vid}"])
            con.execute("INSERT INTO voto (votazione_id, persona_id, espressione, stato_gruppo) VALUES (?, 'p', 'favorevole', 'nessun_gruppo_registrato')", [vid])
    righe = controllo_manuale.campione(con, 51)
    assert len(righe) == 30
    for ramo in ("camera", "senato"):
        del_ramo = [r for r in righe if r["ramo"] == ramo]
        assert len(del_ramo) == 15 and sum(r["principale"] for r in del_ramo) == 5
    assert all(r["favorevoli"] == 1 and r["favorevoli_fonte"] == 1 for r in righe)
    link = verifica_link.campione(con, 10, 51)
    assert len(link) == 6  # 3 + 3 votazioni; nessun atto nel DB di prova
    con.close()


def test_valori_non_validi_nel_payload():
    import export_sito
    assert export_sito.valori_non_validi({"a": [{"pct_presenza": 50.0, "n": 3}]}) == []
    assert export_sito.valori_non_validi({"a": [{"pct_presenza": 100.01}]}) == [".a[0].pct_presenza=100.01"]
    assert export_sito.valori_non_validi({"x": float("nan")}) == [".x=nan"]
    assert export_sito.valori_non_validi({"pct_x": None}) == []  # null = dato non disponibile, ammesso
