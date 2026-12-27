"""Classificazione tematica senza LLM (T2.3, D-63).

Unità = provvedimento (`atto.id_ddl_senato`, D-39): tutte le letture hanno lo stesso tema. Il tema viene solo da dati
ufficiali o da una scelta della redazione:

1. commissione primaria di assegnazione del Senato (`atto_commissione`) -> temi candidati
   (`commissioni_temi.csv`, approvata dalla redazione l'01/11/2026);
   - un solo candidato: tema assegnato, metodo `regola_commissione`;
   - più candidati: candidati ordinati per punteggio di parole chiave (include/esclude di temi.csv su titolo e
     descrittori TESEO), metodo `teseo_parole_chiave`, stato `da_revisionare`: decide la redazione;
   - nessuna commissione: tema NULL con il motivo;
2. `override_temi.csv` prevale sempre (metodo `override`). D-76: le righe con un tema rimosso dalla fusione dei temi
   (config.FUSIONE_TEMI) hanno il tema assorbente e la traccia nelle colonne `*_fuso_da`, copiate in provvedimento_tema.
3. D-70: Doc. II (modifiche al Regolamento) e Doc. XXII (commissioni d'inchiesta) collegati a votazioni senza atto sono
   provvedimenti a sé (`votazione_documento.documento_id`): Doc. II -> istituzioni-riforme (metodo `regola_categoria`),
   Doc. XXII senza tema, in revisione_temi.csv (sceglie la redazione).

Votazioni (`votazione_tema`, una riga per votazione): tema del provvedimento collegato in `votazione_atto`
(metodo `ereditato`, solo se il provvedimento ha stato `assegnato`); ordini del giorno della Camera senza atto
collegato: numero ufficiale "9/NNNN/n" nell'oggetto -> atto NNNN della Camera, con il controllo di coerenza di D-57
(metodo `numero_odg`). Tutto il resto: tema NULL con il motivo. Nessuna classificazione nel merito.

Le tabelle `provvedimento_tema` e `votazione_tema` sono derivate: si ricalcolano da zero a ogni run.
"""

from __future__ import annotations

import csv
import html
import logging
import re
import unicodedata
from collections import defaultdict

import duckdb

import config
from principali import SQL_REGOLA
from transform_atti import incoerenza_numero_oggetto

log = logging.getLogger("classify_temi")

METODI_PROVVEDIMENTO = ("regola_commissione", "teseo_parole_chiave", "override", "regola_categoria")
METODI_VOTAZIONE = ("ereditato", "numero_odg")

# "Ordine del giorno n. 9/1532-bis/12": numero dell'atto (con bis/ter… e la lettera della lettura successiva B/C/D),
# eventuale "-A" (testo della commissione, non fa parte del numero, come in D-57). Gli altri formati ("-R", "-AR",
# "T.U.") e due numeri diversi nello stesso oggetto: tema NULL, motivo `formato_odg_non_riconosciuto` (D-64)
ODG_NUMERO = re.compile(r"\b9/([^/\s]+)/\d+", re.IGNORECASE)
ODG_ATTO = re.compile(r"^(\d+(?:-(?:bis|ter|quater|quinquies))?(?:-[bcd])?)(?:-a)?$", re.IGNORECASE)


# ---------- Parole chiave ----------------------------------------------------------

