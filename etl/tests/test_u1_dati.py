"""U1 (D-92, D-94): composizione dei gruppi dopo le elezioni 2022 e oggi, ordine alfabetico dei membri, testo breve delle
votazioni, ultime 4 votazioni principali, colonna esclusa_dal_conteggio e manifest del dataset aperto, foto_licenza,
non regressione dell'export. Casi costruiti a mano e invarianti sul DB e sull'export reali (saltati se mancano)."""

import csv
import json
import re
from collections import Counter
from datetime import date

import pytest

import config
import confronta_export
import db
import export_sito
import testo_breve as tb


# ---------- testo breve: casi a mano, una o più per formula ----------

CASI = [
    # (oggetto, testo breve atteso, formule tolte)
    ("Votazione | Votazione Emendamento 1.23 PDL n. 1987 – EM 1.23 | Emendamento 1.23 SANTILLO AGOSTINO (M5S)",
     "EM 1.23 | Emendamento 1.23 SANTILLO AGOSTINO (M5S)", ["etichetta_ripetuta", "intestazione_emendamento"]),
    ("Votazione – MOZ 1-357 CPV 3 DISP", "MOZ 1-357 CPV 3 DISP", ["intestazione_senza_elemento"]),
    ("Votazione Emendamento 1.11 DDL n. 1627 – Emendamento 1.11 LAI SILVIO (PD-IDP)",
     "Emendamento 1.11 LAI SILVIO (PD-IDP)", ["intestazione_emendamento"]),
    ("Votazione Emendamento 2.016 DDL n. 2655 – Articolo aggiuntivo 2.016 BOSCHI MARIA ELENA (IVICRE)",
     "Articolo aggiuntivo 2.016 BOSCHI MARIA ELENA (IVICRE)", ["intestazione_emendamento"]),
    ("Votazione Ordine del giorno 9/1458/55, DDL n. 1458 – Ordine del giorno n. 9/1458/55, come riformulato, PENZA "
     "PASQUALINO (M5S)", "Ordine del giorno n. 9/1458/55, come riformulato, PENZA PASQUALINO (M5S)",
     ["intestazione_ordine_del_giorno"]),
    ("Votazione Articolo 3 DDL n. 2655 – Articolo 3, come modificato dalla Commissione",
     "Articolo 3, come modificato dalla Commissione", ["intestazione_articolo"]),
    ("Votazione Mozione 1_00401 – Mozione n. 1-00401 FARAONE DAVIDE (IVICRE) ed altri",
     "Mozione n. 1-00401 FARAONE DAVIDE (IVICRE) ed altri", ["intestazione_mozione"]),
    ("Votazione Risoluzione 6_00157 – Risoluzione n. 6-00157, limitatamente al capoverso ottavo",
     "Risoluzione n. 6-00157, limitatamente al capoverso ottavo", ["intestazione_risoluzione"]),
]

NON_TOCCATI = [
    "Votazione – EM 4.500",                                   # resterebbero 2 parole: oggetto intero
    "Votazione Articolo 61 DDL n. 2655 – Articolo 61",       # resterebbero 2 parole
    "Votazione Emendamento 1.1 DDL n. 1 – Emendamento 1.10 ROSSI MARIO (X)",  # numero diverso: nessuna formula
    "Votazione Mozione 1_00248 – Mozione n. 1-00249, ROSSI MARIO ed altri",    # numero diverso
    "Votazione finale DDL n. 1324 – Disposizioni in materia di divieto",       # intestazione non nell'elenco
    "Em. 2.0.3, Turco e altri",                               # Senato
    "Votazione finale",
    "Votazione finale – DDL 3118 - VOTO FINALE di prova",   # coda diversa: formula intera non applicata
    "  Testo con   spazi  ",                                  # nessuna formula: invariato, spazi compresi
]


@pytest.mark.parametrize("oggetto,atteso,formule", CASI)
def test_testo_breve_casi_a_mano(oggetto, atteso, formule):
    assert tb.accorcia(oggetto) == (atteso, formule)


@pytest.mark.parametrize("oggetto", NON_TOCCATI)
def test_testo_breve_resta_l_oggetto_intero(oggetto):
    assert tb.accorcia(oggetto) == (oggetto, [])


def test_ogni_formula_ha_un_caso_a_mano():
    provate = {f for _, _, fs in CASI for f in fs}
    assert provate == {f["nome"] for f in config.TESTO_BREVE_FORMULE}


