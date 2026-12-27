"""Anagrafica (T1.5/T1.6).

Due gruppi di test:
- regole di normalizzazione su righe di prova e su un DB temporaneo (sempre eseguiti);
- controlli sui dati caricati in data/chimirappresenta.duckdb (saltati se l'anagrafica non è
  ancora stata caricata: `uv run etl/run.py --step anagrafica`).
"""

import json
from datetime import date

import pytest

import checks
import config
import db
import export_sito
import transform_anagrafica as t

D = date.fromisoformat


# ---------- Regole di normalizzazione --------------------------------------

def _ad(gruppo, inizio, fine, persona="p", componente=None):
    return {"persona_id": persona, "gruppo_id": gruppo, "componente": componente,
            "data_inizio": D(inizio), "data_fine": D(fine) if fine else None}


def test_fondi_adesioni_contigue_stesso_gruppo():
    # Senato: cambio di carica nel gruppo = nuova adesione, il giorno dopo o lo stesso giorno
    out = t.fondi_adesioni([
        _ad("g1", "2022-10-18", "2023-11-21"),
        _ad("g1", "2023-11-21", "2026-03-25"),
        _ad("g1", "2026-03-26", None),
    ])
    assert out == [_ad("g1", "2022-10-18", None)]


def test_fondi_adesioni_sovrapposte_stesso_gruppo():
    # due cariche contemporanee (Vicepresidente aperta, Tesoriere aperta)
    out = t.fondi_adesioni([_ad("g1", "2022-11-08", None), _ad("g1", "2025-02-25", None)])
    assert out == [_ad("g1", "2022-11-08", None)]


def test_fondi_adesioni_non_fonde_gruppi_diversi_ne_buchi():
    righe = [_ad("g1", "2022-10-18", "2024-02-08"), _ad("g1", "2024-02-21", None), _ad("g2", "2024-02-09", "2024-02-20")]
    assert len(t.fondi_adesioni(righe)) == 3


def test_normalizza_cambi_giorno_del_cambio_al_nuovo_gruppo():
    # Camera: la vecchia adesione finisce lo stesso giorno in cui inizia la nuova
    out = t.normalizza_cambi([_ad("g1", "2022-10-18", "2024-08-12"), _ad("g2", "2024-08-12", None)])
    assert out == [_ad("g1", "2022-10-18", "2024-08-11"), _ad("g2", "2024-08-12", None)]


def test_normalizza_cambi_lascia_le_adesioni_del_senato():
    righe = [_ad("g1", "2022-10-18", "2023-11-08"), _ad("g2", "2023-11-09", None)]
    assert t.normalizza_cambi(righe) == righe


def test_dividi_per_componente():
    misto = {**_ad("misto", "2022-10-18", "2022-10-27"), "fonte_uri": "x"}
    out = t.dividi_per_componente(misto, [{"componente": "MISTO-AVS", "data_inizio": D("2022-10-19"), "data_fine": D("2022-10-27")}])
    assert [(r["componente"], r["data_inizio"], r["data_fine"]) for r in out] == [
        (None, D("2022-10-18"), D("2022-10-18")),
        ("MISTO-AVS", D("2022-10-19"), D("2022-10-27")),
    ]


def test_dividi_per_componente_aperta():
    misto = _ad("misto", "2023-01-09", None)
    out = t.dividi_per_componente(misto, [{"componente": "C", "data_inizio": D("2024-01-01"), "data_fine": None}])
    assert [(r["componente"], r["data_inizio"], r["data_fine"]) for r in out] == [
        (None, D("2023-01-09"), D("2023-12-31")), ("C", D("2024-01-01"), None)]


def test_nomi_e_slug():
    assert t.nome_proprio("DE CORATO") == "De Corato"
    assert t.nome_proprio("DELL'OLIO") == "Dell'Olio"
    assert t.nome_proprio("Maurizio") == "Maurizio"  # Senato: come pubblicato
    assert t.nome_proprio("REGGIO NELL'EMILIA", luogo=True) == "Reggio nell'Emilia"
    assert t.slug("Maria Rosaria", "Carfagna") == "maria-rosaria-carfagna"
    assert t.slug("Nicolò", "D'Attis") == "nicolo-d-attis"


def test_nome_gruppo_camera():
    assert t.nome_gruppo_camera("FRATELLI D'ITALIA (FDI) (18.10.2022", "FDI") == "FRATELLI D'ITALIA"
    titolo = "NOI MODERATI (NOI CON L'ITALIA, CORAGGIO ITALIA, UDC E ITALIA AL CENTRO)-MAIE-CENTRO POPOLARE (NM(N-C-U-I)M-CP) (27.10.2022"
    assert t.nome_gruppo_camera(titolo, "NM(N-C-U-I)M-CP") == (
        "NOI MODERATI (NOI CON L'ITALIA, CORAGGIO ITALIA, UDC E ITALIA AL CENTRO)-MAIE-CENTRO POPOLARE")


@pytest.mark.parametrize("etichetta, ruolo", [
    ("Presidente del Consiglio dei ministri (21.10.2022)", "presidente del consiglio"),
    ("Vicepresidente del Consiglio dei ministri (23.10.2022)", "vicepresidente del consiglio"),
    ("Vice Ministra dell'Ambiente e della sicurezza energetica (15.12.2022)", "viceministro"),
    ("Sottosegretaria di Stato per l'Interno (31.10.2022)", "sottosegretario"),
    ("Ministra per le Disabilità (23.10.2022)", "ministro"),
    ("Ministro senza portafoglio  (02.12.2024-03.12.2024)", "ministro"),
    ("etichetta sconosciuta", None),
])
def test_ruolo_governo(etichetta, ruolo):
    assert t.ruolo_governo(etichetta) == ruolo


