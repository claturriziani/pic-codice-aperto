"""Procedura notturna (PIPE, D-29, D-131): tentativi, contatori delle notti, rotazione del Senato, finestre degli atti,
scelte editoriali in attesa. Nessuna rete."""

from datetime import date

import duckdb
import pytest

import config
import extract_atti
import notte
import scelte_editoriali
import sparql_client
import step_atti_cache


def test_tentativi_d29_riprova_poi_riesce():
    attese, chiamate = [], []

    def fn():
        chiamate.append(1)
        if len(chiamate) < 3:
            raise sparql_client.SparqlError("HTTP 502")
        return "ok"

    res, errori = notte.con_tentativi("camera", fn, attesa=1200, extra=2, dormi=attese.append)
    assert res == "ok" and len(errori) == 2 and attese == [1200, 1200]


def test_tentativi_d29_fonte_giu_restituisce_none():
    attese = []

    def fn():
        raise sparql_client.WafBloccoError("HTTP 403")

    res, errori = notte.con_tentativi("senato", fn, attesa=5, extra=2, dormi=attese.append)
    assert res is None and len(errori) == 3 and attese == [5, 5]


def test_tentativi_errore_non_di_fonte_non_si_ritenta():
    attese = []

    def fn():
        raise ValueError("valore non mappato")

    with pytest.raises(ValueError):
        notte.con_tentativi("camera", fn, attesa=5, extra=2, dormi=attese.append)
    assert attese == []


def test_contatori_tre_notti_senza_aggiornamento():
    stato = notte.leggi_stato(config.ROOT / "inesistente.json")
    oggi = date(2026, 11, 12)
    assert notte.aggiorna_contatori(stato, {"camera": False, "senato": True}, oggi) == []
    assert notte.aggiorna_contatori(stato, {"camera": False, "senato": True}, oggi) == []
    assert notte.aggiorna_contatori(stato, {"camera": False, "senato": True}, oggi) == ["camera"]
    assert stato["notti_senza_aggiornamento"] == {"camera": 3, "senato": 0}
    assert stato["ultimo_aggiornamento"]["senato"] == "2026-11-12"
    notte.aggiorna_contatori(stato, {"camera": True}, oggi)
    assert stato["notti_senza_aggiornamento"]["camera"] == 0


def test_rotazione_senato():
    oggi = date(2026, 11, 15)
    assert notte.prossimo_anno_senato(None, oggi) == 2022
    assert notte.prossimo_anno_senato(2022, oggi) == 2023
    assert notte.prossimo_anno_senato(2026, oggi) == 2022


def test_atti_camera_finestre_allineate_alla_lettura():
    """Le finestre riscaricate la domenica coincidono con quelle che camera_da_cache legge fino allo stesso giorno."""
    oggi = date(2026, 11, 15)
    da = step_atti_cache.inizio_aggiornamento(oggi, 60)
    assert da == date(2026, 9, 1)
    lette = step_atti_cache.mesi(config.DATA_INIZIO_LEGISLATURA, oggi)
    riscaricate = step_atti_cache.mesi(da, oggi)
    assert riscaricate == [f for f in lette if f[0] >= da]


def test_atti_camera_cache_fino_da_file(tmp_path, monkeypatch):
    f = tmp_path / "atti_cache_fino.txt"
    monkeypatch.setattr(config, "ATTI_CAMERA_FINO_FILE", f)
    assert config.atti_camera_cache_fino() == config.ATTI_CAMERA_CACHE_FINO
    f.write_text("2026-11-15\n")
    assert config.atti_camera_cache_fino() == date(2026, 11, 15)


def test_senato_aggiorna_solo_le_finestre_recenti(monkeypatch):
    chiamate = []

    def finta(fonte, q, refresh=False):
        chiamate.append((q.splitlines()[0][:40], refresh, "2026-10-01" in q or "2026-01-01" in q))
        return []

    monkeypatch.setattr(sparql_client, "query", finta)
    monkeypatch.setattr(extract_atti, "leggi_query", lambda ramo, file: f"# {file}\n{{da}} {{a}}")
    extract_atti.senato(a=date(2026, 12, 31), aggiorna={"votazioni_atti.rq": date(2026, 10, 1), "ddl.rq": date(2026, 10, 1)})
    rif = [(q, r, recente) for q, r, recente in chiamate if r]
    assert {q for q, _, _ in rif} == {"# ddl.rq", "# votazioni_atti.rq"}
    assert all(recente for q, _, recente in rif if q == "# votazioni_atti.rq")
    assert sum(1 for q, _, _ in rif if q == "# votazioni_atti.rq") == 1  # solo il 2026
    assert not any(r for q, r, _ in chiamate if q in ("# ddl_firmatari.rq", "# documenti.rq"))


