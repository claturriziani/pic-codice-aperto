"""Contatori degli atti presentati nel profilo (D-124 regola del ramo, D-125 firme ritirate; superano in parte D-120)."""

import pytest

import db
import export_sito


@pytest.fixture
def con(tmp_path):
    c = db.connect(tmp_path / "test.duckdb")
    db.init_db(c)
    # d1 deputato, s1 senatore senza ritiri, s2 senatore con una firma ritirata
    for pid, ramo in [("d1", "camera"), ("s1", "senato"), ("s2", "senato")]:
        c.execute("INSERT INTO persona (id, nome, cognome) VALUES (?, 'Nome', ?)", [pid, pid.upper()])
        c.execute("INSERT INTO mandato (id, persona_id, ramo, tipo, data_inizio) VALUES (?, ?, ?, 'elettivo', DATE '2022-10-13')",
                  [f"m_{pid}", pid, ramo])
    atti = [("camera_ac_1", "camera", "100"), ("senato_ddl_1", "senato", "100"), ("senato_ddl_2", "senato", None),
            ("senato_ddl_3", "senato", None)]
    for aid, ramo, prov in atti:
        c.execute("""INSERT INTO atto (id, ramo, tipo, titolo, data_presentazione, iniziativa, id_ddl_senato)
                     VALUES (?, ?, 'ddl', 't', DATE '2023-01-10', 'parlamentare', ?)""", [aid, ramo, prov])
    firme = [
        # stesso progetto (id_ddl_senato 100): firmato da d1 alla Camera e, nei dati del Senato, nella lettura al Senato
        ("camera_ac_1", "d1", "primo_firmatario", None),
        ("senato_ddl_1", "d1", "primo_firmatario", None),
        # d1 su un atto solo del Senato
        ("senato_ddl_2", "d1", "cofirmatario", None),
        ("senato_ddl_1", "s1", "cofirmatario", None),
        ("senato_ddl_2", "s1", "primo_firmatario", None),
        ("senato_ddl_2", "s2", "cofirmatario", None),
        ("senato_ddl_3", "s2", "cofirmatario", "2023-03-01"),
    ]
    for aid, pid, tipo, ritiro in firme:
        c.execute("INSERT INTO firma_atto (atto_id, persona_id, tipo, data_ritiro) VALUES (?, ?, ?, ?)",
                  [aid, pid, tipo, ritiro])
    yield c
    c.close()


def test_deputato_non_conta_le_firme_sugli_atti_del_senato(con):
    n = export_sito.conteggio_firme(con)
    assert n.get(("d1", "cofirmatario"), 0) == 0


def test_deputato_che_firma_lo_stesso_progetto_nei_due_rami_conta_una_volta(con):
    n = export_sito.conteggio_firme(con)
    assert n[("d1", "primo_firmatario")] == 1


def test_senatore_senza_firme_ritirate_non_cambia(con):
    n = export_sito.conteggio_firme(con)
    assert n[("s1", "primo_firmatario")] == 1 and n[("s1", "cofirmatario")] == 1


def test_firma_ritirata_non_si_conta(con):
    n = export_sito.conteggio_firme(con)
    assert n[("s2", "cofirmatario")] == 1
    # la firma ritirata resta nella tabella (e nel dataset aperto) con la data del ritiro
    assert con.execute("SELECT count(*) FROM firma_atto WHERE data_ritiro IS NOT NULL").fetchone()[0] == 1


def test_persona_senza_firme_valide_vale_zero_nel_profilo(con):
    n = export_sito.conteggio_firme(con)
    assert ("d1", "cofirmatario") not in n  # l'export scrive 0: valore verificato, non dato mancante


def test_persone_con_firme_valide_uguali_tra_controllo_ed_export(con):
    """S5-01: il controllo atti_zero usa la stessa regola dei contatori del profilo."""
    import checks
    da_export = {pid for (pid, _), n in export_sito.conteggio_firme(con).items() if n}
    da_controllo = {r[0] for r in con.execute(checks.SQL_FIRME_VALIDE_PERSONE).fetchall()}
    assert da_export == da_controllo


def test_atti_zero_warning_senza_riscontro_info_con_incarico_di_governo(con):
    import checks
    for pid, ramo in [("z1", "senato"), ("z2", "senato")]:
        con.execute("INSERT INTO persona (id, nome, cognome) VALUES (?, 'Nome', ?)", [pid, pid.upper()])
        con.execute("INSERT INTO mandato (id, persona_id, ramo, tipo, data_inizio) VALUES (?, ?, ?, 'elettivo', DATE '2022-10-13')",
                    [f"m_{pid}", pid, ramo])
    con.execute("INSERT INTO incarico (id, persona_id, tipo, organo, ruolo, data_inizio) "
                "VALUES ('gov_z2', 'z2', 'governo', 'Ministero di prova', 'ministro', DATE '2022-10-22')")
    checks.controllo_atti_zero(con, "r1")
    righe = dict(con.execute("SELECT oggetto_id, gravita FROM controllo_qualita WHERE controllo = 'atti_zero'").fetchall())
    # s2 ha una firma valida (oltre a quella ritirata): non compare
    assert righe == {"z1": "warning", "z2": "info"}


def test_elenco_primo_firmatario_lungo_quanto_il_contatore(con):
    """S5-01 (punto 1): l'elenco del profilo usa le stesse firme valide del contatore."""
    righe = con.execute("""SELECT f.persona_id, count(*) FROM firma_atto f JOIN atto a ON a.id = f.atto_id
                           WHERE f.tipo = 'primo_firmatario' AND f.data_ritiro IS NULL
                             AND EXISTS (SELECT 1 FROM mandato m WHERE m.persona_id = f.persona_id AND m.ramo = a.ramo)
                           GROUP BY 1""").fetchall()
    n = export_sito.conteggio_firme(con)
    assert {pid: k for pid, k in righe} == {pid: k for (pid, t), k in n.items() if t == "primo_firmatario"}