def _persona(uri, nome, cognome, nascita, ramo="camera"):
    return {"uri": uri, "nome": nome, "cognome": cognome, "data_nascita": D(nascita) if nascita else None,
            "uri_camera": uri if ramo == "camera" else None, "uri_senato": uri if ramo == "senato" else None}


def test_omonimi_nello_stesso_ramo_con_anno_di_nascita():
    mappa = t.assegna_id_persone(
        [_persona("u1", "Mario", "Rossi", "1960-01-01"), _persona("u2", "Mario", "Rossi", "1975-05-05")], "camera", [])
    assert mappa == {"u1": "mario-rossi-1960", "u2": "mario-rossi-1975"}


def test_omonimo_nell_altro_ramo_tiene_l_id_esistente():
    esistenti = [{"id": "mario-rossi", "nome": "Mario", "cognome": "Rossi", "data_nascita": D("1960-01-01"),
                  "uri_camera": "u1", "uri_senato": None}]
    mappa = t.assegna_id_persone([_persona("s1", "Mario", "Rossi", "1975-05-05", "senato")], "senato", esistenti)
    assert mappa == {"s1": "mario-rossi-1975"}


def test_stessa_persona_nei_due_rami_ha_un_solo_id():
    esistenti = [{"id": "mario-rossi", "nome": "MARIO", "cognome": "ROSSI", "data_nascita": D("1960-01-01"),
                  "uri_camera": "u1", "uri_senato": None}]
    mappa = t.assegna_id_persone([_persona("s1", "Mario", "Rossi", "1960-01-01", "senato")], "senato", esistenti)
    assert mappa == {"s1": "mario-rossi"}


def test_omonimi_senza_data_di_nascita_fermano_il_caricamento():
    with pytest.raises(ValueError):
        t.assegna_id_persone([_persona("u1", "A", "B", None), _persona("u2", "A", "B", None)], "camera", [])


def test_governo_aggancio_tramite_mandato_senato():
    persone = [{"id": "nello-musumeci", "nome": "Nello", "cognome": "Musumeci", "data_nascita": D("1955-01-21"),
                "uri_camera": None, "uri_senato": "http://dati.senato.it/senatore/1"}]
    raw = [{"membro": "http://dati.camera.it/ocd/membroGoverno.rdf/mg1_6_202_724_20221110",
            "persona": "http://dati.camera.it/ocd/persona.rdf/p304860", "nome": "SEBASTIANO", "cognome": "MUSUMECI",
            "etichetta": "Ministro per la Protezione civile e le politiche del mare (10.11.2022)",
            "nomeOrgano": "PROTEZIONE CIVILE", "inizio": "20221110",
            "mandatoSenato19": "http://dati.camera.it/ocd/mandatoSenato.rdf/ms19_304860_20221001"}]
    incarichi, scartati = t.normalizza_governo(raw, persone)
    assert [i["persona_id"] for i in incarichi] == ["nello-musumeci"] and not scartati
    # senza mandato Senato XIX e senza data di nascita: nessun aggancio per somiglianza
    incarichi, scartati = t.normalizza_governo([{**raw[0], "mandatoSenato19": None}], persone)
    assert not incarichi and len(scartati) == 1



def test_governo_cognome_composto_con_mandato_senato():
    """S5-01: la Camera pubblica solo «ALBERTI» per Maria Elisabetta Alberti Casellati (p200012)."""
    persone = [{"id": "maria-elisabetta-alberti-casellati", "nome": "Maria Elisabetta", "cognome": "Alberti Casellati",
                "data_nascita": D("1946-08-12"), "uri_camera": None, "uri_senato": "http://dati.senato.it/senatore/32"}]
    raw = [{"membro": "http://dati.camera.it/ocd/membroGoverno.rdf/mg200012_6_202_725_20221110",
            "persona": "http://dati.camera.it/ocd/persona.rdf/p200012", "nome": "MARIA ELISABETTA", "cognome": "ALBERTI",
            "etichetta": "Ministra per le Riforme istituzionali e la semplificazione normativa (10.11.2022)",
            "nomeOrgano": "RIFORME ISTITUZIONALI E LA SEMPLIFICAZIONE NORMATIVA", "inizio": "20221110",
            "mandatoSenato19": "http://dati.camera.it/ocd/mandatoSenato.rdf/ms19_200012_20221001"}]
    incarichi, scartati = t.normalizza_governo(raw, persone)
    assert [i["persona_id"] for i in incarichi] == ["maria-elisabetta-alberti-casellati"] and not scartati
    # nome diverso: nessun aggancio
    incarichi, scartati = t.normalizza_governo([{**raw[0], "nome": "LUCIA"}], persone)
    assert not incarichi and len(scartati) == 1

# ---------- Caricamento su DB temporaneo -----------------------------------