@pytest.fixture
def db_scelte():
    con = duckdb.connect()
    con.execute("CREATE TABLE votazione (id TEXT, data DATE, ramo TEXT, tipo TEXT, oggetto TEXT, fonte_uri TEXT, is_principale BOOLEAN)")
    con.execute("CREATE TABLE votazione_tema (votazione_id TEXT, provvedimento_id TEXT)")
    con.execute("CREATE TABLE provvedimento_tema (provvedimento_id TEXT, tema_id TEXT, stato TEXT, motivo_nullo TEXT, commissioni TEXT, candidati TEXT)")
    con.execute("CREATE TABLE atto (id_ddl_senato TEXT, titolo TEXT, fonte_uri TEXT)")
    con.execute("CREATE TABLE partito (id TEXT, nome TEXT)")
    con.execute("CREATE TABLE partito_governo (partito_id TEXT, data_inizio DATE, data_fine DATE)")
    con.execute("CREATE TABLE gruppo (id TEXT, nome_ufficiale TEXT)")
    con.execute("CREATE TABLE voto_partito (votazione_id TEXT, persona_id TEXT, gruppo_id TEXT, componente TEXT, stato_partito TEXT, partito_id TEXT)")
    con.execute("CREATE TABLE votazione_principale (votazione_id TEXT, provvedimento_id TEXT)")
    con.execute("CREATE TABLE scheda_editoriale (provvedimento_id TEXT, stato TEXT)")
    con.execute("CREATE TABLE controllo_qualita (run_id TEXT, controllo TEXT, oggetto_id TEXT, gravita TEXT, dettaglio TEXT)")
    con.execute("""INSERT INTO controllo_qualita VALUES
        ('r1', 'membri_votazione', 'v9', 'warning', 'DA CONTROLLARE: vecchio run'),
        ('r2', 'membri_votazione', 'v1', 'warning', 'DA CONTROLLARE: camera: 3 voti, 4 membri'),
        ('r2', 'membri_votazione', 'v2', 'warning', 'camera: scarto descritto in DATA_NOTES')""")
    con.execute("""INSERT INTO votazione VALUES
        ('v1', '2026-10-20', 'senato', 'finale', 'Votazione finale', 'http://dati.senato.it/votazione/19-1-1', TRUE),
        ('v2', '2026-10-01', 'senato', 'finale', 'Votazione finale', 'http://dati.senato.it/votazione/19-1-2', TRUE),
        ('f1', '2026-10-21', 'camera', 'fiducia', 'Fiducia', 'http://dati.camera.it/ocd/votazione.rdf/vs19_1_1', FALSE),
        ('v3', '2026-10-22', 'senato', 'finale', 'Votazione finale', 'http://dati.senato.it/votazione/19-1-3', FALSE),
        ('v4', '2026-10-23', 'senato', 'finale', 'Votazione finale', 'http://dati.senato.it/votazione/19-1-4', FALSE)""")
    con.execute("INSERT INTO votazione_tema VALUES ('v1', '900'), ('v2', '800'), ('v3', '901'), ('v4', '902')")
    con.execute("""INSERT INTO provvedimento_tema VALUES ('900', NULL, 'non_assegnato', 'nessuna_commissione', NULL, NULL),
                   ('800', NULL, 'non_assegnato', 'nessuna_commissione', NULL, NULL),
                   ('901', 'lavoro-welfare', 'da_revisionare', NULL, '10ª', 'lavoro-welfare:0; sanita:0'),
                   ('902', 'sanita', 'assegnato', NULL, '10ª', 'sanita:1')""")
    con.execute("INSERT INTO atto VALUES ('900', 'Conversione del decreto', 'http://dati.senato.it/ddl/900')")
    con.execute("INSERT INTO partito VALUES ('scn', 'Sud chiama Nord'), ('fdi', 'Fratelli d''Italia')")
    con.execute("INSERT INTO partito_governo VALUES ('fdi', '2022-10-22', NULL)")
    con.execute("INSERT INTO gruppo VALUES ('camera_gr1', 'MISTO')")
    con.execute("""INSERT INTO voto_partito VALUES ('f1', 'a', 'camera_gr1', 'MISTO-SCN', 'partito', 'scn'),
                   ('f1', 'b', 'camera_fdi', NULL, 'partito', 'fdi'), ('f1', 'c', 'camera_gr1', 'MISTO-NUOVA', NULL, NULL)""")
    con.execute("INSERT INTO votazione_principale VALUES ('v1', '900'), ('v2', '800')")
    return con