def test_formule_solo_a_inizio_testo():
    assert all(f["regex"].startswith("^") for f in config.TESTO_BREVE_FORMULE)
    assert tb.accorcia("Testo – Votazione – EM 4.500 e altro") == ("Testo – Votazione – EM 4.500 e altro", [])


def _solo_cancellazione(oggetto: str, breve: str, tolte: list[str]) -> bool:
    """Il testo breve si ottiene dall'oggetto togliendo, in ordine, solo prefissi che corrispondono alle formule tolte,
    e normalizzando gli spazi: nessuna parola aggiunta, cambiata o spostata."""
    if not tolte:
        return breve == oggetto
    intere = {f["nome"]: re.compile(f["regex"]) for f in config.TESTO_BREVE_FORMULE_INTERE}
    if tolte[0] in intere:
        # formula intera (U2b): il testo breve è l'inizio dell'oggetto, parola per parola; si toglie solo la coda
        m = intere[tolte[0]].fullmatch(oggetto)
        return len(tolte) == 1 and m is not None and m.group("tieni") == breve and \
            oggetto.split()[:len(breve.split())] == breve.split()
    resto = oggetto
    formule = {f["nome"]: re.compile(f["regex"]) for f in config.TESTO_BREVE_FORMULE}
    for nome in tolte:
        m = formule[nome].match(resto)
        if not m:
            return False
        resto = resto[m.end():]
    return " ".join(resto.split()) == breve and oggetto.split()[-len(breve.split()):] == breve.split()


@pytest.mark.parametrize("oggetto,atteso,formule", CASI)
def test_proprieta_sui_casi(oggetto, atteso, formule):
    assert _solo_cancellazione(oggetto, *tb.accorcia(oggetto))


# ---------- ordine alfabetico (D-94) ----------

def test_chiave_alfabetica_ignora_maiuscole_e_accenti():
    persone = [("Mulè", "Giorgio", "c"), ("MULE", "Andrea", "b"), ("De Luca", "Piero", "a"), ("Àlfano", "Zeno", "d")]
    ordinate = sorted(persone, key=lambda p: export_sito.chiave_alfabetica(*p))
    assert [p[2] for p in ordinate] == ["d", "a", "b", "c"]


# ---------- composizione a una data: casi a mano ----------

@pytest.fixture
def con(tmp_path):
    c = db.connect(tmp_path / "u1.duckdb")
    db.init_db(c)
    c.execute("DELETE FROM periodo_senza_gruppo")
    for gid, ini in (("g1", "2022-10-18"), ("g2", "2022-10-18"), ("g3", "2023-01-10")):
        c.execute("INSERT INTO gruppo (id, ramo, nome_ufficiale, sigla, data_inizio) VALUES (?, 'camera', ?, ?, ?)",
                  [gid, f"Gruppo {gid}", gid.upper(), ini])
    persone = [("p1", "Bianchi", "Anna"), ("p2", "Àlberti", "Carlo"), ("p3", "Rossi", "Bruno"), ("p4", "Verdi", "Dario")]
    for pid, cog, nom in persone:
        c.execute("INSERT INTO persona (id, nome, cognome) VALUES (?, ?, ?)", [pid, nom, cog])
        c.execute("""INSERT INTO mandato (id, persona_id, ramo, tipo, data_inizio) VALUES (?, ?, 'camera', 'elettivo',
                     DATE '2022-10-13')""", [f"m{pid}", pid])
    ad = [("p1", "g1", "2022-10-18", "2023-01-10"), ("p1", "g3", "2023-01-10", None),  # cambio: vale il nuovo (D-32)
          ("p2", "g1", "2022-10-18", None), ("p3", "g2", "2022-10-18", None)]       # p4: nessun gruppo
    for pid, gid, ini, fine in ad:
        c.execute("INSERT INTO adesione_gruppo (persona_id, gruppo_id, data_inizio, data_fine, fonte_uri) "
                  "VALUES (?, ?, ?, ?, 'test://a')", [pid, gid, ini, fine])
    yield c
    c.close()