def _dati_prova():
    fonte = "camera_sparql"
    return {
        "persone": [{"uri": "d1", "nome": "Anna", "cognome": "Bianchi", "genere": "F", "data_nascita": D("1970-01-01"),
                     "luogo_nascita": None, "foto_url": None, "uri_camera": "d1", "uri_senato": None,
                     "fonte_id": fonte, "fonte_uri": "d1"}],
        "mandati": [{"id": "camera_m1", "persona_uri": "d1", "ramo": "camera", "tipo": "elettivo",
                     "data_inizio": D("2022-10-13"), "data_fine": None, "fonte_id": fonte, "fonte_uri": "m1"}],
        "gruppi": [{"id": "camera_g1", "ramo": "camera", "nome_ufficiale": "GRUPPO", "sigla": "G",
                    "data_inizio": D("2022-10-18"), "data_fine": None, "fonte_id": fonte, "fonte_uri": "g1"}],
        "denominazioni": [{"gruppo_id": "camera_g1", "nome": "GRUPPO", "sigla": "G", "data_inizio": D("2022-10-18"),
                           "data_fine": None, "fonte_id": fonte, "fonte_uri": "g1"}],
        "adesioni": [{"persona_uri": "d1", "gruppo_uri": "g1", "componente": None, "data_inizio": D("2022-10-18"),
                      "data_fine": None, "fonte_id": fonte, "fonte_uri": "d1"}],
        "incarichi": [{"id": "camera_i1", "persona_uri": "d1", "tipo": "commissione", "organo": "I COMMISSIONE",
                       "ruolo": "componente", "data_inizio": D("2022-11-09"), "data_fine": None,
                       "fonte_id": fonte, "fonte_uri": "d1"}],
        "id_gruppo": {"g1": "camera_g1"},
    }


@pytest.fixture
def con_tmp(tmp_path):
    c = db.connect(tmp_path / "test.duckdb")
    db.init_db(c)
    # i periodi reali di periodi_senza_gruppo.csv riguardano persone che qui non esistono
    c.execute("DELETE FROM periodo_senza_gruppo")
    yield c
    c.close()


TABELLE = ["persona", "mandato", "gruppo", "gruppo_denominazione", "adesione_gruppo", "incarico"]


def _conteggi(con):
    return {tab: con.execute(f"SELECT count(*) FROM {tab}").fetchone()[0] for tab in TABELLE}


def test_carica_ramo_idempotente(con_tmp):
    t.carica_ramo(con_tmp, "camera", _dati_prova())
    primo = _conteggi(con_tmp)
    t.carica_ramo(con_tmp, "camera", _dati_prova())
    assert _conteggi(con_tmp) == primo == {tab: 1 for tab in TABELLE}


def test_ricarica_con_incarichi_di_governo_e_altro_ramo(con_tmp):
    """Una persona referenziata da incarichi di governo si ricarica senza errori di FK, e la
    ricarica di un ramo non cancella l'URI dell'altro ramo."""
    t.carica_ramo(con_tmp, "camera", _dati_prova())
    con_tmp.execute("UPDATE persona SET uri_senato = 's1' WHERE id = 'anna-bianchi'")
    con_tmp.execute("""INSERT INTO incarico (id, persona_id, tipo, organo, fonte_id, fonte_uri)
                       VALUES ('governo_x', 'anna-bianchi', 'governo', 'MINISTERO', 'camera_sparql', 'x')""")
    t.carica_ramo(con_tmp, "camera", _dati_prova())
    assert con_tmp.execute("SELECT uri_senato FROM persona").fetchone()[0] == "s1"
    assert con_tmp.execute("SELECT count(*) FROM incarico").fetchone()[0] == 2


def test_controllo_adesioni_buchi(con_tmp):
    t.carica_ramo(con_tmp, "camera", _dati_prova())
    con_tmp.execute("UPDATE adesione_gruppo SET data_fine = DATE '2024-02-08'")
    con_tmp.execute("""INSERT INTO adesione_gruppo (persona_id, gruppo_id, data_inizio)
                       VALUES ('anna-bianchi', 'camera_g1', DATE '2024-02-21')""")
    checks.controllo_adesioni_buchi(con_tmp, "r1")
    righe = con_tmp.execute("SELECT oggetto_id, gravita, dettaglio FROM controllo_qualita").fetchall()
    assert len(righe) == 1 and righe[0][:2] == ("anna-bianchi", "warning") and "12 giorni" in righe[0][2]


# ---------- Dati caricati (data/chimirappresenta.duckdb) -------------------

@pytest.fixture(scope="module")
def dbreale():
    if not config.DB_PATH.exists():
        pytest.skip("database non presente")
    c = db.connect(config.DB_PATH, read_only=True)
    try:
        if c.execute("SELECT count(*) FROM mandato").fetchone()[0] == 0:
            pytest.skip("anagrafica non caricata")
    except Exception:
        c.close()
        pytest.skip("schema non inizializzato")
    yield c
    c.close()


def _uno(con, sql):
    return con.execute(sql).fetchone()[0]


@pytest.mark.parametrize("ramo", ["camera", "senato"])
def test_persone_con_mandato_xix(dbreale, ramo):
    """Coerenza dei mandati (D-133, al posto dei numeri fissi 415 e 212): all'inizio della legislatura tanti mandati
    elettivi quanti i seggi; ogni mandato elettivo concluso ha un subentrante o è un seggio vacante. Le variazioni da una
    notte all'altra sono nel riepilogo della procedura notturna («Variazioni dell'anagrafica»)."""
    iniziali, dopo, conclusi, in_carica = dbreale.execute(f"""
        SELECT count(*) FILTER (WHERE data_inizio <= DATE '2022-10-13'), count(*) FILTER (WHERE data_inizio > DATE '2022-10-13'),
               count(*) FILTER (WHERE data_fine IS NOT NULL), count(*) FILTER (WHERE data_fine IS NULL)
        FROM mandato WHERE ramo = '{ramo}' AND tipo = 'elettivo'""").fetchone()
    assert iniziali == config.SEGGI_ELETTIVI[ramo]
    vacanti = config.SEGGI_ELETTIVI[ramo] - in_carica
    assert vacanti >= 0 and conclusi - dopo == vacanti
    assert _uno(dbreale, f"SELECT count(*) FROM mandato WHERE ramo = '{ramo}' AND persona_id IS NULL") == 0