def test_scelte_editoriali(db_scelte):
    casi = scelte_editoriali.raccogli(db_scelte, date(2026, 10, 15))
    # 800 è prima della data; 901 ha due temi possibili (tema provvisorio, stato da_revisionare); 902 è assegnato
    assert [r["provvedimento_id"] for r in casi["provvedimenti_senza_tema"]] == ["900", "901"]
    assert casi["provvedimenti_senza_tema"][1]["motivo"] == "piu_candidati"
    assert casi["provvedimenti_senza_tema"][1]["candidati"] == "lavoro-welfare:0; sanita:0"
    assert casi["provvedimenti_senza_tema"][0]["titolo"] == "Conversione del decreto"
    assert [r["partito_id"] for r in casi["fiducie_senza_posizione"]] == ["scn"]
    assert [(r["gruppo_id"], r["componente"]) for r in casi["gruppi_senza_partito"]] == [("camera_gr1", "MISTO-NUOVA")]
    assert [r["provvedimento_id"] for r in casi["principali_senza_scheda"]] == ["900"]
    md = scelte_editoriali.markdown(casi, date(2026, 10, 15), "12/11/2026 05:00")
    # D-168: solo le righe «DA CONTROLLARE» dell'ultimo run dei controlli
    assert casi["da_controllare"] == [{"controllo": "membri_votazione", "oggetto_id": "v1", "dettaglio": "camera: 3 voti, 4 membri"}]
    assert "**Casi in attesa: 6**" in md and "provvedimenti_senza_tema:901" in scelte_editoriali.chiavi(casi)
    assert "| 901 |" in md and "piu_candidati" in md and "http://dati.senato.it/ddl/900" in md
    assert "## 5. Da controllare" in md and "da_controllare:membri_votazione/v1" in scelte_editoriali.chiavi(casi)
    assert "fiducie_senza_posizione:scn" in scelte_editoriali.chiavi(casi)


def test_documenti_senato_a_pagine(monkeypatch):
    pagine = {"0": [{}] * extract_atti.DOCUMENTI_PAGINA, "5000": [{}] * 3}

    def finta(fonte, q, refresh=False):
        if q.startswith("# documenti.rq"):
            return pagine[q.split("OFFSET ")[1].strip()]
        return []

    monkeypatch.setattr(sparql_client, "query", finta)
    monkeypatch.setattr(extract_atti, "leggi_query",
                        lambda ramo, file: f"# {file}\n{{da}} {{a}} LIMIT {{limit}} OFFSET {{offset}}")
    out = extract_atti.senato(a=date(2026, 12, 31))
    assert len(out["documenti"]) == extract_atti.DOCUMENTI_PAGINA + 3


def test_variazioni_anagrafica_d133():
    """Le variazioni dell'anagrafica vanno nel riepilogo invece di bloccare (D-133)."""
    con = duckdb.connect()
    con.execute("CREATE TABLE persona (id TEXT)")
    con.execute("""CREATE TABLE mandato (persona_id TEXT, ramo TEXT, tipo TEXT, data_inizio DATE, data_fine DATE,
                   collegio TEXT, sistema TEXT, fonte_uri TEXT)""")
    con.execute("CREATE TABLE gruppo (id TEXT, ramo TEXT, nome_ufficiale TEXT)")
    con.execute("CREATE TABLE adesione_gruppo (gruppo_id TEXT, componente TEXT, data_fine DATE)")
    con.execute("INSERT INTO persona VALUES ('a'), ('b')")
    con.execute("INSERT INTO gruppo VALUES ('camera_gr1', 'camera', 'MISTO')")
    con.execute("INSERT INTO adesione_gruppo VALUES ('camera_gr1', 'MISTO-A', NULL)")
    con.execute("""INSERT INTO mandato VALUES ('a', 'camera', 'elettivo', '2022-10-13', NULL, 'X - U01', 'uninominale', 'u://a'),
                   ('b', 'camera', 'elettivo', '2022-10-13', NULL, 'X - U02', 'uninominale', 'u://b')""")
    prima = notte.anagrafica(con)
    assert notte.variazioni_anagrafica(None, prima) == []
    assert notte.variazioni_anagrafica(prima, prima) == []
    con.execute("UPDATE mandato SET data_fine = DATE '2026-10-19' WHERE persona_id = 'b'")
    con.execute("INSERT INTO adesione_gruppo VALUES ('camera_gr1', 'MISTO-B', NULL)")
    dopo = notte.anagrafica(con)
    assert dopo["camera"]["seggi_vacanti"] == config.SEGGI_ELETTIVI["camera"] - 1
    assert dopo["camera"]["collegi_vacanti"] == [{"collegio": "X - U02", "dal": "2026-10-20", "fonte_uri": "u://b"}]
    v = notte.variazioni_anagrafica(prima, dopo)
    assert f"Camera: seggi vacanti {config.SEGGI_ELETTIVI['camera'] - 2} → {config.SEGGI_ELETTIVI['camera'] - 1}" in v
    assert "Camera: collegio X - U02 senza mandato in carica dal 20/10/2026 (u://b)" in v
    assert "Camera: componente del Misto nuova «MISTO-B»" in v
    assert not any("persone con mandato" in x for x in v)