def test_composizione_alla_data_e_giorno_del_cambio(con):
    c = export_sito.composizione_alla_data(con, "camera", date(2023, 1, 10), {})
    assert c["_membri"]["gruppi"] == {"g1": ["p2"], "g2": ["p3"], "g3": ["p1"]}
    assert c["_membri"]["doppie"] == ["p1"]                       # due adesioni nel giorno del cambio
    assert [s["persona_id"] for s in c["senza_gruppo"]] == ["p4"]
    # non documentato in periodo_senza_gruppo e mandato senza fonte_uri: nessun periodo iniziale automatico (D-162)
    assert c["senza_gruppo"][0]["motivo"] == "dato_non_disponibile"
    con.execute("UPDATE mandato SET fonte_uri = 'test://m4' WHERE id = 'mp4'")
    c = export_sito.composizione_alla_data(con, "camera", date(2023, 1, 10), {})
    assert c["senza_gruppo"] == [{"persona_id": "p4", "fonte_uri": "test://m4", "motivo": None}]  # D-162
    assert sum(g["seggi"] for g in c["gruppi"]) + len(c["senza_gruppo"]) + c["seggi_vacanti"] == c["seggi_totali"]
    assert c["seggi_totali"] == 400 and c["seggi_vacanti"] == 396


def test_membri_in_ordine_alfabetico_e_gruppo_nato_dopo(con):
    c22 = export_sito.composizione_alla_data(con, "camera", date(2022, 10, 18), {})
    assert c22["_membri"]["gruppi"]["g1"] == ["p2", "p1"]         # Àlberti prima di Bianchi
    oggi = export_sito.composizione_alla_data(con, "camera", date(2024, 1, 1), {})
    g3 = {"id": "g3", "data_inizio": date(2023, 1, 10)}
    m = export_sito._membri_gruppo(g3, c22, oggi)
    assert m["membri_2022"] == [] and m["motivo_membri_2022"] == "gruppo_costituito_dopo_la_data"
    assert m["membri_oggi"] == ["p1"]


# ---------- DB e export reali ----------

@pytest.fixture(scope="module")
def dbreale():
    if not config.DB_PATH.exists():
        pytest.skip("DB non presente")
    c = db.connect(read_only=True)
    yield c
    c.close()


def _sito(rel: str) -> dict:
    path = config.SITE_DIR / rel
    if not path.exists():
        pytest.skip("export del sito non presente")
    return json.loads(path.read_text(encoding="utf-8"))


def test_nessuna_adesione_prima_del_18_10_2022(dbreale):
    prima = date(2022, 10, 18)
    q = dbreale.execute("SELECT min(data_inizio), count(*) FILTER (WHERE data_inizio < ?) FROM adesione_gruppo",
                        [prima]).fetchone()
    assert q == (prima, 0)


def test_composizione_2022_alla_prima_data_con_tutti_i_gruppi_iniziali(dbreale):
    """U2 (decisione della redazione del 07/11/2026): al 27/10/2022 esistono tutti i gruppi costituiti a inizio legislatura
    (Camera: Noi Moderati e AVS dal 27/10/2022) e ciascuno ha seggi; il giorno prima no."""
    assert config.DATA_COMPOSIZIONE_2022 == date(2022, 10, 27)
    iniziali = [r[0] for r in dbreale.execute("SELECT id FROM gruppo WHERE data_inizio <= ? ORDER BY id",
                                               [config.DATA_COMPOSIZIONE_2022]).fetchall()]
    dopo = [r[0] for r in dbreale.execute("SELECT id FROM gruppo WHERE data_inizio > ?",
                                           [config.DATA_COMPOSIZIONE_2022]).fetchall()]
    assert dopo == ["camera_gr4211"]  # Italia Viva della Camera, costituito il 20/11/2023
    for ramo in ("camera", "senato"):
        c = export_sito.composizione_alla_data(dbreale, ramo, config.DATA_COMPOSIZIONE_2022, {})
        assert all(g["seggi"] > 0 for g in c["gruppi"])
        assert {g["gruppo_id"] for g in c["gruppi"]} == {g for g in iniziali if g.startswith(ramo)}
    giorno_prima = export_sito.composizione_alla_data(dbreale, "camera", date(2022, 10, 26), {})
    assert {"camera_gr4152", "camera_gr4154"}.isdisjoint(g["gruppo_id"] for g in giorno_prima["gruppi"])