def test_nessun_mandato_attivo_senza_adesione_attiva(dbreale):
    """Ogni mandato in corso ha un'adesione in corso, salvo un periodo «nessun gruppo registrato» aperto e documentato
    (D-155: data_fine vuota in periodi_senza_gruppo.csv, con la scheda ufficiale come fonte) o il periodo iniziale
    in corso (D-162: nessuna adesione nel ramo dall'inizio del mandato)."""
    assert _uno(dbreale, """
        SELECT count(*) FROM mandato m
        WHERE m.data_fine IS NULL AND NOT EXISTS (
            SELECT 1 FROM adesione_gruppo a JOIN gruppo g ON g.id = a.gruppo_id AND g.ramo = m.ramo
            WHERE a.persona_id = m.persona_id AND a.data_fine IS NULL)
          AND NOT EXISTS (
            SELECT 1 FROM periodo_senza_gruppo ps
            WHERE ps.persona_id = m.persona_id AND ps.ramo = m.ramo AND ps.data_fine IS NULL AND ps.fonte_uri IS NOT NULL)
          AND EXISTS (
            SELECT 1 FROM adesione_gruppo a JOIN gruppo g ON g.id = a.gruppo_id AND g.ramo = m.ramo
            WHERE a.persona_id = m.persona_id AND coalesce(a.data_fine, DATE '9999-12-31') >= m.data_inizio)""") == 0


def test_nessuna_sovrapposizione_di_adesioni(dbreale):
    assert _uno(dbreale, """
        SELECT count(*) FROM adesione_gruppo a
        JOIN gruppo ga ON ga.id = a.gruppo_id
        JOIN adesione_gruppo b ON b.persona_id = a.persona_id
        JOIN gruppo gb ON gb.id = b.gruppo_id AND gb.ramo = ga.ramo
        WHERE (a.gruppo_id, a.data_inizio) < (b.gruppo_id, b.data_inizio)
          AND a.data_inizio <= coalesce(b.data_fine, DATE '9999-12-31')
          AND b.data_inizio <= coalesce(a.data_fine, DATE '9999-12-31')""") == 0


def test_adesioni_dentro_il_mandato(dbreale):
    # nessuna adesione dopo la fine del mandato nello stesso ramo
    assert _uno(dbreale, """
        SELECT count(*) FROM adesione_gruppo a JOIN gruppo g ON g.id = a.gruppo_id
        JOIN mandato m ON m.persona_id = a.persona_id AND m.ramo = g.ramo
        WHERE m.data_fine IS NOT NULL AND coalesce(a.data_fine, DATE '9999-12-31') > m.data_fine""") == 0


def test_ogni_gruppo_ha_nome_ufficiale(dbreale):
    assert _uno(dbreale, "SELECT count(*) FROM gruppo WHERE nome_ufficiale IS NULL OR trim(nome_ufficiale) = ''") == 0


@pytest.mark.parametrize("tabella, chiave", [
    ("persona", "id"), ("mandato", "id"), ("gruppo", "id"), ("incarico", "id"),
    ("adesione_gruppo", "persona_id, gruppo_id, data_inizio"), ("gruppo_denominazione", "gruppo_id, data_inizio"),
])
def test_nessuna_chiave_duplicata(dbreale, tabella, chiave):
    assert _uno(dbreale, f"SELECT count(*) - count(DISTINCT ({chiave})) FROM {tabella}") == 0


@pytest.mark.parametrize("tabella", TABELLE)
def test_ogni_riga_ha_fonte(dbreale, tabella):
    assert _uno(dbreale, f"SELECT count(*) FROM {tabella} WHERE fonte_id IS NULL OR fonte_uri IS NULL") == 0


def test_incarichi_solo_di_parlamentari(dbreale):
    assert _uno(dbreale, """
        SELECT count(*) FROM incarico i
        WHERE NOT EXISTS (SELECT 1 FROM mandato m WHERE m.persona_id = i.persona_id)""") == 0


def test_componenti_del_misto_mappate_o_in_attesa(dbreale):
    """Ogni componente del Misto ha una riga in `gruppi_partiti.csv` oppure, se ha voti senza partito, è tra i «gruppi o
    componenti senza partito» della issue (D-133, al posto del numero fisso 6). Le componenti nuove sono nel riepilogo
    della procedura notturna."""
    import scelte_editoriali  # noqa: PLC0415
    senza_riga = {r for r in dbreale.execute("""
        SELECT DISTINCT a.gruppo_id, a.componente FROM adesione_gruppo a JOIN gruppo g ON g.id = a.gruppo_id
        WHERE g.nome_ufficiale ILIKE '%misto%' AND a.componente IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM mappa_gruppo_partito m WHERE m.gruppo_id = a.gruppo_id AND m.componente = a.componente)
        """).fetchall()}
    con_voti = {r for r in dbreale.execute("""
        SELECT DISTINCT gruppo_id, componente FROM voto_partito WHERE componente IS NOT NULL""").fetchall()}
    in_issue = {(c["gruppo_id"], c["componente"]) for c in scelte_editoriali.gruppi_senza_partito(dbreale)}
    assert (senza_riga & con_voti) <= in_issue


# ---------- Nessun gruppo registrato (D-35) ---------------------------------

