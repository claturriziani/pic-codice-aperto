"""T3.2-dati: fusione dei temi (D-76), presenze mensili, votazioni senza tema (D-67 esteso), seggi vacanti (D-38),
votazioni in aula (D-74), conteggi per tipo nelle pagine dei temi. Casi costruiti a mano e invarianti sul DB e
sull'export reali (saltati se mancano)."""

import csv
import json
import re
from collections import defaultdict
from datetime import date

import pytest

import classify_temi as ct
import config
import db
import export_schema as S
import export_sito

RIMOSSI = set(config.FUSIONE_TEMI)


# ---------- fusione dei temi: mappature ----------

def test_temi_rimossi_assenti_dalle_mappature():
    temi = ct.leggi_temi()
    assert len(temi) == 10 and not RIMOSSI & set(temi)
    assert set(config.FUSIONE_TEMI.values()) <= set(temi)
    assert sorted(int(t["ordine"]) for t in temi.values()) == list(range(1, 11))
    for path in config.MAPPATURE_DIR.glob("*.csv"):
        with open(path, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                # i temi rimossi restano solo come traccia nelle colonne *_fuso_da di override_temi.csv
                valori = {v for k, v in r.items() if not (k or "").endswith("_fuso_da")}
                assert not any(t in (v or "") for v in valori for t in RIMOSSI), (path.name, r)


def test_override_traccia_della_fusione_coerente(tmp_path, monkeypatch):
    temi = ct.leggi_temi()
    path = tmp_path / "override.csv"
    monkeypatch.setattr(config, "OVERRIDE_TEMI_CSV", path)
    intestazione = "atto_id,tema_primario,tema_secondario,note,tema_primario_fuso_da,tema_secondario_fuso_da\n"
    path.write_text(intestazione + "1,giustizia-sicurezza,,n,diritti-famiglia,\n"
                                   "2,giustizia-sicurezza,,n,,diritti-famiglia\n"          # secondario tolto: uguale al primario
                                   "3,esteri-difesa-ue,istituzioni-riforme,n,,immigrazione-cittadinanza\n", encoding="utf-8")
    righe = ct.leggi_override(temi)
    assert [r["tema_primario_fuso_da"] for r in righe] == ["diritti-famiglia", None, None]
    path.write_text(intestazione + "1,sanita,,n,diritti-famiglia,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="non confluisce"):
        ct.leggi_override(temi)
    path.write_text(intestazione + "1,diritti-famiglia,,n,,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="non è in temi.csv"):
        ct.leggi_override(temi)


def test_applica_override_copia_la_traccia():
    righe = {"p": {"tema_regola_id": None, "metodo_regola": None, "stato_regola": "non_assegnato",
                   "motivo_nullo_regola": "x"}}
    ct.applica_override(righe, [{"atto_id": "p", "tema_primario": "giustizia-sicurezza", "tema_secondario": None,
                                 "note": "n", "tema_primario_fuso_da": "diritti-famiglia", "tema_secondario_fuso_da": None}], {})
    assert (righe["p"]["tema_id"], righe["p"]["metodo"], righe["p"]["tema_fuso_da"]) == (
        "giustizia-sicurezza", "override", "diritti-famiglia")
    ct.applica_override(righe, [], {})  # da zero: la traccia sparisce con l'override
    assert righe["p"]["tema_fuso_da"] is None and righe["p"]["tema_id"] is None


# ---------- seggi vacanti (D-38) ----------

@pytest.fixture
def con_mandati(tmp_path, monkeypatch):
    c = db.connect(tmp_path / "m.duckdb")
    db.init_db(c)
    monkeypatch.setattr(config, "SEGGI_ELETTIVI", {"camera": 3, "senato": 2})

    def mandato(pid, inizio, fine=None, collegio=None, sistema="plurinominale"):
        c.execute("INSERT INTO persona (id, nome, cognome) VALUES (?, 'N', ?) ON CONFLICT DO NOTHING", [pid, pid])
        c.execute("""INSERT INTO mandato (id, persona_id, ramo, tipo, data_inizio, data_fine, collegio, sistema, fonte_uri)
                     VALUES (?, ?, 'camera', 'elettivo', ?, ?, ?, ?, ?)""",
                  [f"m_{pid}", pid, inizio, fine, collegio, sistema, f"test://{pid}"])
    yield c, mandato
    c.close()


def test_vacante_dal_giorno_dopo_la_fine_del_mandato(con_mandati):
    c, mandato = con_mandati
    for p in ("a", "b"):
        mandato(p, date(2022, 10, 13))
    mandato("c", date(2022, 10, 13), date(2024, 5, 3))
    assert export_sito.vacanti_dal(c, "camera", 2, date(2026, 10, 15)) == (date(2024, 5, 4), ["test://c"])


def test_vacanti_coperti_in_parte_dal_collegio_uninominale(con_mandati):
    # due seggi si liberano in date diverse, uno è coperto: il conteggio non dice quale; il collegio uninominale sì
    c, mandato = con_mandati
    mandato("a", date(2022, 10, 13))
    mandato("b", date(2022, 10, 13), date(2026, 7, 22), "CAL - U05", "uninominale")
    mandato("c", date(2022, 10, 13), date(2026, 9, 15), "ABR - U01", "uninominale")
    mandato("d", date(2026, 10, 1), None, "CAL - U05", "uninominale")
    assert export_sito.vacanti_dal(c, "camera", 2, date(2026, 10, 15)) == (date(2026, 9, 16), ["test://c"])


def test_vacanti_non_ricavabili_restano_null(con_mandati):
    c, mandato = con_mandati
    mandato("a", date(2022, 10, 13))
    mandato("b", date(2022, 10, 13), date(2026, 7, 22))
    mandato("c", date(2022, 10, 13), date(2026, 9, 15))
    mandato("d", date(2026, 10, 1))
    assert export_sito.vacanti_dal(c, "camera", 2, date(2026, 10, 15)) == (None, [])


def test_composizione_vacanti_senza_data_vuole_il_motivo():
    base = dict(ramo="camera", alla_data=date(2026, 10, 15), in_carica=0, seggi_totali=1, seggi_vacanti=1,
                vacanti_dal=None, vacanti_fonte_uri=[], senza_gruppo=[], gruppi=[])
    with pytest.raises(ValueError, match="senza data"):
        S.Composizione.model_validate(base)
    S.Composizione.model_validate({**base, "motivo": "dato_non_disponibile"})


def test_composizione_conta_i_senza_gruppo():
    """D-155: seggi dei gruppi + parlamentari senza gruppo = in carica; un senza gruppo non è un seggio vacante."""
    base = dict(ramo="senato", alla_data=date(2026, 11, 20), in_carica=1, seggi_totali=1, seggi_vacanti=0,
                vacanti_dal=None, vacanti_fonte_uri=[], gruppi=[])
    S.Composizione.model_validate({**base, "senza_gruppo": [{"persona_id": "x", "fonte_uri": "https://www.senato.it/x"}]})
    with pytest.raises(ValueError, match="senza gruppo"):
        S.Composizione.model_validate({**base, "senza_gruppo": []})


# ---------- DB e export reali ----------

@pytest.fixture(scope="module")
def dbreale():
    if not config.DB_PATH.exists():
        pytest.skip("DB non presente")
    c = db.connect(read_only=True)
    if not c.execute("SELECT count(*) FROM presenza_mensile").fetchone()[0]:
        c.close()
        pytest.skip("step metriche non eseguito")
    yield c
    c.close()


def _sito(rel: str) -> dict:
    path = config.SITE_DIR / rel
    if not path.exists():
        pytest.skip("export del sito non presente")
    return json.loads(path.read_text(encoding="utf-8"))


def test_invarianti_della_fusione_dati_al_15_10_2026(dbreale):
    ultimo = dict(dbreale.execute("SELECT ramo, max(data) FROM votazione GROUP BY 1").fetchall())
    if ultimo != {"camera": date(2026, 10, 14), "senato": date(2026, 10, 15)}:
        pytest.skip("dati diversi da quelli del 15/10/2026: invarianti da rileggere")
    q = lambda sql: dbreale.execute(sql).fetchone()[0]  # noqa: E731
    assert q("SELECT count(*) FROM votazione") == 28377
    assert q("SELECT count(*) FROM votazione WHERE is_principale") == 793
    assert q("SELECT count(DISTINCT provvedimento_id) FROM votazione_principale") == 421
    assert q("SELECT count(*) FROM provvedimento_tema WHERE tema_id IS NOT NULL AND provvedimento_id NOT LIKE '%doc_%'") == 499
    # le sole votazioni che cambiano stato: il testo unificato del Senato (seduta 132 del 2023) con 51214 e cinque ddl
    # che erano in diritti-famiglia: prima temi diversi (nessun tema), ora tutti giustizia-sicurezza
    assert q("SELECT count(*) FROM votazione_tema WHERE tema_id IS NULL") == 4850
    assert q("""SELECT count(*) FROM votazione_tema WHERE provvedimento_id = '50970,51214,51554,52646,52833,53007'
                AND tema_id = 'giustizia-sicurezza'""") == 6


def test_temi_rimossi_assenti_dai_dati(dbreale):
    for tabella, colonne in {"tema": ["id"], "provvedimento_tema": ["tema_id", "tema_secondario_id"],
                             "votazione_tema": ["tema_id"], "profilo_tema": ["tema_id"], "affinita": ["tema_id"]}.items():
        for col in colonne:
            assert not dbreale.execute(f"SELECT count(*) FROM {tabella} WHERE list_contains(?, {col})",
                                       [sorted(RIMOSSI)]).fetchone()[0], (tabella, col)
    sbagliati = dbreale.execute("""SELECT provvedimento_id, tema_fuso_da, tema_id, tema_secondario_fuso_da,
                                          tema_secondario_id FROM provvedimento_tema
                                   WHERE tema_fuso_da IS NOT NULL OR tema_secondario_fuso_da IS NOT NULL""").fetchall()
    assert sbagliati
    for p, fp, t, fs, ts in sbagliati:
        assert fp is None or config.FUSIONE_TEMI[fp] == t, p
        assert fs is None or config.FUSIONE_TEMI[fs] == (ts or t), p
    # D-70: Doc. XXII n. 23 della Camera passa a giustizia-sicurezza, le altre commissioni d'inchiesta restano
    assert dbreale.execute("""SELECT tema_id, tema_secondario_id, tema_fuso_da FROM provvedimento_tema
                              WHERE provvedimento_id = 'camera_doc_XXII_23'""").fetchone() == (
        "giustizia-sicurezza", "lavoro-welfare", "diritti-famiglia")


def test_presenze_mensili_sommano_ai_totali_per_tutte_le_persone(dbreale):
    stat = {(r[0], r[1]): r[2:] for r in dbreale.execute(
        "SELECT persona_id, ramo, n_votazioni, n_presenze, n_assenze, n_missioni FROM statistiche_persona "
        "WHERE ramo <> 'parlamento'").fetchall()}
    mesi = {(r[0], r[1]): r[2:] for r in dbreale.execute(
        "SELECT persona_id, ramo, sum(n_votazioni), sum(n_presenze), sum(n_assenze), sum(n_missioni) "
        "FROM presenza_mensile GROUP BY ALL").fetchall()}
    persone = dbreale.execute("SELECT count(*) FROM persona").fetchone()[0]
    assert len({p for p, _ in stat}) == persone  # D-133: coerenza, non il numero fisso (627 al 12/11/2026)
    for k, totali in stat.items():
        if totali[0] is None or totali[0] == 0:  # Presidenti nel periodo della presidenza: nessun mese, mai uno zero
            assert k not in mesi, k
        else:
            assert tuple(int(x) for x in mesi[k]) == totali, k
    assert set(mesi) <= set(stat)
    # stessa formula della presenza, mese per mese
    assert not dbreale.execute("""SELECT count(*) FROM presenza_mensile WHERE NOT (
        (n_votazioni = n_missioni AND pct_presenza IS NULL)
        OR abs(pct_presenza - 100.0 * n_presenze / (n_votazioni - n_missioni)) < 1e-9)""").fetchone()[0]


def test_presenze_mensili_nei_profili_del_sito(dbreale, export_allineato):
    indice = _sito("parlamentari/index.json")
    # D-133: tanti profili quante persone nel database (627 al 12/11/2026), non un numero fisso
    assert len(indice["parlamentari"]) == dbreale.execute("SELECT count(*) FROM persona").fetchone()[0]
    for v in indice["parlamentari"]:
        p = _sito(f"parlamentari/{v['id']}.json")
        for s in p["statistiche"]:
            if s["ramo"] == "parlamento":
                continue
            mesi = [m for m in p["presenze_mensili"] if m["ramo"] == s["ramo"]]
            for campo in ("n_votazioni", "n_presenze", "n_assenze", "n_missioni"):
                attesa = s[campo] or 0
                assert sum(m[campo] for m in mesi) == attesa, (v["id"], s["ramo"], campo)
            assert len({m["mese"] for m in mesi}) == len(mesi) and all(re.fullmatch(r"\d{4}-\d{2}", m["mese"]) for m in mesi)


def test_tipi_di_votazione_dei_temi_sommano_al_totale():
    # solo i tipi di classify_votazioni.py (i valori ammessi da votazione.tipo in db/schema.sql)
    tabella = config.SCHEMA_PATH.read_text().split("CREATE TABLE IF NOT EXISTS votazione (")[1].split(");")[0]
    vincolo = re.search(r"tipo\s+TEXT NOT NULL CHECK \(tipo IN \(([^)]*)\)", tabella).group(1)
    tipi = set(re.findall(r"'([a-z_]+)'", vincolo))
    file = sorted(p for p in (config.SITE_DIR / "temi").glob("*.json"))
    if not file:
        pytest.skip("export del sito non presente")
    assert len(file) == 10
    for path in file:
        t = json.loads(path.read_text(encoding="utf-8"))
        assert set(t["n_votazioni_tema_per_tipo"]) == set(t["n_votazioni_tema"]), path.name
        for ramo, per_tipo in t["n_votazioni_tema_per_tipo"].items():
            assert sum(per_tipo.values()) == t["n_votazioni_tema"][ramo], (path.name, ramo)
            assert per_tipo.get(export_sito.TIPO_PRINCIPALE, 0) == t["n_votazioni_principali_tema"].get(ramo, 0)
            assert set(per_tipo) <= tipi | {export_sito.TIPO_PRINCIPALE}, (path.name, set(per_tipo) - tipi)


def test_votazioni_senza_tema_catalogo_e_profili(dbreale, export_allineato):
    indice = _sito("votazioni_senza_tema/index.json")
    catalogo = {}
    for b in indice["blocchi"]:
        for v in _sito(b["file"])["votazioni"]:
            catalogo[v["votazione_id"]] = v
    senza = dict(dbreale.execute("SELECT votazione_id, motivo_nullo FROM votazione_tema WHERE tema_id IS NULL").fetchall())
    assert {k: v["motivo_senza_tema"] for k, v in catalogo.items()} == senza
    assert indice["n_votazioni"]["parlamento"] == len(senza)
    assert all(v["mozione"] is None for v in catalogo.values() if v["sezione"] != "mozione")
    assert all(v["documenti"] for v in catalogo.values() if v["sezione"] == "immunita")
    n_file = 0
    for v in _sito("parlamentari/index.json")["parlamentari"]:
        for rel in _sito(f"parlamentari/{v['id']}.json")["file_senza_tema"]:
            n_file += 1
            f = _sito(rel)
            assert f["persona_id"] == v["id"] and f["n_votazioni"] == len(f["voti"])
            assert sum(f["per_espressione"].values()) == sum(f["per_motivo"].values()) == len(f["voti"])
            assert f["testo_voto_segreto"] == config.TESTO_VOTO_SEGRETO
            for vid, espr in f["voti"]:
                assert vid in catalogo and espr != "presidente", (rel, vid)
    assert n_file >= 600


def test_composizione_e_kpi_della_home():
    home = _sito("home.json")
    meta = _sito("meta.json")
    for c in home["composizione"]:
        # D-155, D-162: chi è in carica senza gruppo sta in `senza_gruppo`, con la fonte del periodo o del mandato
        assert sum(g["seggi"] for g in c["gruppi"]) + len(c["senza_gruppo"]) == c["in_carica"]
        assert all(s["fonte_uri"] and s["motivo"] is None for s in c["senza_gruppo"]), c["senza_gruppo"]
        assert c["in_carica"] + c["seggi_vacanti"] == c["seggi_totali"]
        assert (c["vacanti_dal"] is None) == (c["seggi_vacanti"] == 0) or c["motivo"] == "dato_non_disponibile"
    escl = {(e["ramo"], e["motivo"]): e["n_votazioni"] for e in meta["votazioni_escluse"]}
    for k in home["kpi"]:
        assert k["n_votazioni_aula"] == (k["n_votazioni"] - escl.get((k["ramo"], "verifica_numero_legale"), 0)
                                         - escl.get((k["ramo"], "controprova"), 0))


MODELLI = [  # percorso (regex) -> modello, dal più specifico
    (r"meta\.json", S.Meta), (r"home\.json", S.Home), (r"temi/[^/]+/posizioni\.json", S.PosizioniTema),
    (r"temi/[^/]+\.json", S.PaginaTema), (r"rami/[^/]+\.json", S.PaginaRamo),
    (r"coalizioni/[^/]+\.json", S.PaginaCoalizione), (r"partiti/[^/]+\.json", S.PaginaPartito),
    (r"gruppi/posizioni/[^/]+\.json", S.PosizioniGruppoTutte), (r"gruppi/[^/]+\.json", S.PaginaGruppo), (r"parlamentari/index\.json", S.IndiceParlamentari),
    (r"parlamentari/[^/]+-senza-tema(-\d{4})?\.json", S.ParlamentareSenzaTema), (r"parlamentari/[^/]+\.json", S.Parlamentare),
    (r"votazioni/index\.json", S.IndiceVotazioni), (r"votazioni/indice/\d+\.json", S.BloccoIndiceVotazioni),
    (r"votazioni/archivio/index\.json", S.IndiceArchivio), (r"votazioni/archivio/\d+\.json", S.BloccoArchivio),
    (r"votazioni/catalogo/(camera|senato)-\d+\.json", S.BloccoCatalogo), (r"votazioni/[^/]+\.json", S.PaginaVotazione), (r"affinita\.json", S.IndiceAffinita),
    (r"affinita/[^/]+\.json", S.FileAffinita), (r"sezioni/mozioni\.json", S.IndiceMozioni),
    (r"sezioni/mozioni/[^/]+\.json", S.SezioneMozioni), (r"sezioni/immunita\.json", S.SezioneImmunita),
    (r"votazioni_senza_tema/index\.json", S.IndiceSenzaTema), (r"votazioni_senza_tema/[^/]+\.json", S.BloccoSenzaTema),
]


def test_tutti_i_file_del_sito_validi_e_sotto_il_limite():
    if not config.SITE_DIR.exists():
        pytest.skip("export del sito non presente")
    per_modello = defaultdict(int)
    for path in sorted(config.SITE_DIR.rglob("*.json")):
        rel = path.relative_to(config.SITE_DIR).as_posix()
        testo = path.read_bytes()
        assert len(testo) <= config.EXPORT_MAX_BYTE, rel
        modello = next((m for rx, m in MODELLI if re.fullmatch(rx, rel)), None)
        assert modello, f"nessun modello per {rel}"
        modello.model_validate_json(testo)
        per_modello[modello.__name__] += 1
    assert per_modello["PaginaTema"] == per_modello["PosizioniTema"] == 10