@pytest.mark.parametrize("quando", ["2022", "oggi"])
def test_composizione_reale_somme_e_una_sola_adesione(dbreale, quando):
    home = _sito("home.json")
    d = config.DATA_COMPOSIZIONE_2022 if quando == "2022" else date.fromisoformat(home["aggiornato_il"])
    documentati = {(r[0], r[1]) for r in dbreale.execute("SELECT persona_id, ramo FROM periodo_senza_gruppo").fetchall()}
    for ramo in ("camera", "senato"):
        c = export_sito.composizione_alla_data(dbreale, ramo, d, {})
        m = c["_membri"]
        assert sum(g["seggi"] for g in c["gruppi"]) + len(c["senza_gruppo"]) + c["seggi_vacanti"] == c["seggi_totali"]
        assert m["doppie"] == [] and m["non_in_carica"] == []   # nessuna adesione doppia né di chi non è in carica
        tutti = [p for ps in m["gruppi"].values() for p in ps]
        assert len(tutti) == len(set(tutti))
        # senza gruppo solo nei periodi documentati di D-35 (periodo_senza_gruppo, con la scheda ufficiale) o nel
        # periodo iniziale automatico (D-51, D-162: nessuna adesione dall'inizio del mandato, fonte del mandato)
        automatici = export_sito.iniziali_automatici(dbreale, ramo, d)
        assert all(((s["persona_id"], ramo) in documentati or s["persona_id"] in automatici) and s["fonte_uri"]
                   for s in c["senza_gruppo"]), c["senza_gruppo"]
        if quando == "2022":
            atteso = next(x for x in home["composizione_2022"] if x["ramo"] == ramo)
            assert {g["gruppo_id"]: g["seggi"] for g in c["gruppi"]} == {g["gruppo_id"]: g["seggi"] for g in atteso["gruppi"]}


def test_composizione_oggi_uguale_a_quella_gia_esportata(dbreale, export_allineato):
    """La ricostruzione per data alla data dei dati coincide con `composizione` (adesioni e mandati aperti), che resta
    invariata."""
    home = _sito("home.json")
    for c in home["composizione"]:
        r = export_sito.composizione_alla_data(dbreale, c["ramo"], date.fromisoformat(c["alla_data"]), {})
        assert {g["gruppo_id"]: g["seggi"] for g in r["gruppi"]} == {g["gruppo_id"]: g["seggi"] for g in c["gruppi"]}
        assert (r["in_carica"], r["seggi_totali"], r["seggi_vacanti"]) == (c["in_carica"], c["seggi_totali"], c["seggi_vacanti"])
        per_id = lambda xs: sorted(xs, key=lambda x: x["persona_id"])  # noqa: E731
        assert per_id(r["senza_gruppo"]) == per_id(c["senza_gruppo"])


def test_composizione_2022_dati_al_07_11_2026():
    home = _sito("home.json")
    c = {x["ramo"]: x for x in home["composizione_2022"]}
    assert all(x["alla_data"] == "2022-10-27" for x in c.values())
    seggi = {g["gruppo_id"]: g["seggi"] for g in c["camera"]["gruppi"]}
    assert (seggi["camera_gr4111"], seggi["camera_gr4152"], seggi["camera_gr4154"]) == (9, 9, 12)
    assert (c["camera"]["seggi_totali"], c["camera"]["seggi_vacanti"], c["camera"]["senza_gruppo"]) == (400, 0, [])
    assert sum(g["seggi"] for g in c["camera"]["gruppi"]) == 400
    assert c["senato"]["seggi_totali"] == 206 and [s["persona_id"] for s in c["senato"]["senza_gruppo"]] == ["carlo-rubbia"]


def test_gruppi_membri_ordinati_e_coerenti(dbreale, export_allineato):
    nomi = {r[0]: (r[1], r[2]) for r in dbreale.execute("SELECT id, cognome, nome FROM persona").fetchall()}
    file = sorted((config.SITE_DIR / "gruppi").glob("*.json"))
    if not file:
        pytest.skip("export del sito non presente")
    for f in file:
        g = json.loads(f.read_text(encoding="utf-8"))
        for campo in ("membri_2022", "membri_oggi"):
            chiavi = [export_sito.chiave_alfabetica(*nomi[p], p) for p in g[campo]]
            assert chiavi == sorted(chiavi), (f.name, campo)
        assert len(g["membri_oggi"]) == g["seggi"], f.name
        assert bool(g["membri_2022"]) != bool(g["motivo_membri_2022"]), f.name


def _archivio() -> list[dict]:
    file = sorted((config.SITE_DIR / "votazioni" / "archivio").glob("[0-9]*.json"))
    if not file:
        pytest.skip("export del sito non presente")
    return [v for f in file for v in json.loads(f.read_text(encoding="utf-8"))["votazioni"]]