def _buco_documentato(con, inizio="2024-02-09", fine="2024-02-20"):
    t.carica_ramo(con, "camera", _dati_prova())
    con.execute("UPDATE adesione_gruppo SET data_fine = DATE '2024-02-08'")
    con.execute("INSERT INTO adesione_gruppo (persona_id, gruppo_id, data_inizio) VALUES ('anna-bianchi', 'camera_g1', DATE '2024-02-21')")
    con.execute("INSERT INTO periodo_senza_gruppo VALUES ('anna-bianchi', 'camera', ?, ?, 'https://www.camera.it/x', NULL)",
                [D(inizio), D(fine)])
    con.execute("""INSERT INTO votazione (id, ramo, data, oggetto, tipo, modalita, fonte_uri)
                   VALUES ('v1', 'camera', DATE '2024-02-15', 'prova', 'altro', 'nominale', 'test://'),
                          ('v2', 'camera', DATE '2024-03-01', 'prova', 'altro', 'nominale', 'test://')""")


def _qualita(con):
    return con.execute("SELECT controllo, gravita FROM controllo_qualita ORDER BY ALL").fetchall()


def test_buco_documentato_e_info(con_tmp):
    _buco_documentato(con_tmp)
    checks.controllo_adesioni_buchi(con_tmp, "r1")
    assert _qualita(con_tmp) == [("adesioni_buchi", "info")]


def test_periodo_documentato_che_non_e_piu_un_buco(con_tmp):
    _buco_documentato(con_tmp, fine="2024-02-19")  # date non coincidenti con il buco reale
    checks.controllo_adesioni_buchi(con_tmp, "r1")
    assert _qualita(con_tmp) == [("adesioni_buchi", "warning"), ("periodo_senza_gruppo_superato", "warning")]


def test_periodo_iniziale_documentato_e_info(con_tmp):
    # mandato dal 2022-10-13, prima adesione il 2022-10-18: periodo iniziale 13-17 ottobre (come Ferrara, Rubbia)
    t.carica_ramo(con_tmp, "camera", _dati_prova())
    con_tmp.execute("INSERT INTO periodo_senza_gruppo VALUES ('anna-bianchi', 'camera', DATE '2022-10-13', "
                    "DATE '2022-10-17', 'https://www.camera.it/x', NULL)")
    checks.controllo_adesioni_buchi(con_tmp, "r1")
    righe = con_tmp.execute("SELECT controllo, gravita, dettaglio FROM controllo_qualita").fetchall()
    assert [r[:2] for r in righe] == [("adesioni_buchi", "info")] and "inizio del mandato" in righe[0][2]


def test_periodo_iniziale_non_documentato_non_si_segnala(con_tmp):
    t.carica_ramo(con_tmp, "camera", _dati_prova())
    checks.controllo_adesioni_buchi(con_tmp, "r1")
    assert _qualita(con_tmp) == []


def test_periodo_iniziale_con_date_sbagliate_e_superato(con_tmp):
    t.carica_ramo(con_tmp, "camera", _dati_prova())
    con_tmp.execute("INSERT INTO periodo_senza_gruppo VALUES ('anna-bianchi', 'camera', DATE '2022-10-13', "
                    "DATE '2022-10-16', 'https://www.camera.it/x', NULL)")
    checks.controllo_adesioni_buchi(con_tmp, "r1")
    assert _qualita(con_tmp) == [("periodo_senza_gruppo_superato", "warning")]


def test_voto_senza_gruppo_ammesso_solo_nel_periodo_documentato(con_tmp):
    _buco_documentato(con_tmp)
    con_tmp.execute("INSERT INTO voto (votazione_id, persona_id, espressione, gruppo_id, stato_gruppo) VALUES ('v1', 'anna-bianchi', 'favorevole', NULL, 'nessun_gruppo_registrato')")
    checks.controllo_voti_senza_gruppo(con_tmp, "r1")
    assert _qualita(con_tmp) == [("voti_senza_gruppo", "info")]
    con_tmp.execute("DELETE FROM controllo_qualita")
    con_tmp.execute("INSERT INTO voto (votazione_id, persona_id, espressione, gruppo_id, stato_gruppo) VALUES ('v2', 'anna-bianchi', 'favorevole', NULL, 'nessun_gruppo_registrato')")
    checks.controllo_voti_senza_gruppo(con_tmp, "r1")
    assert _qualita(con_tmp) == [("voti_senza_gruppo", "bloccante"), ("voti_senza_gruppo", "info")]


def test_voto_nel_periodo_iniziale_non_documentato_e_avviso(con_tmp):
    # D-51: mandato dal 2022-10-13, prima adesione il 2022-10-18; un voto del 2022-10-14 senza gruppo
    # è "nessun gruppo registrato" in automatico (warning con le due fonti), non bloccante
    t.carica_ramo(con_tmp, "camera", _dati_prova())
    con_tmp.execute("""INSERT INTO votazione (id, ramo, data, oggetto, tipo, modalita, fonte_uri)
                       VALUES ('v0', 'camera', DATE '2022-10-14', 'prova', 'altro', 'nominale', 'test://')""")
    con_tmp.execute("INSERT INTO voto (votazione_id, persona_id, espressione, gruppo_id, stato_gruppo) "
                    "VALUES ('v0', 'anna-bianchi', 'favorevole', NULL, 'nessun_gruppo_registrato')")
    checks.controllo_voti_senza_gruppo(con_tmp, "r1")
    righe = con_tmp.execute("SELECT controllo, gravita, dettaglio FROM controllo_qualita").fetchall()
    assert [r[:2] for r in righe] == [("voti_senza_gruppo", "warning")] and "D-51" in righe[0][2]


def test_stato_gruppo_esplicito(con_tmp):
    _buco_documentato(con_tmp)
    import duckdb
    with pytest.raises(duckdb.ConstraintException):  # gruppo NULL senza stato esplicito
        con_tmp.execute("INSERT INTO voto (votazione_id, persona_id, espressione, gruppo_id, stato_gruppo) VALUES ('v1', 'anna-bianchi', 'favorevole', NULL, 'registrato')")