def test_atti_camera_settimanali_errore_sulle_assegnazioni_non_ferma_gli_atti(monkeypatch):
    """D-58 punto 2, D-134: un errore della fonte sulle assegnazioni resta nel riepilogo, gli atti restano 'ok'."""
    import sparql_client
    import step_atti_cache
    monkeypatch.setattr(step_atti_cache, "aggiorna_ultimi", lambda oggi, giorni: {"righe": 1, "pagine": 1, "richieste": 1})

    def errore(a, refresh_da=None):
        raise sparql_client.SparqlError("camera: HTTP 502")

    monkeypatch.setattr(step_atti_cache, "scarica_assegnazioni", errore)
    r = notte.atti_camera_settimanali(date(2026, 11, 15))
    assert r["esito"] == "ok" and r["assegnazioni"]["esito"] == "fermato"


class _Risposta502:
    status_code = 502
    headers = {"content-type": "text/html"}
    text = "<html>502 Bad Gateway</html>"


class _Http502:
    def get(self, *a, **k):
        return _Risposta502()


def test_assegnazioni_camera_502_dalla_fonte_non_ferma_atti_ne_run(monkeypatch, tmp_path):
    """Vincolo del 12/11/2026: lo SPARQL della Camera in 502 sulle assegnazioni (richiesta HTTP vera, simulata) non fa
    fallire il run: esito degli atti 'ok', assegnazioni 'fermato', nessuna eccezione; lo step `atti` poi non trova le
    pagine in cache e non carica assegnazioni della Camera, come prima di D-134."""
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)  # cache vuota: la prima pagina va alla fonte
    monkeypatch.setattr(config, "SPARQL_DELAY", {"camera": 0, "senato": 0})
    monkeypatch.setattr(sparql_client, "_http", lambda: _Http502())
    monkeypatch.setattr(step_atti_cache, "aggiorna_ultimi", lambda oggi, giorni: {"righe": 1, "pagine": 1, "richieste": 1})
    r = notte.atti_camera_settimanali(date(2026, 11, 15))
    assert r["esito"] == "ok" and r["assegnazioni"]["esito"] == "fermato" and "502" in r["assegnazioni"]["errore"]
    raw = extract_atti.camera_assegnazioni_da_cache(date(2026, 10, 1), date(2026, 11, 15))
    assert raw["assegnazioni"] == [] and raw["pagine_mancanti"] > 0


def test_assegnazioni_camera_errore_qualsiasi_non_blocca(monkeypatch):
    monkeypatch.setattr(step_atti_cache, "aggiorna_ultimi", lambda oggi, giorni: {"righe": 1, "pagine": 1, "richieste": 1})

    def errore(a, refresh_da=None):
        raise ValueError("risposta malformata")

    monkeypatch.setattr(step_atti_cache, "scarica_assegnazioni", errore)
    r = notte.atti_camera_settimanali(date(2026, 11, 15))
    assert r["esito"] == "ok" and r["assegnazioni"]["esito"] == "fermato"


def test_da_controllare_d168(tmp_path, monkeypatch):
    """D-168 punto 1: le righe con il prefisso DA CONTROLLARE arrivano al riepilogo e al log della notte."""
    import checks
    import db
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.duckdb")
    con = db.connect()
    db.init_db(con)
    con.executemany("INSERT INTO controllo_qualita VALUES ('r1', 'membri_votazione', ?, 'warning', ?)",
                    [("v1", checks.DA_CONTROLLARE + "camera: 3 voti, 4 membri"), ("v2", "camera: scarto descritto")])
    con.close()
    assert notte.da_controllare("r1") == ["membri_votazione · v1 · camera: 3 voti, 4 membri"]


def test_ordine_rami_senato_prima_d178():
    # D-178: il Senato non aspetta i tentativi della Camera; l'ordine copre tutti i rami
    assert set(notte.ORDINE_RAMI) == set(notte.RAMI)
    assert sorted(notte.RAMI, key=notte.ORDINE_RAMI.index) == ["senato", "camera"]
    assert sorted(("camera",), key=notte.ORDINE_RAMI.index) == ["camera"]