def test_testo_breve_su_tutte_le_votazioni_reali(capsys):
    """Proprietà su ogni votazione reale: solo cancellazioni di formule dell'elenco, mai vuoto; riporta i conteggi."""
    vs = _archivio()
    accorciate = Counter()
    for v in vs:
        breve, tolte = tb.accorcia(v["oggetto"])
        assert breve == v["oggetto_breve"] and breve.strip(), v["id"]
        assert _solo_cancellazione(v["oggetto"], breve, tolte), v["id"]
        accorciate[(v["ramo"], bool(tolte))] += 1
    with capsys.disabled():
        print(f"\ntesto breve: {len(vs)} votazioni, accorciate {dict(accorciate)}")
    assert sum(accorciate.values()) == len(vs)


def test_titolo_breve_e_motivo(dbreale):
    vs = _archivio()
    for v in vs:
        assert (v["titolo_breve"] is None) == (v["motivo_titolo_breve"] is not None), v["id"]
        if v["titolo_breve"]:
            assert v["titolo_breve_fonte_uri"], v["id"]


def test_ultime_quattro_principali():
    home = _sito("home.json")
    u = home["ultime_principali"]
    assert len(u) == config.EXPORT_ULTIME_PRINCIPALI == 4
    chiavi = [(v["data"], v["seduta"] or 0, v["numero"] or 0) for v in u]
    assert chiavi == sorted(chiavi, reverse=True)
    principali = [v for v in _archivio() if v["is_principale"]]
    assert {v["esito"] for v in principali} <= {"approvata", "respinta"}
    attese = sorted(principali, key=lambda v: (v["data"], v["seduta"] or 0, v["numero"] or 0, v["id"]), reverse=True)[:config.EXPORT_ULTIME_PRINCIPALI]
    assert [v["id"] for v in u] == [v["id"] for v in attese]
    for v in u:
        assert v["oggetto_breve"] and v["fonte_uri"] and v["fonte"] and v["esito"]


def test_foto_licenza_in_ogni_profilo():
    file = [f for f in (config.SITE_DIR / "parlamentari").glob("*.json")
            if f.name != "index.json" and "-senza-tema" not in f.name]
    if not file:
        pytest.skip("export del sito non presente")
    for f in file:
        p = json.loads(f.read_text(encoding="utf-8"))
        if p["foto_url"]:
            assert p["foto_licenza"]["stato"] == "non_chiara" and p["foto_licenza"]["fonte_uri"], f.name


# ---------- dataset aperto ----------

def _open(nome: str) -> list[dict]:
    path = config.OPEN_DIR / nome
    if not path.exists():
        pytest.skip("dataset aperto non presente")
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_esclusa_dal_conteggio_solo_verifiche_e_controprove():
    rs = _open("votazioni.csv")
    for r in rs:
        assert (r["esclusa_dal_conteggio"] == "true") == (r["tipo"] in ("verifica_numero_legale", "controprova")), r["id"]
    # numeri al 22/10/2026 (DATA_NOTES): tutte del Senato
    esclusi = Counter((r["ramo"], r["tipo"]) for r in rs if r["esclusa_dal_conteggio"] == "true")
    assert set(esclusi) <= {("senato", "verifica_numero_legale"), ("senato", "controprova")}


def test_manifest_descrive_ogni_file():
    path = config.OPEN_DIR / "manifest.json"
    if not path.exists():
        pytest.skip("dataset aperto non presente")
    m = json.loads(path.read_text(encoding="utf-8"))
    for v in m["file"]:
        assert v["descrizione"] and v["perimetro"], v["file"]
        if v["file"].endswith((".csv", ".parquet")):
            assert v["colonne"] and all(c["nome"] and c["significato"] for c in v["colonne"]), v["file"]


def test_composizione_gruppi_date_somme():
    rami = _open("composizione_rami_date.csv")
    gruppi = _open("composizione_gruppi_date.csv")
    for r in rami:
        seggi = sum(int(g["seggi"]) for g in gruppi if (g["ramo"], g["data"]) == (r["ramo"], r["data"]))
        assert seggi + int(r["senza_gruppo"]) + int(r["seggi_vacanti"]) == int(r["seggi_totali"]), r


# ---------- non regressione ----------

def test_confronto_ignora_campi_nuovi_e_float():
    prima = {"a": 1, "b": [1.0, {"c": "x"}], "run_controlli": "1"}
    dopo = {"a": 1, "b": [1.0 + 1e-15, {"c": "x", "nuovo": 2}], "run_controlli": "2", "nuovo": True}
    assert confronta_export.differenze(prima, dopo) == []
    assert confronta_export.differenze({"a": 1}, {"a": 2}) == [".a: 1 → 2"]
    assert confronta_export.differenze({"a": [1, 2]}, {"a": [1]}) == [".a: 2 elementi prima, 1 dopo"]