# ---------- Periodo aperto (D-155) ------------------------------------------

def _periodo_aperto(con, inizio="2026-11-16"):
    """Ultima adesione chiusa il 2026-11-15, mandato in corso, nessuna adesione successiva (come De Rosa)."""
    t.carica_ramo(con, "camera", _dati_prova())
    con.execute("UPDATE adesione_gruppo SET data_fine = DATE '2026-11-15'")
    con.execute("INSERT INTO periodo_senza_gruppo VALUES ('anna-bianchi', 'camera', ?, NULL, 'https://www.camera.it/x', NULL)",
                [D(inizio)])
    con.execute("""INSERT INTO votazione (id, ramo, data, oggetto, tipo, modalita, fonte_uri)
                   VALUES ('v3', 'camera', DATE '2026-11-17', 'prova', 'altro', 'nominale', 'test://')""")


def test_periodo_aperto_e_info_e_ammette_i_voti(con_tmp):
    _periodo_aperto(con_tmp)
    con_tmp.execute("INSERT INTO voto (votazione_id, persona_id, espressione, gruppo_id, stato_gruppo) "
                    "VALUES ('v3', 'anna-bianchi', 'favorevole', NULL, 'nessun_gruppo_registrato')")
    checks.controllo_adesioni_buchi(con_tmp, "r1")
    checks.controllo_voti_senza_gruppo(con_tmp, "r1")
    righe = con_tmp.execute("SELECT controllo, gravita, dettaglio FROM controllo_qualita ORDER BY ALL").fetchall()
    assert [r[:2] for r in righe] == [("adesioni_buchi", "info"), ("voti_senza_gruppo", "info")]
    assert "in corso" in righe[0][2]


def test_voto_senza_gruppo_senza_periodo_aperto_resta_bloccante(con_tmp):
    _periodo_aperto(con_tmp)
    con_tmp.execute("DELETE FROM periodo_senza_gruppo")
    con_tmp.execute("INSERT INTO voto (votazione_id, persona_id, espressione, gruppo_id, stato_gruppo) "
                    "VALUES ('v3', 'anna-bianchi', 'favorevole', NULL, 'nessun_gruppo_registrato')")
    checks.controllo_voti_senza_gruppo(con_tmp, "r1")
    assert _qualita(con_tmp) == [("voti_senza_gruppo", "bloccante")]


def test_periodo_aperto_superato_da_nuova_adesione(con_tmp):
    _periodo_aperto(con_tmp)
    con_tmp.execute("INSERT INTO adesione_gruppo (persona_id, gruppo_id, data_inizio) VALUES ('anna-bianchi', 'camera_g1', DATE '2026-12-01')")
    checks.controllo_adesioni_buchi(con_tmp, "r1")
    righe = con_tmp.execute("SELECT controllo, gravita, dettaglio FROM controllo_qualita ORDER BY ALL").fetchall()
    assert [r[:2] for r in righe] == [("adesioni_buchi", "warning"), ("periodo_senza_gruppo_superato", "warning")]
    assert "in corso" in righe[1][2]


def test_periodo_aperto_con_data_sbagliata_e_superato(con_tmp):
    _periodo_aperto(con_tmp, inizio="2026-11-17")
    checks.controllo_adesioni_buchi(con_tmp, "r1")
    assert _qualita(con_tmp) == [("periodo_senza_gruppo_superato", "warning")]


def test_composizione_di_oggi_con_periodo_aperto(con_tmp):
    """D-155: nella composizione di oggi (home.json) la persona con il periodo aperto è tra i `senza_gruppo` con la
    fonte del periodo, non tra i seggi di un gruppo né tra i vacanti; senza periodo resta con `dato_non_disponibile`."""
    _periodo_aperto(con_tmp)
    oggi = date(2026, 11, 20)
    assert export_sito._senza_gruppo_oggi(con_tmp, "camera", oggi) == [
        {"persona_id": "anna-bianchi", "fonte_uri": "https://www.camera.it/x", "motivo": None}]
    con_tmp.execute("DELETE FROM periodo_senza_gruppo")
    assert export_sito._senza_gruppo_oggi(con_tmp, "camera", oggi) == [
        {"persona_id": "anna-bianchi", "fonte_uri": None, "motivo": "dato_non_disponibile"}]


def _appena_entrata(con):
    """Mandato in corso dal 2026-11-20 e nessuna adesione nella fonte (come D'Amico alla Camera, D-162)."""
    t.carica_ramo(con, "camera", _dati_prova())
    con.execute("DELETE FROM adesione_gruppo")
    con.execute("UPDATE mandato SET data_inizio = DATE '2026-11-20'")
    con.execute("""INSERT INTO votazione (id, ramo, data, oggetto, tipo, modalita, fonte_uri)
                   VALUES ('v4', 'camera', DATE '2026-11-24', 'prova', 'altro', 'nominale', 'test://')""")
    con.execute("INSERT INTO voto (votazione_id, persona_id, espressione, gruppo_id, stato_gruppo) "
                "VALUES ('v4', 'anna-bianchi', 'favorevole', NULL, 'nessun_gruppo_registrato')")


def test_periodo_iniziale_in_corso_e_warning(con_tmp):
    _appena_entrata(con_tmp)
    checks.controllo_voti_senza_gruppo(con_tmp, "r1")
    righe = con_tmp.execute("SELECT controllo, gravita, dettaglio FROM controllo_qualita").fetchall()
    assert [r[:2] for r in righe] == [("voti_senza_gruppo", "warning")]
    assert "D-162" in righe[0][2] and "m1" in righe[0][2]