def normalizza_testo(s: str | None) -> list[str]:
    """Parole in minuscolo, senza accenti né apostrofi (TESEO scrive "SANITA'")."""
    t = unicodedata.normalize("NFKD", (s or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", t)


def termini(cella: str | None) -> list[str]:
    """Termini di una cella include/esclude: separati da ';', alternative con '/', senza le parentesi."""
    out = []
    for t in (cella or "").split(";"):
        t = re.sub(r"\([^)]*\)", " ", t)
        out += [x.strip() for x in t.split("/") if x.strip()]
    return out


def _radice(parola: str) -> str:
    if len(parola) <= config.TEMI_PAROLA_ESATTA_MAX:
        return parola
    return parola[:min(len(parola) - 1, config.TEMI_PREFISSO_MAX)]


def termine_presente(termine: str, parole_testo: list[str]) -> bool:
    """Ogni parola piena del termine compare nel testo (uguale se corta, per prefisso se lunga)."""
    parole = [p for p in normalizza_testo(termine) if p not in config.TEMI_PAROLE_VUOTE and len(p) > 1]  # "d'attesa"
    if not parole:
        return False
    for p in parole:
        r = _radice(p)
        corta = len(p) <= config.TEMI_PAROLA_ESATTA_MAX
        if not any(w == r if corta else w.startswith(r) for w in parole_testo):
            return False
    return True


def punteggio(tema: dict, testo: str) -> int:
    """Termini di `include` trovati meno termini di `esclude` trovati."""
    parole = normalizza_testo(testo)
    return (sum(termine_presente(t, parole) for t in termini(tema.get("include")))
            - sum(termine_presente(t, parole) for t in termini(tema.get("esclude"))))


def ordina_candidati(candidati: list[str], temi: dict[str, dict], testo: str) -> tuple[list[tuple[str, int]], float | None]:
    """Candidati per punteggio decrescente (a parità, l'ordine della mappatura) e confidenza del primo:
    quota del suo punteggio sulla somma dei punteggi positivi; NULL se nessun candidato ha punteggio positivo."""
    punti = [(t, punteggio(temi[t], testo)) for t in candidati]
    ordinati = sorted(punti, key=lambda x: -x[1])  # sort stabile: a parità resta l'ordine della mappatura
    positivi = sum(p for _, p in ordinati if p > 0)
    conf = round(max(ordinati[0][1], 0) / positivi, 3) if positivi else None
    return ordinati, conf


# ---------- Mappature ----------------------------------------------------------------

def leggi_temi() -> dict[str, dict]:
    with open(config.TEMI_CSV, encoding="utf-8", newline="") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def leggi_commissioni_temi(temi: dict[str, dict]) -> tuple[dict[str, list[str]], str]:
    """commissione_nome -> temi candidati in ordine, e il file usato ('approvata' o 'bozza')."""
    if config.COMMISSIONI_TEMI_CSV.exists():
        path, stato = config.COMMISSIONI_TEMI_CSV, "approvata"
    else:
        path, stato = config.COMMISSIONI_TEMI_BOZZA_CSV, "bozza"
        log.warning("commissioni_temi.csv non approvata: uso la bozza %s", path.name)
    out = {}
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            cand = [t.strip() for t in r["temi_candidati"].split(";") if t.strip()]
            ignoti = [t for t in cand if t not in temi]
            if ignoti:
                raise ValueError(f"{path.name}: temi non in temi.csv per {r['commissione_nome']!r}: {ignoti}")
            out[r["commissione_nome"].strip()] = cand
    return out, stato


def leggi_override(temi: dict[str, dict]) -> list[dict]:
    """Righe di override_temi.csv. `atto_id` può essere l'id di un atto o il provvedimento_id (id_ddl_senato).
    Le colonne `*_fuso_da` (D-76) devono indicare un tema rimosso dalla fusione il cui tema assorbente è quello della riga
    (o, per il secondario tolto perché uguale al primario, il primario)."""
    if not config.OVERRIDE_TEMI_CSV.exists():
        return []
    with open(config.OVERRIDE_TEMI_CSV, encoding="utf-8", newline="") as f:
        righe = [{k: (v or "").strip() or None for k, v in r.items()} for r in csv.DictReader(f)]
    righe = [r for r in righe if r.get("atto_id")]
    for r in righe:
        for campo in ("tema_primario", "tema_secondario"):
            if r.get(campo) and r[campo] not in temi:
                raise ValueError(f"override_temi.csv: {campo} {r[campo]!r} non è in temi.csv ({r['atto_id']})")
        if not r.get("tema_primario"):
            raise ValueError(f"override_temi.csv: tema_primario mancante per {r['atto_id']}")
        for campo in ("tema_primario", "tema_secondario"):
            fuso = r.get(f"{campo}_fuso_da")
            if fuso and config.FUSIONE_TEMI.get(fuso) != (r.get(campo) or r["tema_primario"]):
                raise ValueError(f"override_temi.csv: {campo}_fuso_da {fuso!r} non confluisce in "
                                 f"{r.get(campo) or r['tema_primario']!r} (config.FUSIONE_TEMI, D-76) ({r['atto_id']})")
    return righe


# ---------- Ordini del giorno della Camera ------------------------------------------

def atto_da_odg(oggetto: str | None, data_voto, atti_camera: dict[str, dict]) -> tuple[str | None, str | None]:
    """(atto_id, None) se l'oggetto contiene un solo numero "9/NNNN/n" di un atto della Camera caricato e coerente
    (D-57: stesso ramo per costruzione, voto non prima della presentazione); altrimenti (None, motivo) o (None, None)
    se l'oggetto non contiene il numero."""
    numeri = {m.lower() for m in ODG_NUMERO.findall(oggetto or "")}
    if not numeri:
        return None, None
    m = ODG_ATTO.match(numeri.pop()) if len(numeri) == 1 else None
    if not m:
        return None, "formato_odg_non_riconosciuto"
    atto = atti_camera.get(m.group(1).lower())
    if not atto:
        return None, "numero_odg_atto_non_caricato"
    motivo = incoerenza_numero_oggetto("camera", data_voto, atto)
    if motivo:
        return None, motivo.replace("numero_oggetto", "numero_odg")
    return atto["id"], None


def odg_camera(con: duckdb.DuckDBPyConnection) -> dict[str, tuple[str | None, str | None]]:
    """Votazioni della Camera senza atto collegato il cui oggetto contiene "9/NNNN/n": votazione_id -> (atto_id, motivo)."""
    atti_camera = {r[1].lower(): {"id": r[0], "ramo": "camera", "data_presentazione": r[2]} for r in con.execute(
        "SELECT id, numero, data_presentazione FROM atto WHERE ramo = 'camera' AND numero IS NOT NULL").fetchall()}
    senza_atto = con.execute("""
        SELECT v.id, v.oggetto, v.data FROM votazione v WHERE v.ramo = 'camera'
        AND NOT EXISTS (SELECT 1 FROM votazione_atto va WHERE va.votazione_id = v.id AND va.atto_id IS NOT NULL)""").fetchall()
    out = {vid: atto_da_odg(ogg, data, atti_camera) for vid, ogg, data in senza_atto}
    return {k: v for k, v in out.items() if v != (None, None)}


# ---------- Calcolo -------------------------------------------------------------------

def _provvedimenti(con: duckdb.DuckDBPyConnection, ids: set[str]) -> dict[str, dict]:
    """Dati ufficiali dei provvedimenti: atti, titolo (lettura più recente), commissioni primarie, TESEO, link."""
    atti = con.execute("""
        SELECT id, ramo, id_ddl_senato, titolo, descrittori, data_presentazione, fonte_uri FROM atto
        WHERE list_contains(?, id_ddl_senato) ORDER BY data_presentazione DESC NULLS LAST, id""", [sorted(ids)]).fetchall()
    comm = con.execute("""
        SELECT a.id_ddl_senato, ac.commissione_nome, min(ac.data_assegnazione) d FROM atto_commissione ac
        JOIN atto a ON a.id = ac.atto_id
        WHERE ac.tipo = 'primaria' AND list_contains(?, a.id_ddl_senato) GROUP BY ALL ORDER BY 1, d, 2""",
                       [sorted(ids)]).fetchall()
    # regola D-39 di etl/principali.py; lo step `principali` riscrive poi la colonna con gli stessi provvedimenti
    principali = {r[0] for r in con.execute(f"""
        SELECT DISTINCT a.id_ddl_senato FROM ({SQL_REGOLA}) r
        JOIN votazione_atto va ON va.votazione_id = r.votazione_id JOIN atto a ON a.id = va.atto_id""").fetchall()}
    out = {p: {"provvedimento_id": p, "atti": [], "titoli": [], "descrittori": [], "commissioni": [],
               "titolo": None, "link": None, "principale": p in principali} for p in ids}
    for aid, ramo, p, titolo, descr, _, uri in atti:
        d = out[p]
        d["atti"].append(aid)
        d["titoli"].append(titolo)
        if ramo == "senato" and not d["link"]:  # lettura più recente al Senato: titolo e link
            d["titolo"], d["link"] = titolo, uri
        for x in (descr or "").split(";"):
            if x.strip() and x.strip() not in d["descrittori"]:
                d["descrittori"].append(x.strip())
    for d in out.values():
        if not d["link"]:  # nessuna lettura al Senato caricata: titolo e link dell'atto della Camera più recente
            a = next((a for a in atti if a[2] == d["provvedimento_id"]), None)
            d["titolo"], d["link"] = (a[3], a[6]) if a else (None, None)
    for p, nome, _ in comm:
        if nome not in out[p]["commissioni"]:
            out[p]["commissioni"].append(nome)
    return out


# D-70: documenti come provvedimenti a sé. Doc. II (modifiche al Regolamento) -> istituzioni-riforme, regola di categoria;
# Doc. XXII (commissioni d'inchiesta) senza tema: lo sceglie la redazione (revisione_temi.csv, poi override_temi.csv).
TEMA_DOCUMENTO = {"II": "istituzioni-riforme"}
MOTIVO_DOC_XXII = "commissione_inchiesta_tema_da_scegliere"


def _documenti(con: duckdb.DuckDBPyConnection) -> tuple[dict[str, dict], dict[str, dict], dict[str, str]]:
    """(righe base di provvedimento_tema, dati per revisione_temi.csv, votazione_id -> documento_id) per i Doc. II e
    XXII collegati a votazioni senza atto. Titolo: osr:titolo (Senato) o l'oggetto ufficiale della votazione (Camera)."""
    righe_doc = con.execute("""
        SELECT d.votazione_id, d.documento_id, d.numero_romano, d.titolo, d.fonte_uri, v.oggetto, v.fonte_uri, v.tipo
        FROM votazione_documento d JOIN votazione v ON v.id = d.votazione_id
        WHERE d.numero_romano IN ('II', 'XXII')
          AND NOT EXISTS (SELECT 1 FROM votazione_atto va WHERE va.votazione_id = d.votazione_id AND va.atto_id IS NOT NULL)
        ORDER BY d.documento_id, v.tipo <> 'finale', v.id""").fetchall()
    per_voto = defaultdict(set)
    for r in righe_doc:
        per_voto[r[0]].add(r[1])
    voto_doc = {vid: docs.pop() for vid, docs in per_voto.items() if len(docs) == 1}
    principali = {r[0] for r in con.execute(f"SELECT votazione_id FROM ({SQL_REGOLA}) WHERE categoria LIKE 'finale_doc_%'").fetchall()}
    base, dati = {}, {}
    for vid, did, rom, titolo, uri_doc, oggetto, uri_voto, _ in righe_doc:
        if did in base:
            base[did]["principale"] |= vid in principali
            continue
        tema = TEMA_DOCUMENTO.get(rom)
        base[did] = {"provvedimento_id": did, "commissioni": None, "descrittori": None, "principale": vid in principali,
                     "mappatura_commissioni": None, "tema_regola_id": tema, "metodo_regola": "regola_categoria" if tema else None,
                     "stato_regola": "assegnato" if tema else "non_assegnato",
                     "motivo_nullo_regola": None if tema else MOTIVO_DOC_XXII, "confidenza": None,
                     "candidati": tema}
        t = titolo or html.unescape(html.unescape(oggetto or ""))
        dati[did] = {"provvedimento_id": did, "atti": [did], "titoli": [t], "descrittori": [], "commissioni": [],
                     "titolo": t, "link": uri_doc or uri_voto, "principale": vid in principali}
    for did, d in dati.items():
        d["principale"] = base[did]["principale"]
    return base, dati, voto_doc


def classifica_provvedimento(d: dict, mappa: dict[str, list[str]], temi: dict[str, dict]) -> dict:
    """Tema dalle regole (senza override): stato 'assegnato' | 'da_revisionare' | 'non_assegnato'."""
    r = {"tema_id": None, "metodo": None, "stato": "non_assegnato", "confidenza": None, "candidati": None,
         "motivo_nullo": None}
    if not d["commissioni"]:
        r["motivo_nullo"] = "nessuna_commissione_ne_teseo" if not d["descrittori"] else "nessuna_commissione"
        return r
    non_mappate = [c for c in d["commissioni"] if c not in mappa]
    if non_mappate:
        r["motivo_nullo"] = "commissione_non_mappata"
        return r
    candidati = []
    for c in d["commissioni"]:
        candidati += [t for t in mappa[c] if t not in candidati]
    if len(candidati) == 1:
        r.update(tema_id=candidati[0], metodo="regola_commissione", stato="assegnato", candidati=candidati[0])
        return r
    testo = " ".join(d["titoli"] + d["descrittori"])
    ordinati, conf = ordina_candidati(candidati, temi, testo)
    r.update(tema_id=ordinati[0][0], metodo="teseo_parole_chiave", stato="da_revisionare", confidenza=conf,
             candidati="; ".join(f"{t}:{p}" for t, p in ordinati))
    return r


COLONNE_PT = ["provvedimento_id", "tema_id", "tema_secondario_id", "metodo", "stato", "confidenza", "candidati",
              "motivo_nullo", "commissioni", "descrittori", "principale", "mappatura_commissioni", "nota_override",
              "tema_fuso_da", "tema_secondario_fuso_da", "tema_regola_id", "metodo_regola", "stato_regola", "motivo_nullo_regola"]


def applica_override(righe: dict[str, dict], override: list[dict], atto_prov: dict[str, str]) -> list[str]:
    """Riporta ogni riga allo stato delle regole e applica override_temi.csv. Restituisce le chiavi non trovate."""
    for r in righe.values():
        r.update(tema_id=r["tema_regola_id"], metodo=r["metodo_regola"], stato=r["stato_regola"],
                 motivo_nullo=r["motivo_nullo_regola"], tema_secondario_id=None, nota_override=None, tema_fuso_da=None,
                 tema_secondario_fuso_da=None)
    ignoti = []
    for o in override:
        p = atto_prov.get(o["atto_id"], o["atto_id"])
        if p not in righe:
            ignoti.append(o["atto_id"])
            continue
        righe[p].update(tema_id=o["tema_primario"], tema_secondario_id=o.get("tema_secondario"), metodo="override",
                        stato="assegnato", motivo_nullo=None, nota_override=o.get("note"),
                        tema_fuso_da=o.get("tema_primario_fuso_da"), tema_secondario_fuso_da=o.get("tema_secondario_fuso_da"))
    if ignoti:
        log.warning("override_temi.csv: %d righe senza provvedimento tra quelli con votazioni: %s", len(ignoti), ignoti)
    return ignoti


def temi_votazioni(con: duckdb.DuckDBPyConnection, righe: dict[str, dict], odg: dict[str, tuple],
                   voto_doc: dict[str, str] | None = None) -> list[tuple]:
    """Una riga per votazione: (votazione_id, tema_id, metodo, provvedimento_id, motivo_nullo)."""
    voti = con.execute("""
        SELECT v.id, v.tipo, list(DISTINCT a.id_ddl_senato) FILTER (WHERE a.id_ddl_senato IS NOT NULL)
        FROM votazione v LEFT JOIN votazione_atto va ON va.votazione_id = v.id LEFT JOIN atto a ON a.id = va.atto_id
        GROUP BY v.id, v.tipo""").fetchall()
    atto_prov = dict(con.execute("SELECT id, id_ddl_senato FROM atto").fetchall())
    out = []
    for vid, tipo, provs in voti:
        if tipo in config.TEMI_TIPI_SENZA_TEMA:
            out.append((vid, None, None, None, "procedurale"))
            continue
        metodo = "ereditato"
        if not provs and vid in (voto_doc or {}):
            provs = [voto_doc[vid]]  # D-70: Doc. II, Doc. XXII
        if not provs:
            atto_id, motivo = odg.get(vid, (None, None))
            if not atto_id:
                out.append((vid, None, None, None, motivo or "nessun_segnale_ufficiale"))
                continue
            provs, metodo = [atto_prov[atto_id]], "numero_odg"
        if any(p not in righe for p in provs):
            out.append((vid, None, None, None, "provvedimento_non_classificato"))  # dati cambiati dopo lo step temi
            continue
        stati = [righe[p] for p in sorted(provs)]
        assegnati = {r["tema_id"] for r in stati if r["stato"] == "assegnato"}
        prov = stati[0]["provvedimento_id"] if len(stati) == 1 else None
        if any(r["stato"] != "assegnato" for r in stati):
            motivo = ("provvedimento_in_revisione" if any(r["stato"] == "da_revisionare" for r in stati)
                      else "provvedimento_senza_tema")
            out.append((vid, None, None, prov, motivo))
        elif len(assegnati) > 1:
            out.append((vid, None, None, None, "provvedimenti_con_temi_diversi"))
        else:
            out.append((vid, assegnati.pop(), metodo, prov or ",".join(sorted(provs)), None))
    return out


def scrivi_revisione(con: duckdb.DuckDBPyConnection, righe: dict[str, dict], dati: dict[str, dict]) -> int:
    """data/processed/qa/revisione_temi.csv: provvedimenti senza tema assegnato (principali D-39 prima).
    Conserva `tema_scelto` già compilato per i provvedimenti ancora presenti."""
    path = config.REVISIONE_TEMI_CSV
    scelti = {}
    if path.exists():
        with open(path, encoding="utf-8", newline="") as f:
            scelti = {r["provvedimento_id"]: r.get("tema_scelto", "") for r in csv.DictReader(f)}
    n_voti = dict(con.execute("""SELECT a.id_ddl_senato, count(DISTINCT va.votazione_id) FROM votazione_atto va
                                 JOIN atto a ON a.id = va.atto_id GROUP BY 1""").fetchall())
    n_voti.update(con.execute("SELECT documento_id, count(DISTINCT votazione_id) FROM votazione_documento GROUP BY 1").fetchall())
    da_rivedere = [r for r in righe.values() if r["stato"] != "assegnato"]
    da_rivedere.sort(key=lambda r: (not r["principale"], -n_voti.get(r["provvedimento_id"], 0), r["provvedimento_id"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["provvedimento_id", "principale_d39", "n_votazioni", "atti", "titolo", "commissione",
                    "descrittori_teseo", "candidati_punteggio", "motivo", "link_fonte", "tema_scelto"])
        for r in da_rivedere:
            d = dati[r["provvedimento_id"]]
            w.writerow([r["provvedimento_id"], "sì" if r["principale"] else "no", n_voti.get(r["provvedimento_id"], 0),
                        "; ".join(d["atti"]), d["titolo"], " | ".join(d["commissioni"]), "; ".join(d["descrittori"]),
                        r["candidati"] or "", r["motivo_nullo"] or "candidati_multipli", d["link"] or "",
                        scelti.get(r["provvedimento_id"], "")])
    return len(da_rivedere)


def _scrivi(con: duckdb.DuckDBPyConnection, righe: dict[str, dict], voti: list[tuple]) -> None:
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute("DELETE FROM provvedimento_tema")
        con.execute("DELETE FROM votazione_tema")
        con.executemany(f"INSERT INTO provvedimento_tema ({', '.join(COLONNE_PT)}) VALUES ({', '.join('?' * len(COLONNE_PT))})",
                        [[r[c] for c in COLONNE_PT] for r in righe.values()])
        con.executemany("INSERT INTO votazione_tema (votazione_id, tema_id, metodo, provvedimento_id, motivo_nullo) "
                        "VALUES (?, ?, ?, ?, ?)", voti)
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise


def esegui(con: duckdb.DuckDBPyConnection) -> dict:
    """Step `temi`: ricalcola da zero provvedimento_tema, votazione_tema e revisione_temi.csv."""
    temi = leggi_temi()
    mappa, stato_mappa = leggi_commissioni_temi(temi)
    odg = odg_camera(con)
    atto_prov = dict(con.execute("SELECT id, id_ddl_senato FROM atto").fetchall())

    ids = {r[0] for r in con.execute("""SELECT DISTINCT a.id_ddl_senato FROM votazione_atto va JOIN atto a
                                        ON a.id = va.atto_id WHERE a.id_ddl_senato IS NOT NULL""").fetchall()}
    ids |= {atto_prov[a] for a, _ in odg.values() if a}
    dati = _provvedimenti(con, ids)
    righe = {}
    for p, d in dati.items():
        r = classifica_provvedimento(d, mappa, temi)
        righe[p] = {"provvedimento_id": p, "commissioni": " | ".join(d["commissioni"]) or None,
                    "descrittori": "; ".join(d["descrittori"]) or None, "principale": d["principale"],
                    "mappatura_commissioni": stato_mappa if d["commissioni"] else None,
                    "tema_regola_id": r["tema_id"], "metodo_regola": r["metodo"], "stato_regola": r["stato"],
                    "motivo_nullo_regola": r["motivo_nullo"], "confidenza": r["confidenza"], "candidati": r["candidati"]}
    base_doc, dati_doc, voto_doc = _documenti(con)
    righe.update(base_doc)
    dati.update(dati_doc)
    applica_override(righe, leggi_override(temi), atto_prov)
    voti = temi_votazioni(con, righe, odg, voto_doc)
    _scrivi(con, righe, voti)
    n_rev = scrivi_revisione(con, righe, dati)
    riepilogo = {"provvedimenti": len(righe), "in_revisione": n_rev, "votazioni": len(voti),
                 "votazioni_con_tema": sum(1 for v in voti if v[1]), "mappatura_commissioni": stato_mappa}
    log.info("temi: %s", riepilogo)
    return riepilogo


def esegui_override(con: duckdb.DuckDBPyConnection) -> dict:
    """Step `applica-override`: rilegge override_temi.csv e lo applica ai risultati delle regole già calcolati
    (colonne *_regola di provvedimento_tema), poi ricalcola votazione_tema e revisione_temi.csv."""
    cols = ", ".join(COLONNE_PT)
    righe = {r[0]: dict(zip(COLONNE_PT, r)) for r in con.execute(f"SELECT {cols} FROM provvedimento_tema").fetchall()}
    if not righe:
        raise RuntimeError("provvedimento_tema vuota: lanciare prima lo step temi")
    temi = leggi_temi()
    atto_prov = dict(con.execute("SELECT id, id_ddl_senato FROM atto").fetchall())
    _, dati_doc, voto_doc = _documenti(con)
    applica_override(righe, leggi_override(temi), atto_prov)
    voti = temi_votazioni(con, righe, odg_camera(con), voto_doc)
    _scrivi(con, righe, voti)
    n_rev = scrivi_revisione(con, righe, {**_provvedimenti(con, set(righe) - set(dati_doc)), **dati_doc})
    log.info("override applicati; provvedimenti in revisione: %d", n_rev)
    return {"in_revisione": n_rev}