def test_periodo_iniziale_in_corso_nella_composizione(con_tmp):
    _appena_entrata(con_tmp)
    oggi = date(2026, 11, 24)
    attesi = [{"persona_id": "anna-bianchi", "fonte_uri": "m1", "motivo": None}]
    assert export_sito._senza_gruppo_oggi(con_tmp, "camera", oggi) == attesi
    assert export_sito.membri_alla_data(con_tmp, "camera", oggi)["senza_gruppo"] == attesi
    # un buco a metà mandato non è un periodo iniziale: resta non documentato
    con_tmp.execute("INSERT INTO adesione_gruppo (persona_id, gruppo_id, data_inizio, data_fine) "
                    "VALUES ('anna-bianchi', 'camera_g1', DATE '2026-11-20', DATE '2026-11-21')")
    assert export_sito._senza_gruppo_oggi(con_tmp, "camera", oggi)[0]["motivo"] == "dato_non_disponibile"


def test_migrazione_periodo_senza_gruppo_data_fine_nullable(tmp_path):
    c = db.connect(tmp_path / "vecchio.duckdb")
    c.execute("""CREATE TABLE periodo_senza_gruppo (persona_id TEXT NOT NULL, ramo TEXT NOT NULL, data_inizio DATE NOT NULL,
                 data_fine DATE NOT NULL, fonte_uri TEXT NOT NULL, note TEXT, PRIMARY KEY (persona_id, ramo, data_inizio))""")
    db.init_db(c)
    assert c.execute("SELECT count(*) FROM periodo_senza_gruppo WHERE data_fine IS NULL").fetchone()[0] >= 1
    c.close()


# ---------- Integrazioni di adesioni (D-36) --------------------------------

def _integrazione(**kw):
    return {"persona_id": "anna-bianchi", "gruppo_id": "camera_g2", "componente": None, "data_inizio": "2024-02-09",
            "data_fine": "2024-02-20", "fonte_uri": "https://www.camera.it/scheda", "note": None, **kw}


def _fonte_con_buco():
    return [_ad("camera_g1", "2022-10-18", "2024-02-08", "anna-bianchi"), _ad("camera_g1", "2024-02-21", None, "anna-bianchi")]


def test_integrazione_applicata_con_fonte_ufficiale():
    out = t.integrazioni_adesioni([_integrazione()], "camera", {"anna-bianchi"}, {"camera_g1", "camera_g2"}, _fonte_con_buco())
    assert out[0]["fonte_id"] == "manuale" and out[0]["data_inizio"] == D("2024-02-09")
    # righe dell'altro ramo ignorate
    assert t.integrazioni_adesioni([_integrazione(gruppo_id="senato_gr9")], "camera", {"anna-bianchi"}, {"camera_g1"}, []) == []


@pytest.mark.parametrize("riga", [
    _integrazione(fonte_uri="https://it.wikipedia.org/wiki/X"),  # fonte non ufficiale
    _integrazione(fonte_uri=None),
    _integrazione(data_inizio="2024-02-01"),  # si sovrappone all'adesione della fonte
    _integrazione(persona_id="sconosciuta"),
    _integrazione(gruppo_id="camera_g9"),
])
def test_integrazione_rifiutata(riga):
    with pytest.raises(ValueError):
        t.integrazioni_adesioni([riga], "camera", {"anna-bianchi"}, {"camera_g1", "camera_g2"}, _fonte_con_buco())


# ---------- Correzioni dei nomi (D-33) -------------------------------------

def test_correzione_nome_conserva_la_fonte(con_tmp, tmp_path, monkeypatch):
    dati = _dati_prova()
    dati["persone"][0].update(cognome="Bonafe'", cognome_fonte="BONAFE'", nome_fonte="ANNA")
    (tmp_path / "correzioni_nomi.csv").write_text(
        "persona_id,campo,valore_fonte,valore_corretto,fonte,note\n"
        "anna-bonafe,cognome,BONAFE',Bonafè,https://it.wikipedia.org/wiki/X,\n", encoding="utf-8")
    monkeypatch.setattr(config, "MAPPATURE_DIR", tmp_path)
    t.carica_ramo(con_tmp, "camera", dati)
    assert con_tmp.execute("SELECT cognome, cognome_fonte FROM persona").fetchone() == ("Bonafè", "BONAFE'")
    # se la fonte cambia, la correzione non si applica più
    con_tmp.execute("UPDATE persona SET cognome = 'Bonafe''', cognome_fonte = 'BONAFÈ'")
    assert t.applica_correzioni_nomi(con_tmp) == 0


def test_seggi_vacanti(dbreale, export_allineato):
    """Seggi vacanti calcolati dai mandati (D-38, D-77), come controllo di coerenza (D-133, al posto dei numeri fissi):
    vacanti = seggi elettivi − elettivi in carica ≥ 0, uguali all'export della home; se tutti i vacanti sono collegi
    uninominali senza mandato in carica, `vacanti_dal` dell'export è il giorno dopo l'ultima fine di mandato in quei
    collegi. Al 12/11/2026: Camera 2 (ABRUZZO - U01 dal 16/09, MARCHE - U04 dal 20/10), Senato 0 (DATA_NOTES)."""
    home = json.loads((config.SITE_DIR / "home.json").read_text(encoding="utf-8"))
    composizione = {c["ramo"]: c for c in home["composizione"]}
    for ramo in ("camera", "senato"):
        in_carica = _uno(dbreale, f"SELECT count(*) FROM mandato WHERE ramo = '{ramo}' AND tipo = 'elettivo' AND data_fine IS NULL")
        vacanti = config.SEGGI_ELETTIVI[ramo] - in_carica
        assert vacanti >= 0
        c = composizione[ramo]
        assert c["seggi_vacanti"] == vacanti
        if vacanti == 0:
            assert c["vacanti_dal"] is None
            continue
        collegi = dbreale.execute(f"""
            SELECT m.collegio, max(m.data_fine) + 1 FROM mandato m
            WHERE m.ramo = '{ramo}' AND m.tipo = 'elettivo' AND m.sistema = 'uninominale' AND m.collegio IS NOT NULL AND m.data_fine IS NOT NULL
              AND NOT EXISTS (SELECT 1 FROM mandato s WHERE s.ramo = m.ramo AND s.collegio = m.collegio AND s.data_fine IS NULL)
            GROUP BY 1""").fetchall()
        if len(collegi) == vacanti:
            assert c["vacanti_dal"] == max(d for _, d in collegi).isoformat()


def test_note_anomalie_su_oggetti_esistenti(dbreale):
    assert _uno(dbreale, """
        SELECT count(*) FROM nota_anomalia n
        WHERE n.tipo_oggetto = 'mandato' AND NOT EXISTS (SELECT 1 FROM mandato m WHERE m.id = n.oggetto_id)""") == 0


# ---------- Senato: più righe per lo stesso mandato (NOTTE-DOM, 16/11/2026) ----------

def _riga_senato(**kw):
    base = {"senatore": "http://dati.senato.it/senatore/32598", "nome": "Maria Cristina", "cognome": "Cantu'",
            "genere": "F", "dataNascita": "1964-12-21", "cittaNascita": "Varese",
            "mandato": "http://dati.senato.it/mandato/S_19_32598_1", "inizio": "2022-10-13",
            "tipoMandato": "elettivo", "regione": "Lombardia"}
    return {**base, **kw}


def test_senato_due_date_di_nascita_campo_null_e_un_solo_mandato():
    righe, avvisi = t.unisci_righe_mandato_senato([_riga_senato(), _riga_senato(dataNascita="1964-12-30")])
    assert len(righe) == 1 and righe[0]["dataNascita"] is None and righe[0]["cittaNascita"] == "Varese"
    assert len(avvisi) == 1 and "dataNascita" in avvisi[0] and "1964-12-21" in avvisi[0] and "1964-12-30" in avvisi[0]
    raw = {"mandati": [_riga_senato(), _riga_senato(dataNascita="1964-12-30")], "adesioni": [], "gruppi": [],
           "commissioni_denominazioni": [], "commissioni": []}
    dati = t.normalizza_senato(raw)
    assert [m["id"] for m in dati["mandati"]] == ["senato_S_19_32598_1"]
    assert len(dati["persone"]) == 1 and dati["persone"][0]["data_nascita"] is None


def test_senato_righe_uguali_nessun_avviso():
    righe, avvisi = t.unisci_righe_mandato_senato([_riga_senato(), _riga_senato()])
    assert len(righe) == 1 and not avvisi and righe[0]["dataNascita"] == "1964-12-21"


def test_senato_valori_diversi_del_mandato_fermano_il_caricamento():
    with pytest.raises(t.ValoriMultipliError, match="inizio"):
        t.unisci_righe_mandato_senato([_riga_senato(), _riga_senato(inizio="2022-10-14")])
    with pytest.raises(t.ValoriMultipliError, match="cognome"):
        t.unisci_righe_mandato_senato([_riga_senato(), _riga_senato(cognome="Cantù")])


def test_senato_mandati_diversi_restano_distinti():
    altro = _riga_senato(mandato="http://dati.senato.it/mandato/S_19_32598_2", inizio="2024-01-01")
    righe, avvisi = t.unisci_righe_mandato_senato([_riga_senato(), altro])
    assert len(righe) == 2 and not avvisi


def test_mandati_vuoti_sono_errore_della_fonte(monkeypatch):
    # 27/12/2026: il Senato ha restituito 0 righe per i mandati; il ramo deve essere ritentato (D-29), non caricato
    import extract_anagrafica
    import notte
    import sparql_client
    chiamate = []
    monkeypatch.setattr(sparql_client, "query",
                        lambda ramo, q, refresh=False, senza_copia=False: chiamate.append((refresh, senza_copia)) or [])
    pause = []
    with pytest.raises(extract_anagrafica.RispostaVuotaError) as exc:
        extract_anagrafica.estrai("senato", dormi=pause.append)
    assert isinstance(exc.value, notte.ERRORI_FONTE)
    # D-178: prima di arrendersi la query si rilegge dalla fonte (refresh) config.ANAGRAFICA_RIPROVE_VUOTA volte
    import config
    assert chiamate == [(False, False)] + [(True, True)] * config.ANAGRAFICA_RIPROVE_VUOTA
    assert pause == [config.ANAGRAFICA_ATTESA_VUOTA] * config.ANAGRAFICA_RIPROVE_VUOTA


def test_mandati_vuoti_poi_pieni_alla_nuova_prova(monkeypatch):
    # D-178: una risposta vuota momentanea non fa perdere il tentativo: la nuova prova rapida trova le righe
    import extract_anagrafica
    import sparql_client
    risposte = {"senatori_mandati.rq": [[], [{"senatore": "s1"}]]}

    def finta(ramo, q, refresh=False, senza_copia=False):
        for file, coda in risposte.items():
            if extract_anagrafica.leggi_query(ramo, file) == q:
                return coda.pop(0)
        return [{"x": "1"}]

    monkeypatch.setattr(sparql_client, "query", finta)
    pause = []
    dati = extract_anagrafica.estrai("senato", dormi=pause.append)
    assert dati["mandati"] == [{"senatore": "s1"}]
    assert len(pause) == 1
