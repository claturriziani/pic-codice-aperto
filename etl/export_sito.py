"""Export dei JSON del sito (T2.7, prompt S2-06): data/processed/site/, contratto in docs/02_MODELLO_DATI.md.

Regole:
- si esporta solo se l'ultimo run di `controllo_qualita` non ha bloccanti (D-54); ogni file porta l'id del run;
- ogni file è validato con export_schema.py prima di essere scritto e non supera config.EXPORT_MAX_BYTE;
- un dato mancante è null con il motivo, mai 0; nessun colore, solo id (regola 8 di CLAUDE.md);
- testi solo da fonte ufficiale o approvati (note_anomalie.csv approvate, schede con stato 'pubblicata', testi fissi di
  config): mai `votazione.note`, `votazione_atto.nota` o le note delle mappature, che sono interne (D-46);
- le votazioni con voti Openpolis (D-27, D-44, D-61) hanno `fonte = 'openpolis'` e la nota approvata.
"""

from __future__ import annotations

import json
import math
import logging
import re
import shutil
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse

import duckdb
from pydantic import BaseModel

import config
import export_schema as S
import extract_anagrafica
import sparql_client
import mozioni as moz
import testo_breve
import tipografia
from metrics import PERIMETRO_POSIZIONI, POSIZIONI_NETTE, SCELTE, TIPI_ESCLUSI, _sql_lista

log = logging.getLogger("export_sito")

FONTI_UFFICIALI = ("camera_sparql", "senato_sparql")
TIPO_PRINCIPALE = "principale"
RAMI = ("camera", "senato")


class EsportazioneBloccata(RuntimeError):
    """L'ultimo run dei controlli ha bloccanti (D-54): nessun file viene scritto."""


class FileTroppoGrande(RuntimeError):
    pass


def righe(con: duckdb.DuckDBPyConnection, sql: str, params: list | None = None) -> list[dict]:
    cur = con.execute(sql, params or [])
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def run_controlli(con: duckdb.DuckDBPyConnection) -> str:
    """Ultimo run di controllo_qualita; errore se manca o se ha bloccanti (D-54)."""
    r = con.execute("SELECT max(run_id) FROM controllo_qualita").fetchone()[0]
    if r is None:
        raise EsportazioneBloccata("nessun run di controllo_qualita: lanciare prima --step controlli")
    n = con.execute("SELECT count(*) FROM controllo_qualita WHERE run_id = ? AND gravita = 'bloccante'", [r]).fetchone()[0]
    if n:
        raise EsportazioneBloccata(f"il run {r} ha {n} anomalie bloccanti "
                                   f"(SELECT * FROM controllo_qualita WHERE run_id = '{r}' AND gravita = 'bloccante')")
    return r


class Contesto:
    """Dati comuni a tutti i file, caricati una volta."""

    def __init__(self, con: duckdb.DuckDBPyConnection, run_id: str, refresh: bool = False):
        self.con = con
        self.run_id = run_id
        self.refresh = refresh
        self.fonti = {r["id"]: r for r in righe(con, "SELECT id, nome, url, licenza FROM fonte")}
        self.aggiornato_il = con.execute("SELECT max(fine)::DATE FROM sync_log").fetchone()[0]
        if self.aggiornato_il is None:
            raise EsportazioneBloccata("sync_log vuoto: data di aggiornamento non disponibile")
        self.ultimo_dato = {r: con.execute("SELECT max(data) FROM votazione WHERE ramo = ?", [r]).fetchone()[0]
                            for r in RAMI}
        self.scritti: dict[str, int] = {}

    def busta(self, payload: dict) -> dict:
        usate = set(FONTI_UFFICIALI) | _fonti_nel_payload(payload)
        return {"schema_versione": S.SCHEMA_VERSIONE,
                "fonte": [{k: self.fonti[f][k] for k in ("id", "nome", "url", "licenza")} for f in sorted(usate)],
                "aggiornato_il": self.aggiornato_il, "ultimo_dato": self.ultimo_dato, "run_controlli": self.run_id,
                **payload}

    def busta_json(self, modello: type[BaseModel], payload: dict) -> bytes:
        """Il file come verrebbe scritto (validato), per misurarne il peso."""
        return modello.model_validate(self.busta(payload)).model_dump_json().encode()

    def scrivi(self, percorso: str, modello: type[BaseModel], payload: dict) -> None:
        """Valida contro lo schema e scrive; errore se il file supera il limite (D-54: lo step fallisce)."""
        if errori := valori_non_validi(payload):
            raise ValueError(f"{percorso}: valori non validi (S5-01): {errori[:5]}")
        dati = modello.model_validate(self.busta(payload))
        testo = dati.model_dump_json()
        if len(testo.encode()) > config.EXPORT_MAX_BYTE:
            raise FileTroppoGrande(f"{percorso}: {len(testo.encode())} byte > {config.EXPORT_MAX_BYTE}")
        path = config.SITE_DIR / percorso
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(testo, encoding="utf-8")
        self.scritti[percorso] = len(testo.encode())


def valori_non_validi(x: Any, percorso: str = "") -> list[str]:
    """S5-01 (T5.1): numeri NaN o infiniti, e campi `pct_*` fuori da 0-100. Pydantic scriverebbe NaN come null e
    nasconderebbe l'errore: qui lo step fallisce prima di scrivere (D-54)."""
    out: list[str] = []
    if isinstance(x, dict):
        for k, v in x.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool) and str(k).startswith("pct_") and not 0 <= v <= 100:
                out.append(f"{percorso}.{k}={v}")
            out += valori_non_validi(v, f"{percorso}.{k}")
    elif isinstance(x, (list, tuple)):
        for i, v in enumerate(x):
            out += valori_non_validi(v, f"{percorso}[{i}]")
    elif isinstance(x, float) and not math.isfinite(x):
        out.append(f"{percorso}={x}")
    return out


def _fonti_nel_payload(x: Any) -> set[str]:
    """Id di fonte citati nel payload (campo `fonte` delle votazioni), per la busta del file."""
    out: set[str] = set()
    if isinstance(x, dict):
        for k, v in x.items():
            if k == "fonte" and isinstance(v, str):
                out.add(v)
            else:
                out |= _fonti_nel_payload(v)
    elif isinstance(x, list):
        for v in x:
            out |= _fonti_nel_payload(v)
    return out


# ---------- Dati di base --------------------------------------------------------------------------------------------

def carica_votazioni(con: duckdb.DuckDBPyConnection) -> dict[str, dict]:
    """Tutte le votazioni nella forma VotazioneBreve (nessun campo interno: niente note, niente atto_id)."""
    out = {}
    for r in righe(con, """
        SELECT v.id, v.ramo, v.data, s.numero AS seduta, v.numero, v.oggetto, v.tipo, v.modalita,
               v.modalita = 'segreta' AS voto_segreto, v.esito, v.presenti, v.votanti, v.favorevoli, v.contrari,
               v.astenuti, v.is_principale, vp.categoria, v.sezione, vp.provvedimento_id, vt.tema_id,
               v.fonte_id AS fonte, v.fonte_uri, na.nota AS nota_anomalia
        FROM votazione v
        LEFT JOIN seduta s ON s.id = v.seduta_id
        LEFT JOIN votazione_principale vp ON vp.votazione_id = v.id
        LEFT JOIN votazione_tema vt ON vt.votazione_id = v.id
        LEFT JOIN nota_anomalia na ON na.tipo_oggetto = 'votazione' AND na.oggetto_id = v.id AND na.stato = 'approvata'
        ORDER BY v.data, v.ramo, v.numero, v.id"""):
        out[r["id"]] = r
    return out


def votazioni_escluse(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """Votazioni escluse dalle metriche e perché, per ramo e per il Parlamento (doc 04, D-28, D-41, D-43, D-65)."""
    per_ramo = righe(con, f"""
        SELECT ramo, 'verifica_numero_legale' AS motivo, count(*) FILTER (WHERE tipo = 'verifica_numero_legale') AS n,
               'tutte le metriche' AS escluse_da FROM votazione GROUP BY ramo
        UNION ALL
        SELECT ramo, 'controprova', count(*) FILTER (WHERE tipo = 'controprova'), 'tutte le metriche'
        FROM votazione GROUP BY ramo
        UNION ALL
        SELECT ramo, 'voto_segreto', count(*) FILTER (WHERE modalita = 'segreta' AND tipo NOT IN ({_sql_lista(TIPI_ESCLUSI)})),
               'posizioni, coesione, allineamento, profili per tema e affinità (contano nella presenza)'
        FROM votazione GROUP BY ramo
        UNION ALL
        SELECT z.ramo, 'senza_tema', count(*), 'profili per tema e affinità per tema'
        FROM votazione z LEFT JOIN votazione_tema vt ON vt.votazione_id = z.id
        WHERE z.tipo NOT IN ({_sql_lista(TIPI_ESCLUSI)}) AND vt.tema_id IS NULL GROUP BY z.ramo  -- votazioni svolte (D-74, D-84)
        UNION ALL
        SELECT m.ramo, 'assente_dalla_fonte', count(*), 'tutte le metriche (assente dai dati ufficiali, D-28)'
        FROM votazione_mancante_fonte m WHERE NOT EXISTS (SELECT 1 FROM votazione v WHERE v.id = m.votazione_id)
        GROUP BY m.ramo""")
    out = [{"ramo": r["ramo"], "motivo": r["motivo"], "n_votazioni": r["n"], "escluse_da": r["escluse_da"]}
           for r in per_ramo]
    tot: dict[str, dict] = {}
    for r in out:
        t = tot.setdefault(r["motivo"], {**r, "ramo": "parlamento", "n_votazioni": 0})
        t["n_votazioni"] += r["n_votazioni"]
    return sorted(out + list(tot.values()), key=lambda r: (r["ramo"], r["motivo"]))


def escluse_per(escluse: list[dict], rami: Iterable[str]) -> list[dict]:
    rami = set(rami)
    return [r for r in escluse if r["ramo"] in rami]


def _posizione(r: dict, soggetto: str) -> dict:
    return {"soggetto_id": r[soggetto], "n_membri": r["n_membri"], "favorevoli": r["favorevoli"],
            "contrari": r["contrari"], "astenuti": r["astenuti"], "non_votanti": r["non_votanti"],
            "assenti": r["assenti"], "missione": r["missione"], "posizione": r["posizione"],
            "agreement_index": r["agreement_index"], "motivo": r["motivo_non_calcolato"]}


def carica_posizioni(con: duckdb.DuckDBPyConnection, tabella: str, colonna: str, filtro: str) -> dict[str, list[dict]]:
    """Posizioni per votazione (solo le votazioni di `filtro`), nella forma PosizioneSoggetto."""
    out: dict[str, list[dict]] = defaultdict(list)
    for r in righe(con, f"""SELECT p.* FROM {tabella} p JOIN votazione v ON v.id = p.votazione_id
                            WHERE {filtro} ORDER BY p.votazione_id, p.{colonna}"""):
        out[r["votazione_id"]].append(_posizione(r, colonna))
    return out


def coesione(con: duckdb.DuckDBPyConnection, tabella: str, colonna: str, con_parlamento: bool) -> dict[str, list[dict]]:
    """Media dell'Agreement Index per soggetto e ramo, su tutte e sulle principali (doc 04, §Coesione)."""
    parl = f"UNION ALL SELECT p.{colonna}, 'parlamento', p.agreement_index, v.is_principale FROM {tabella} p " \
           f"JOIN votazione v ON v.id = p.votazione_id" if con_parlamento else ""
    out: dict[str, list[dict]] = defaultdict(list)
    for r in righe(con, f"""
        WITH x AS (SELECT p.{colonna} AS s, v.ramo, p.agreement_index AS ai, v.is_principale AS pr
                   FROM {tabella} p JOIN votazione v ON v.id = p.votazione_id {parl})
        SELECT s, ramo, avg(ai) AS media_tutte, count(ai) AS n_tutte,
               avg(ai) FILTER (WHERE pr) AS media_principali, count(ai) FILTER (WHERE pr) AS n_principali
        FROM x GROUP BY ALL ORDER BY s, ramo"""):
        out[r["s"]].append({"ramo": r["ramo"], "media_tutte": r["media_tutte"], "n_votazioni_tutte": r["n_tutte"],
                            "media_principali": r["media_principali"], "n_votazioni_principali": r["n_principali"],
                            "motivo": None if r["media_tutte"] is not None else "nessuna_votazione"})
    return out


def profili(con: duckdb.DuckDBPyConnection) -> dict[tuple[str, str], list[dict]]:
    out: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in righe(con, "SELECT * FROM profilo_tema ORDER BY soggetto_tipo, soggetto_id, ramo, tema_id, solo_principali"):
        out[(r["soggetto_tipo"], r["soggetto_id"])].append(r)
    return out


def affinita(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """Coppie con a_id <= b_id: la tabella ha entrambi gli ordini, la matrice è simmetrica (doc 04)."""
    return righe(con, """SELECT soggetto_tipo, a_id, b_id, ramo, tema_id, n_votazioni, pct_concordanza FROM affinita
                         WHERE a_id <= b_id ORDER BY ramo, soggetto_tipo, tema_id NULLS FIRST, a_id, b_id""")


def periodi_partito(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """Periodi consecutivi di ogni persona nello stesso partito (o Misto senza componente), dai voti con gruppo
    (vista voto_partito, D-49): dal primo all'ultimo giorno di voto del periodo, con il numero di voti."""
    return righe(con, """
        WITH g AS (
            SELECT vp.persona_id, z.ramo, z.data, vp.partito_id, vp.stato_partito, count(*) AS n
            FROM voto_partito vp JOIN votazione z ON z.id = vp.votazione_id
            WHERE vp.stato_partito IS NOT NULL GROUP BY ALL
        ), isole AS (
            SELECT *, row_number() OVER (PARTITION BY persona_id, ramo ORDER BY data)
                    - row_number() OVER (PARTITION BY persona_id, ramo, partito_id, stato_partito ORDER BY data) AS isola
            FROM g
        )
        SELECT persona_id, ramo, partito_id, stato_partito, min(data) AS dal, max(data) AS al, sum(n)::INTEGER AS n_voti
        FROM isole GROUP BY persona_id, ramo, partito_id, stato_partito, isola ORDER BY persona_id, dal""")


# ---------- Provvedimenti -------------------------------------------------------------------------------------------

def _tipo_provvedimento(pid: str) -> str:
    if "_mozione_" in pid:
        return "mozione"
    if pid.startswith("fiducia_"):
        return "fiducia_governo"
    if "_doc_" in pid:
        return "documento"
    return "ddl"


def provvedimenti(con: duckdb.DuckDBPyConnection, vot: dict[str, dict], schede_aic: dict | None) -> dict[str, dict]:
    """Ogni provvedimento delle votazioni principali (D-39, D-68, D-69, D-70) nella forma Provvedimento: tutti gli atti
    collegati (letture con lo stesso id del Senato e ddl dei testi unificati in votazione_atto, ciascuno col link),
    titolo ufficiale, tema, scheda pubblicata, percorso delle votazioni principali."""
    princ = defaultdict(list)
    for v in vot.values():
        if v["is_principale"] and v["provvedimento_id"]:
            princ[v["provvedimento_id"]].append(v)
    atti = {r["id"]: r for r in righe(con, """SELECT id, ramo, numero, titolo, tipo, data_presentazione, stato,
                                              legge_numero, legge_data, url_normattiva, fonte_uri, id_ddl_senato FROM atto""")}
    per_ddl = defaultdict(list)
    for a in atti.values():
        if a["id_ddl_senato"]:
            per_ddl[a["id_ddl_senato"]].append(a["id"])
    collegati = defaultdict(list)
    for r in righe(con, "SELECT votazione_id, atto_uri, atto_id, motivo_non_collegato FROM votazione_atto ORDER BY ALL"):
        collegati[r["votazione_id"]].append(r)
    temi = {r["provvedimento_id"]: r for r in righe(con, """SELECT provvedimento_id, tema_id, tema_secondario_id, metodo,
                                                            motivo_nullo FROM provvedimento_tema""")}
    motivi_vt = dict(con.execute("SELECT votazione_id, motivo_nullo FROM votazione_tema").fetchall())
    schede = {r["provvedimento_id"]: r for r in righe(con, """SELECT provvedimento_id, titolo_chiaro, cosa_prevede, contesto,
                                                              aggiornata_il FROM scheda_editoriale WHERE stato = 'pubblicata'""")}
    documenti = defaultdict(list)
    for r in righe(con, "SELECT * FROM votazione_documento ORDER BY votazione_id, documento_id"):
        documenti[r["votazione_id"]].append(r)

    def atto_out(a: dict | None, uri: str | None = None, motivo: str | None = None) -> dict:
        if a is None:
            return {"atto_id": None, "atto_uri": uri, "ramo": None, "numero": None, "titolo": None, "tipo": None,
                    "data_presentazione": None, "stato": None, "legge_numero": None, "legge_data": None,
                    "url_normattiva": None, "fonte_uri": uri, "motivo_non_collegato": motivo}
        return {"atto_id": a["id"], "atto_uri": a["fonte_uri"], "ramo": a["ramo"], "numero": a["numero"],
                "titolo": a["titolo"], "tipo": a["tipo"], "data_presentazione": a["data_presentazione"],
                "stato": a["stato"], "legge_numero": a["legge_numero"], "legge_data": a["legge_data"],
                "url_normattiva": a["url_normattiva"], "fonte_uri": a["fonte_uri"], "motivo_non_collegato": None}

    out = {}
    for pid, vs in princ.items():
        vs.sort(key=lambda v: (v["data"], v["ramo"], v["numero"] or 0, v["id"]))
        tipo = _tipo_provvedimento(pid)
        ids, senza = list(per_ddl.get(pid, [])) if tipo == "ddl" else [], {}
        for v in vs:
            for c in collegati.get(v["id"], []):
                if c["atto_id"] and c["atto_id"] not in ids and tipo == "ddl":
                    ids.append(c["atto_id"])
                elif not c["atto_id"] and c["motivo_non_collegato"] == "atto_non_caricato":
                    senza[c["atto_uri"]] = c["motivo_non_collegato"]
        lista = sorted((atti[i] for i in ids if i in atti),
                       key=lambda a: (a["data_presentazione"] or date.max, a["ramo"], a["id"]))
        atti_out = [atto_out(a) for a in lista] + [atto_out(None, u, m) for u, m in sorted(senza.items())]
        titolo, titolo_uri, documento = None, None, None
        if tipo == "ddl" and lista:
            ultimo = max(lista, key=lambda a: (a["data_presentazione"] or date.min, a["id"]))
            titolo, titolo_uri = ultimo["titolo"], ultimo["fonte_uri"]
        elif tipo == "mozione":
            ramo, num = pid.split("_mozione_")
            num = num if num.startswith("1-") else moz.numero(int(num))
            sc = (schede_aic or {}).get((ramo, num))
            if sc and not sc.get("ambiguo") and sc["titolo"]:
                titolo, titolo_uri = sc["titolo"], sc["atto_uri"]
        elif tipo == "documento":
            docs = [d for v in vs for d in documenti.get(v["id"], []) if d["documento_id"] == pid]
            if docs:
                d = docs[0]
                documento = {k: d[k] for k in ("documento_id", "numero_romano", "numero", "tipo_documento", "titolo",
                                               "metodo", "fonte_uri")}
                titolo, titolo_uri = (d["titolo"], d["fonte_uri"]) if d["titolo"] else (vs[-1]["oggetto"], vs[-1]["fonte_uri"])
        else:  # fiducia iniziale al Governo: il testo ufficiale è l'oggetto della votazione (D-69)
            titolo, titolo_uri = vs[-1]["oggetto"], vs[-1]["fonte_uri"]
        t = temi.get(pid)
        scheda = schede.get(pid)
        out[pid] = {
            "id": pid, "tipo": tipo, "titolo": titolo, "titolo_fonte_uri": titolo_uri,
            "motivo": None if titolo else "dato_non_disponibile",
            "tema_id": t["tema_id"] if t else None, "tema_secondario_id": t["tema_secondario_id"] if t else None,
            "metodo_tema": t["metodo"] if t else None,
            "motivo_senza_tema": (t["motivo_nullo"] if t else motivi_vt.get(vs[0]["id"])) if not (t and t["tema_id"]) else None,
            "atti": atti_out, "documento": documento,
            "scheda": {k: scheda[k] for k in ("titolo_chiaro", "cosa_prevede", "contesto", "aggiornata_il")} if scheda else None,
            "percorso": [{"votazione_id": v["id"], "ramo": v["ramo"], "data": v["data"], "tipo": v["tipo"],
                          "categoria": v["categoria"], "esito": v["esito"], "fonte": v["fonte"]} for v in vs],
        }
    return out


def aggiungi_testi_brevi(con: duckdb.DuckDBPyConnection, vot: dict[str, dict], provv: dict[str, dict]) -> None:
    """titolo_breve e oggetto_breve di ogni votazione (U1, D-92 (c)). Titolo: per le votazioni con provvedimento
    (principali) il titolo del provvedimento (D-71); per le altre il titolo dell'atto collegato dalla fonte
    (votazione_atto) o, se gli atti collegati hanno lo stesso id del Senato (letture dello stesso provvedimento), quello
    dell'ultima lettura presentata, come in D-71. Altrimenti null con il motivo. Nessun titolo da altre fonti."""
    for p in provv.values():  # U2: entità HTML doppie nei titoli dei provvedimenti e dei loro atti
        p["titolo"] = tipografia.decodifica_entita_doppie(p["titolo"])
        for a in p.get("atti") or []:
            if a.get("titolo"):
                a["titolo"] = tipografia.decodifica_entita_doppie(a["titolo"])
    atti = defaultdict(list)
    for r in righe(con, """SELECT DISTINCT va.votazione_id, a.id, a.titolo, a.fonte_uri, a.id_ddl_senato, a.data_presentazione
                            FROM votazione_atto va JOIN atto a ON a.id = va.atto_id ORDER BY ALL"""):
        atti[r["votazione_id"]].append(r)
    for v in vot.values():
        titolo, uri, motivo = None, None, None
        pid = v["provvedimento_id"]
        if pid and pid in provv:
            titolo, uri = provv[pid]["titolo"], provv[pid]["titolo_fonte_uri"]
            motivo = None if titolo else "provvedimento_senza_titolo"
        else:
            ats = atti.get(v["id"], [])
            ddl = {a["id_ddl_senato"] for a in ats}
            if not ats:
                motivo = "nessun_atto_collegato"
            elif len(ats) > 1 and (len(ddl) > 1 or None in ddl):
                motivo = "piu_atti_collegati"
            else:
                ultimo = max(ats, key=lambda a: (a["data_presentazione"] or date.min, a["id"]))
                titolo, uri = ultimo["titolo"], ultimo["fonte_uri"]
                motivo = None if titolo else "atto_senza_titolo"
        # U2: entità HTML doppie decodificate e regola tipografica solo sul titolo breve (etl/tipografia.py)
        titolo = tipografia.titolo_tipografico(tipografia.decodifica_entita_doppie(titolo))
        v["titolo_breve"] = titolo
        v["titolo_breve_fonte_uri"] = uri if titolo else None
        v["motivo_titolo_breve"] = motivo
        v["oggetto"] = tipografia.decodifica_entita_doppie(v["oggetto"])
        v["oggetto_breve"] = testo_breve.oggetto_breve(v["oggetto"])


# ---------- File ----------------------------------------------------------------------------------------------------


# Firme valide per i due contatori del profilo (D-124, D-125; superano in parte D-120). Regola del ramo: una firma conta
# solo se l'atto è del ramo in cui la persona ha un mandato nella XIX legislatura (deputati: atti della Camera dai dati
# della Camera; senatori: atti del Senato dai dati del Senato). Senza controllo sulla data della firma: la Camera non
# pubblica `data_firma` e la data di presentazione escluderebbe i subentrati che firmano dopo (DATA_NOTES, «Firme degli
# atti nel profilo»; scelta della redazione del 10/11/2026). Firme ritirate (`data_ritiro` valorizzata): non contano, stessa
# regola per i due rami. Restano nel dataset aperto (`firme`) con la data del ritiro.
SQL_FIRME_VALIDE = """
    SELECT f.persona_id, f.tipo, count(*) AS n
    FROM firma_atto f JOIN atto a ON a.id = f.atto_id
    WHERE f.data_ritiro IS NULL
      AND EXISTS (SELECT 1 FROM mandato m WHERE m.persona_id = f.persona_id AND m.ramo = a.ramo)
    GROUP BY ALL"""


def conteggio_firme(con: duckdb.DuckDBPyConnection) -> dict[tuple[str, str], int]:
    """(persona_id, tipo) -> numero di firme valide (D-124, D-125). Una persona senza righe vale 0: è un valore
    verificato (nessuna firma valida nei dati del suo ramo), non un dato mancante."""
    return {(r[0], r[1]): r[2] for r in con.execute(SQL_FIRME_VALIDE).fetchall()}


def esporta(con: duckdb.DuckDBPyConnection, refresh: bool = False) -> dict[str, int]:
    """Scrive tutti i JSON del sito in una cartella nuova. Restituisce {percorso: byte}."""
    ctx = Contesto(con, run_controlli(con), refresh)
    if config.SITE_DIR.exists():
        shutil.rmtree(config.SITE_DIR)
    config.SITE_DIR.mkdir(parents=True)

    vot = carica_votazioni(con)
    escl = votazioni_escluse(con)
    righe_aic = moz._query("camera", refresh)
    schede_aic = moz.schede_camera(righe_aic) if righe_aic is not None else None
    provv = provvedimenti(con, vot, schede_aic)
    aggiungi_testi_brevi(con, vot, provv)
    prof = profili(con)
    aff = affinita(con)
    filtro_pagine = "v.is_principale OR v.sezione = 'immunita'"
    pos_g = carica_posizioni(con, "posizione_gruppo", "gruppo_id", filtro_pagine)
    pos_p = carica_posizioni(con, "posizione_partito", "partito_id", filtro_pagine)
    pos_c = carica_posizioni(con, "posizione_coalizione", "coalizione_id", filtro_pagine)
    coes_g = coesione(con, "posizione_gruppo", "gruppo_id", con_parlamento=False)
    coes_p = coesione(con, "posizione_partito", "partito_id", con_parlamento=True)
    coes_c = coesione(con, "posizione_coalizione", "coalizione_id", con_parlamento=True)
    principali = [v for v in vot.values() if v["is_principale"]]
    composizione = _composizione(con, ctx)
    # D-92 (b): composizione dopo le elezioni 2022 e oggi (data dei dati), dalle adesioni con date
    brevi = dict(con.execute("SELECT gruppo_id, nome_breve FROM gruppo_nome_breve").fetchall())
    denom = denominazioni_alla_data(con, refresh)
    comp_2022 = {r: composizione_alla_data(con, r, config.DATA_COMPOSIZIONE_2022, brevi, denom, ctx.aggiornato_il) for r in RAMI}
    comp_oggi = {r: composizione_alla_data(con, r, ctx.aggiornato_il, brevi, denom, ctx.aggiornato_il) for r in RAMI}
    kpi = _kpi(con)
    periodi = periodi_partito(con)
    gruppi = {r["id"]: r for r in righe(con, "SELECT * FROM gruppo ORDER BY ramo, id")}

    _meta(ctx, con, vot, escl)
    _home(ctx, con, vot, kpi, composizione, principali, comp_2022)
    _temi(ctx, con, vot, provv, pos_g, pos_p, prof, escl)
    _rami(ctx, kpi, composizione, gruppi, coes_g, aff, escl)
    _coalizioni(ctx, con, coes_c, prof, pos_c, principali, escl)
    _partiti(ctx, con, coes_p, prof, aff, pos_p, principali, periodi, escl)
    tutte_g = _catalogo_posizioni(ctx, con, vot)
    _gruppi(ctx, con, gruppi, composizione, coes_g, prof, aff, pos_g, principali, escl, comp_2022, comp_oggi, tutte_g, denom)
    file_st = _senza_tema_persone(ctx, con)
    _parlamentari(ctx, con, prof, periodi, principali, pos_g, file_st)
    _votazioni(ctx, con, vot, provv, pos_g, pos_p, pos_c)
    _archivio(ctx, vot)
    _affinita(ctx, aff)
    mz = _sezioni(ctx, con, vot, refresh)
    _catalogo_senza_tema(ctx, con, vot, mz)
    log.info("export sito: %d file, massimo %d byte", len(ctx.scritti), max(ctx.scritti.values()))
    return ctx.scritti


def _breve(v: dict) -> dict:
    return {k: v[k] for k in S.VotazioneBreve.model_fields}


def _meta(ctx: Contesto, con, vot: dict, escl: list[dict]) -> None:
    conteggi = []
    for ramo in (*RAMI, "parlamento"):
        f = "TRUE" if ramo == "parlamento" else f"z.ramo = '{ramo}'"
        r = con.execute(f"""
            SELECT count(*), count(*) FILTER (WHERE is_principale),
                   count(DISTINCT vp.provvedimento_id), count(*) FILTER (WHERE sezione = 'mozione'),
                   count(*) FILTER (WHERE sezione = 'immunita')
            FROM votazione z LEFT JOIN votazione_principale vp ON vp.votazione_id = z.id WHERE {f}""").fetchone()
        n_voti = con.execute(f"SELECT count(*) FROM voto v JOIN votazione z ON z.id = v.votazione_id WHERE {f}").fetchone()[0]
        mf = "TRUE" if ramo == "parlamento" else f"ramo = '{ramo}'"
        n_persone = con.execute(f"SELECT count(DISTINCT persona_id) FROM mandato WHERE {mf}").fetchone()[0]
        conteggi.append({"ramo": ramo, "n_votazioni": r[0], "n_votazioni_principali": r[1],
                         "n_provvedimenti_principali": r[2], "n_votazioni_mozioni": r[3], "n_votazioni_immunita": r[4],
                         "n_voti": n_voti, "n_persone": n_persone})
    op = [{"votazione_id": r["id"], "ramo": r["ramo"], "data": r["data"], "n_voti": r["n"], "fonte_uri": r["fonte_uri"],
           "nota_anomalia": vot[r["id"]]["nota_anomalia"]}
          for r in righe(con, """SELECT v.id, v.ramo, v.data, v.fonte_uri, count(x.persona_id) AS n FROM votazione v
                                 LEFT JOIN voto x ON x.votazione_id = v.id WHERE v.fonte_id = 'openpolis'
                                 GROUP BY ALL ORDER BY v.data""")]
    mancanti = dict(con.execute("""SELECT ramo, count(*) FROM votazione_mancante_fonte m
                                   WHERE NOT EXISTS (SELECT 1 FROM votazione v WHERE v.id = m.votazione_id)
                                   GROUP BY ALL""").fetchall())
    anomalie = dict(con.execute(f"SELECT ramo, count(*) FROM ({SQL_ANOMALIE_FONTE}) GROUP BY ALL").fetchall())
    ritirate = {r[0]: r[1:] for r in con.execute("""
        SELECT a.ramo, count(*), count(*) FILTER (WHERE f.tipo = 'primo_firmatario'),
               count(*) FILTER (WHERE f.tipo = 'cofirmatario')
        FROM firma_atto f JOIN atto a ON a.id = f.atto_id WHERE f.data_ritiro IS NOT NULL GROUP BY ALL""").fetchall()}
    agg_ramo = {r: con.execute("SELECT max(fine)::DATE FROM sync_log WHERE starts_with(passo, ?) AND esito IN ('ok', 'warning')",
                               [f"votazioni_{r}_"]).fetchone()[0] for r in RAMI}
    ctx.scrivi("meta.json", S.Meta, {
        "aggiornato_il_ramo": agg_ramo, "conteggi": conteggi,
        "aggiornamento": {"giorni_votazioni": config.NOTTE_GIORNI_VOTAZIONI, "giorni_atti": config.NOTTE_GIORNI_ATTI,
                          "tentativi_extra": config.NOTTE_TENTATIVI_EXTRA,
                          "attesa_minuti": round(config.NOTTE_ATTESA_TENTATIVO / 60),
                          "notti_prima_del_fallimento": config.NOTTE_MAX_NOTTI_SENZA_AGGIORNAMENTO}, "votazioni_escluse": escl, "votazioni_openpolis": op,
        "firme_ritirate": [{"ramo": r, "n": ritirate.get(r, (0, 0, 0))[0], "n_primo_firmatario": ritirate.get(r, (0, 0, 0))[1],
                            "n_cofirmatario": ritirate.get(r, (0, 0, 0))[2]} for r in ("camera", "senato")],
        "n_votazioni_mancanti_fonte": {r: mancanti.get(r, 0) for r in RAMI},
        "n_anomalie_fonte": {r: anomalie.get(r, 0) for r in RAMI},
        "soglie": {"maggioranza_gruppo": config.SOGLIA_MAGGIORANZA_GRUPPO,
                   "divario_diviso": config.SOGLIA_DIVARIO_DIVISO, "presenza_gruppo": config.SOGLIA_PRESENZA_GRUPPO,
                   "anomalie_fonte": config.SOGLIA_ANOMALIE_FONTE, "pochi_dati": config.SOGLIA_POCHI_DATI}})


# Anomalie di fonte (D-23), come il controllo `totali_anomalia_fonte` (checks.controllo_totali_votazione): totali
# ufficiali diversi dai voti individuali, che coincidono con i voti come pubblicati dalla fonte. Solo campi ufficiali.
SQL_ANOMALIE_FONTE = """
    WITH nostri AS (
        SELECT votazione_id, count(*) FILTER (WHERE espressione = 'favorevole') AS fav,
               count(*) FILTER (WHERE espressione = 'contrario') AS con,
               count(*) FILTER (WHERE espressione = 'astenuto') AS ast
        FROM voto GROUP BY votazione_id)
    SELECT v.id AS votazione_id, v.ramo, v.data, v.favorevoli AS favorevoli_ufficiali, v.contrari AS contrari_ufficiali,
           v.astenuti AS astenuti_ufficiali, coalesce(n.fav, 0) AS favorevoli_voti_individuali,
           coalesce(n.con, 0) AS contrari_voti_individuali, coalesce(n.ast, 0) AS astenuti_voti_individuali, v.fonte_uri
    FROM votazione v
    LEFT JOIN nostri n ON n.votazione_id = v.id
    JOIN conteggio_fonte f ON f.votazione_id = v.id
    WHERE v.fonte_id <> 'openpolis' AND v.modalita IN ('nominale', 'appello')
      AND v.favorevoli IS NOT NULL AND v.contrari IS NOT NULL AND v.astenuti IS NOT NULL
      AND NOT (v.favorevoli = coalesce(n.fav, 0) AND v.contrari = coalesce(n.con, 0) AND v.astenuti = coalesce(n.ast, 0))
      AND f.favorevoli = coalesce(n.fav, 0) AND f.contrari = coalesce(n.con, 0) AND f.astenuti = coalesce(n.ast, 0)"""


def _composizione(con, ctx: Contesto) -> dict[str, dict]:
    """Seggi per gruppo: adesioni e mandati ancora aperti nella fonte (data_fine NULL), alla data di aggiornamento."""
    out = {}
    for ramo in RAMI:
        rs = righe(con, """
            SELECT g.id AS gruppo_id, g.nome_ufficiale AS nome, g.sigla, count(DISTINCT a.persona_id) AS seggi
            FROM adesione_gruppo a JOIN gruppo g ON g.id = a.gruppo_id
            JOIN mandato m ON m.persona_id = a.persona_id AND m.ramo = g.ramo AND m.data_fine IS NULL
            WHERE g.ramo = ? AND a.data_fine IS NULL GROUP BY ALL ORDER BY seggi DESC, g.id""", [ramo])
        in_carica, elettivi = con.execute("""SELECT count(DISTINCT persona_id), count(DISTINCT persona_id) FILTER (WHERE tipo = 'elettivo')
                                             FROM mandato WHERE ramo = ? AND data_fine IS NULL""", [ramo]).fetchone()
        seggi_elettivi = config.SEGGI_ELETTIVI[ramo]
        vacanti = seggi_elettivi - elettivi
        if vacanti < 0:
            raise ValueError(f"{ramo}: {elettivi} parlamentari elettivi in carica, più dei {seggi_elettivi} seggi elettivi")
        dal, uri = vacanti_dal(con, ramo, elettivi, ctx.aggiornato_il) if vacanti else (None, [])
        out[ramo] = {"ramo": ramo, "alla_data": ctx.aggiornato_il, "in_carica": in_carica,
                     "seggi_totali": seggi_elettivi + in_carica - elettivi, "seggi_vacanti": vacanti, "vacanti_dal": dal,
                     "vacanti_fonte_uri": uri, "motivo": "dato_non_disponibile" if vacanti and dal is None else None,
                     "senza_gruppo": _senza_gruppo_oggi(con, ramo, ctx.aggiornato_il), "gruppi": rs}
    return out


def iniziali_automatici(con, ramo: str, d: date) -> dict[str, str]:
    """Periodo iniziale «nessun gruppo registrato» alla data d, dai soli dati ufficiali (D-51, D-162): mandato in
    corso alla data e nessuna adesione nel ramo iniziata tra l'inizio del mandato e d (la prima adesione, se c'è,
    inizia dopo d). persona_id → fonte_uri del mandato (senza fonte del mandato, niente periodo automatico). Un
    buco a metà mandato non è qui: va documentato (D-35)."""
    return {r["persona_id"]: r["fonte_uri"] for r in righe(con, """
        SELECT m.persona_id, any_value(m.fonte_uri) AS fonte_uri FROM mandato m
        WHERE m.ramo = ? AND m.data_inizio <= ? AND (m.data_fine IS NULL OR m.data_fine >= ?)
          AND m.fonte_uri IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM adesione_gruppo a JOIN gruppo g ON g.id = a.gruppo_id
            WHERE g.ramo = m.ramo AND a.persona_id = m.persona_id AND a.data_inizio <= ?
              AND coalesce(a.data_fine, DATE '9999-12-31') >= m.data_inizio)
        GROUP BY m.persona_id""", [ramo, d, d, d])}


def _senza_gruppo_oggi(con, ramo: str, d: date) -> list[dict]:
    """Parlamentari con mandato aperto e nessuna adesione aperta a un gruppo del ramo nella fonte (stessa regola dei
    seggi di `_composizione`), in ordine alfabetico. Con il periodo «nessun gruppo registrato» di D-35/D-155 in corso
    alla data, la fonte del periodo; con il periodo iniziale automatico (D-51, D-162), la fonte del mandato; senza,
    motivo `dato_non_disponibile` (i test della composizione lo bloccano)."""
    rs = righe(con, """
        SELECT DISTINCT m.persona_id, p.cognome, p.nome FROM mandato m JOIN persona p ON p.id = m.persona_id
        WHERE m.ramo = ? AND m.data_fine IS NULL AND NOT EXISTS (
            SELECT 1 FROM adesione_gruppo a JOIN gruppo g ON g.id = a.gruppo_id
            WHERE g.ramo = m.ramo AND a.persona_id = m.persona_id AND a.data_fine IS NULL)""", [ramo])
    documentati = {r["persona_id"]: r["fonte_uri"] for r in righe(con, """
        SELECT persona_id, fonte_uri FROM periodo_senza_gruppo
        WHERE ramo = ? AND data_inizio <= ? AND (data_fine IS NULL OR data_fine >= ?)
        ORDER BY data_inizio""", [ramo, d, d])}
    for pid, uri in iniziali_automatici(con, ramo, d).items():
        documentati.setdefault(pid, uri)
    rs.sort(key=lambda x: chiave_alfabetica(x["cognome"], x["nome"], x["persona_id"]))
    return [{"persona_id": r["persona_id"], "fonte_uri": documentati.get(r["persona_id"]),
             "motivo": None if r["persona_id"] in documentati else "dato_non_disponibile"} for r in rs]


def chiave_alfabetica(cognome: str | None, nome: str | None, persona_id: str) -> tuple:
    """Ordine alfabetico per cognome e poi per nome (D-94), come pubblicati, senza distinguere maiuscole, minuscole e
    accenti; a parità, l'id della persona (ordine stabile)."""
    def piega(s: str | None) -> str:
        s = unicodedata.normalize("NFKD", s or "")
        return "".join(c for c in s if not unicodedata.combining(c)).casefold()
    return (piega(cognome), piega(nome), persona_id)


def membri_alla_data(con, ramo: str, d: date) -> dict:
    """Composizione di un ramo a una data, ricostruita dalle adesioni e dai mandati con date (D-92 (b)).

    In carica alla data: mandato con data_inizio <= d e data_fine vuota o >= d. Gruppo alla data: adesione con
    data_inizio <= d e data_fine vuota o >= d; se una persona ne ha due (alla Camera la vecchia adesione finisce il
    giorno in cui inizia la nuova), vale quella iniziata per ultima (giorno del cambio al nuovo gruppo, D-32).
    Le persone in carica senza adesione sono `senza_gruppo`, con il periodo documentato di D-35 se c'è.
    Restituisce {'gruppi': {gruppo_id: [persona_id in ordine alfabetico]}, 'senza_gruppo': [...], 'in_carica',
    'elettivi', 'doppie': persone con più adesioni alla data prima della regola di D-32}."""
    persone = righe(con, """
        SELECT m.persona_id, bool_or(m.tipo = 'elettivo') AS elettivo, p.cognome, p.nome
        FROM mandato m JOIN persona p ON p.id = m.persona_id
        WHERE m.ramo = ? AND m.data_inizio <= ? AND (m.data_fine IS NULL OR m.data_fine >= ?)
        GROUP BY ALL""", [ramo, d, d])
    adesioni = righe(con, """
        SELECT a.persona_id, a.gruppo_id, a.data_inizio FROM adesione_gruppo a JOIN gruppo g ON g.id = a.gruppo_id
        WHERE g.ramo = ? AND a.data_inizio <= ? AND (a.data_fine IS NULL OR a.data_fine >= ?)
        ORDER BY a.persona_id, a.data_inizio, a.gruppo_id""", [ramo, d, d])
    per_persona: dict[str, list[dict]] = defaultdict(list)
    for a in adesioni:
        per_persona[a["persona_id"]].append(a)
    documentati = {r["persona_id"]: r["fonte_uri"] for r in righe(con, """
        SELECT persona_id, fonte_uri FROM periodo_senza_gruppo
        WHERE ramo = ? AND data_inizio <= ? AND (data_fine IS NULL OR data_fine >= ?)""", [ramo, d, d])}
    for pid, uri in iniziali_automatici(con, ramo, d).items():
        documentati.setdefault(pid, uri)
    gruppi: dict[str, list[dict]] = defaultdict(list)
    senza, doppie = [], []
    for p in persone:
        ads = per_persona.get(p["persona_id"], [])
        if len(ads) > 1:
            doppie.append(p["persona_id"])
        if ads:
            gruppi[max(ads, key=lambda a: (a["data_inizio"], a["gruppo_id"]))["gruppo_id"]].append(p)
        else:
            senza.append({"persona_id": p["persona_id"], "fonte_uri": documentati.get(p["persona_id"]),
                          "motivo": None if p["persona_id"] in documentati else "dato_non_disponibile"})
    ordina = lambda ps: [x["persona_id"] for x in sorted(ps, key=lambda x: chiave_alfabetica(x["cognome"], x["nome"], x["persona_id"]))]  # noqa: E731
    estranei = sorted({a["persona_id"] for a in adesioni} - {p["persona_id"] for p in persone})
    return {"gruppi": {g: ordina(ps) for g, ps in gruppi.items()}, "senza_gruppo": senza, "in_carica": len(persone),
            "elettivi": sum(1 for p in persone if p["elettivo"]), "doppie": doppie, "non_in_carica": estranei}


_ETICHETTA_GRUPPO = re.compile(r"^.+? del gruppo (?P<nome>.+), [^,]+ \(\d\d\.\d\d\.\d{4}(?:-\d\d\.\d\d\.\d{4})?\)$")


def nome_da_etichetta(etichetta: str) -> str | None:
    """«PRESIDENTE del gruppo AZIONE - ITALIA VIVA - RENEW EUROPE, MATTEO RICHETTI (18.10.2022)» → il nome del gruppo
    scritto nell'etichetta ufficiale dell'incarico (tolti ruolo, persona e date); None se l'etichetta non ha questa forma."""
    m = _ETICHETTA_GRUPPO.match(etichetta.strip())
    return m.group("nome").strip() if m else None


def denominazioni_alla_data(con, refresh: bool = False, righe_incarichi: list[dict] | None = None) -> dict[str, list[dict]]:
    """Nomi dei gruppi nel tempo (S.DenominazioneAllaData). Senato: gruppo_denominazione. Camera: etichette degli
    incarichi del gruppo (query incarichi.rq, dalla cache: nessuna richiesta di rete se la cache c'è), più il nome
    attuale ufficiale. Nessun nome inventato: solo testi pubblicati dalla fonte."""
    gruppi = {r["id"]: r for r in righe(con, "SELECT id, ramo, nome_ufficiale, sigla, data_inizio, fonte_uri FROM gruppo")}
    out: dict[str, list[dict]] = defaultdict(list)
    for r in righe(con, """SELECT gruppo_id, nome, sigla, data_inizio, data_fine, fonte_uri FROM gruppo_denominazione
                           WHERE gruppo_id LIKE 'senato_%' ORDER BY gruppo_id, data_inizio"""):
        out[r["gruppo_id"]].append({"nome": r["nome"], "sigla": r["sigla"], "data_inizio": r["data_inizio"],
                                    "data_fine": r["data_fine"], "origine": "denominazione", "fonte_uri": r["fonte_uri"]})
    if righe_incarichi is None:
        righe_incarichi = sparql_client.query("camera", extract_anagrafica.leggi_query("camera", "incarichi.rq"), refresh=refresh)
    per_gruppo: dict[str, list[tuple]] = defaultdict(list)
    for r in righe_incarichi:
        uri, et, ini = r.get("gruppo"), r.get("etichetta"), r.get("inizio")
        if not (uri and et and ini):
            continue
        nome = nome_da_etichetta(et)
        gid = "camera_" + uri.rsplit("/", 1)[-1]
        if nome and gid in gruppi:
            per_gruppo[gid].append((date(int(ini[:4]), int(ini[4:6]), int(ini[6:8])), nome, r.get("incarico")))
    for gid, g in gruppi.items():
        if g["ramo"] != "camera":
            continue
        periodi: list[dict] = []
        for ini, nome, uri in sorted(per_gruppo.get(gid, []), key=lambda x: (x[0], x[2] or "")):
            if periodi and periodi[-1]["nome"] == nome:
                continue
            if periodi:
                if periodi[-1]["data_inizio"] == ini:
                    raise ValueError(f"{gid}: due nomi diversi negli incarichi iniziati il {ini}")
                periodi[-1]["data_fine"] = ini - timedelta(days=1)
            periodi.append({"nome": nome, "sigla": None, "data_inizio": min(ini, g["data_inizio"]) if not periodi and g["data_inizio"] else ini,
                            "data_fine": None, "origine": "incarichi", "fonte_uri": uri})
        if periodi and periodi[-1]["nome"] == g["nome_ufficiale"]:
            periodi[-1].update({"sigla": g["sigla"], "origine": "attuale"})
        else:
            periodi.append({"nome": g["nome_ufficiale"], "sigla": g["sigla"], "data_inizio": None if periodi else g["data_inizio"],
                            "data_fine": None, "origine": "attuale", "fonte_uri": g["fonte_uri"]})
        out[gid] = periodi
    _nomi_brevi_alla_data(con, out)
    return dict(out)


def nomi_brevi_storici(percorso=None) -> dict[tuple[str, str], str]:
    """(gruppo_id, denominazione) → nome breve leggibile dei nomi storici approvati (D-106, gruppi_nomi_brevi_2022.csv)."""
    import csv
    percorso = percorso or config.GRUPPI_NOMI_BREVI_STORICI_CSV
    if not percorso.exists():
        return {}
    with open(percorso, newline="", encoding="utf-8") as f:
        return {(r["gruppo_id"], r["denominazione"]): r["nome_breve"] for r in csv.DictReader(f)
                if r["nome_breve"] and r["stato"].startswith("approvata")}


def _nomi_brevi_alla_data(con, denominazioni: dict[str, list[dict]]) -> None:
    """Aggiunge `nome_breve` a ogni periodo: il nome breve approvato del gruppo (gruppi_nomi_brevi.csv) per il nome in
    vigore oggi, quello dei nomi storici (D-106) per un nome precedente; altrimenti null (nessun nome inventato)."""
    try:
        brevi = dict(con.execute("SELECT gruppo_id, nome_breve FROM gruppo_nome_breve").fetchall())
    except Exception:  # database dei test senza la tabella editoriale
        brevi = {}
    storici = nomi_brevi_storici()
    for gid, periodi in denominazioni.items():
        for p in periodi:
            attuale = p["origine"] == "attuale" or (p["origine"] == "denominazione" and p["data_fine"] is None)
            p["nome_breve"] = (brevi.get(gid) if attuale else None) or storici.get((gid, p["nome"]))


def denominazione_al(periodi: list[dict], d: date, oggi: date) -> dict | None:
    """Il nome del gruppo alla data d: il periodo che contiene d; alla data dei dati (o dopo) il nome attuale."""
    if d >= oggi:
        attuali = [p for p in periodi if p["origine"] == "attuale" or (p["origine"] == "denominazione" and p["data_fine"] is None)]
        if attuali:
            return attuali[-1]
    dentro = [p for p in periodi
              if p["data_inizio"] is not None and p["data_inizio"] <= d and (p["data_fine"] is None or p["data_fine"] >= d)]
    return dentro[-1] if dentro else None


def composizione_alla_data(con, ramo: str, d: date, nomi_brevi: dict[str, str],
                           denominazioni: dict[str, list[dict]] | None = None, oggi: date | None = None) -> dict:
    """Seggi per gruppo a una data (D-92 (b)), con le stesse formule di seggi totali e vacanti di `_composizione` (D-38):
    nome e sigla del gruppo sono quelli della denominazione in vigore alla data (se due, quella iniziata per ultima)."""
    m = membri_alla_data(con, ramo, d)
    elettivi = config.SEGGI_ELETTIVI[ramo]
    vacanti = elettivi - m["elettivi"]
    if vacanti < 0:
        raise ValueError(f"{ramo} al {d}: {m['elettivi']} parlamentari elettivi in carica, più dei {elettivi} seggi elettivi")
    denom = {}
    if denominazioni is not None:
        for gid, periodi in denominazioni.items():
            x = denominazione_al(periodi, d, oggi or d)
            if x:
                denom[gid] = x
    else:
        for r in righe(con, """
            SELECT d.gruppo_id, d.nome, d.sigla FROM gruppo_denominazione d JOIN gruppo g ON g.id = d.gruppo_id
            WHERE g.ramo = ? AND d.data_inizio <= ? AND (d.data_fine IS NULL OR d.data_fine >= ?)
            ORDER BY d.gruppo_id, d.data_inizio""", [ramo, d, d]):
            denom[r["gruppo_id"]] = r  # in ordine di data_inizio: resta l'ultima
    gruppi = {r["id"]: r for r in righe(con, "SELECT id, nome_ufficiale, sigla FROM gruppo WHERE ramo = ?", [ramo])}
    out = []
    for gid, ps in m["gruppi"].items():
        dn = denom.get(gid)
        # senza sigla nella denominazione storica (Camera, dagli incarichi) non si usa la sigla di oggi
        sigla = (dn["sigla"] if dn.get("sigla") else (None if dn.get("origine") == "incarichi" else gruppi[gid]["sigla"])) if dn else gruppi[gid]["sigla"]
        nome = dn["nome"] if dn else gruppi[gid]["nome_ufficiale"]
        # nome breve leggibile approvato (U2) solo se alla data vale la denominazione attuale del gruppo; con una
        # denominazione diversa (per esempio senato_gr91 al 2022) la sigla in vigore alla data: nessun nome inventato
        attuale = nome == gruppi[gid]["nome_ufficiale"] and sigla == gruppi[gid]["sigla"]
        # D-106: per un nome storico, il nome breve approvato di gruppi_nomi_brevi_2022.csv
        storico = dn.get("nome_breve") if (dn and not attuale) else None
        out.append({"gruppo_id": gid, "nome": nome, "sigla": sigla,
                    "nome_breve": (nomi_brevi.get(gid) if attuale else storico) or sigla or nome, "seggi": len(ps)})
    out.sort(key=lambda g: (-g["seggi"], g["gruppo_id"]))
    return {"ramo": ramo, "alla_data": d, "in_carica": m["in_carica"], "seggi_totali": elettivi + m["in_carica"] - m["elettivi"],
            "seggi_vacanti": vacanti, "senza_gruppo": m["senza_gruppo"], "gruppi": out, "_membri": m}


def vacanti_dal(con, ramo: str, elettivi: int, alla_data: date) -> tuple[date | None, list[str]]:
    """Data dei seggi vacanti (D-38: giorno successivo alla fine dell'ultimo mandato non sostituito), solo dai mandati
    ufficiali, e i link dei mandati conclusi. (1) Seggi elettivi occupati giorno per giorno: se dopo l'ultimo giorno con
    più seggi occupati di oggi il numero non è mai sceso sotto quello di oggi, la data è il giorno dopo. (2) Altrimenti
    (vacanti in date diverse, poi in parte coperti, senza un legame pubblicato tra mandato concluso e nuovo mandato): i
    collegi uninominali senza un mandato in carica, se sono tanti quanti i seggi vacanti; la data è il giorno dopo la fine
    dell'ultimo mandato concluso in quei collegi. Altrimenti (None, []): dato non ricavabile, mai una data stimata."""
    giorni = con.execute("""
        WITH g AS (SELECT unnest(generate_series(?::DATE, ?::DATE, INTERVAL 1 DAY))::DATE AS d)
        SELECT d, (SELECT count(*) FROM mandato m WHERE m.ramo = ? AND m.tipo = 'elettivo' AND m.data_inizio <= d
                   AND (m.data_fine IS NULL OR m.data_fine >= d)) AS n
        FROM g ORDER BY d""", [config.DATA_INIZIO_LEGISLATURA, alla_data, ramo]).fetchall()
    sopra = [d for d, n in giorni if n > elettivi]
    if sopra and all(n == elettivi for d, n in giorni if d > sopra[-1]):
        uri = [r[0] for r in con.execute("""SELECT fonte_uri FROM mandato WHERE ramo = ? AND tipo = 'elettivo'
                                            AND data_fine = ? ORDER BY fonte_uri""", [ramo, sopra[-1]]).fetchall()]
        return sopra[-1] + timedelta(days=1), uri
    collegi = con.execute("""
        SELECT collegio, max(data_fine) AS fine, arg_max(fonte_uri, data_fine) AS uri FROM mandato
        WHERE ramo = ? AND tipo = 'elettivo' AND sistema = 'uninominale' AND collegio IS NOT NULL
        GROUP BY collegio HAVING count(*) FILTER (WHERE data_fine IS NULL) = 0 ORDER BY fine, collegio""", [ramo]).fetchall()
    if collegi and len(collegi) == config.SEGGI_ELETTIVI[ramo] - elettivi:
        return collegi[-1][1] + timedelta(days=1), [c[2] for c in collegi]
    return None, []


def _kpi(con) -> dict[str, dict]:
    out = {}
    for ramo in (*RAMI, "parlamento"):
        f = "TRUE" if ramo == "parlamento" else f"ramo = '{ramo}'"
        n, np, na = con.execute(f"""SELECT count(*), count(*) FILTER (WHERE is_principale),
                                          count(*) FILTER (WHERE tipo NOT IN ({_sql_lista(TIPI_ESCLUSI)}))
                                   FROM votazione WHERE {f}""").fetchone()
        nf = con.execute(f"""SELECT count(*) FROM votazione_principale p JOIN votazione v ON v.id = p.votazione_id
                             WHERE p.categoria = 'fiducia' AND {f.replace('ramo', 'v.ramo')}""").fetchone()[0]
        # leggi: atti con numero di legge pubblicato dalla fonte (osr:numeroLegge), distinti per numero e data
        nl, nc = con.execute(f"""SELECT count(DISTINCT (legge_numero, legge_data)),
                                        count(DISTINCT (legge_numero, legge_data)) FILTER (WHERE tipo = 'dl_conversione')
                                 FROM atto WHERE legge_numero IS NOT NULL AND {f}""").fetchone()
        med, npers = con.execute(f"""SELECT median(pct_presenza), count(pct_presenza) FROM statistiche_persona
                                     WHERE ramo = '{ramo}'""").fetchone()
        # n_votazioni_aula: senza verifiche del numero legale e controprove (D-74, punto 1)
        out[ramo] = {"ramo": ramo, "n_votazioni": n, "n_votazioni_aula": na, "n_votazioni_principali": np, "n_fiducie": nf, "n_leggi": nl,
                     "n_leggi_conversione": nc, "presenza_mediana": med, "etichette": config.ETICHETTE_KPI, "n_persone_presenza": npers,
                     "motivo": None if med is not None else "dato_non_disponibile"}
    return out


def _senza_membri_interni(c: dict) -> dict:
    return {k: v for k, v in c.items() if not k.startswith("_")}


def _home(ctx, con, vot, kpi, composizione, principali, comp_2022) -> None:
    heat = righe(con, """SELECT tema_id, soggetto_id AS coalizione_id, ramo, n_votazioni, pct_favorevole FROM profilo_tema
                         WHERE soggetto_tipo = 'coalizione' AND solo_principali ORDER BY ramo, tema_id, soggetto_id""")
    # D-92 (b), U1: le ultime config.EXPORT_ULTIME_PRINCIPALI, per data e poi seduta decrescente (poi numero e id)
    ultime = sorted(principali, key=lambda v: (v["data"], v["seduta"] or 0, v["numero"] or 0, v["id"]), reverse=True)
    ctx.scrivi("home.json", S.Home, {"kpi": list(kpi.values()), "composizione": list(composizione.values()),
                                     "composizione_2022": [_senza_membri_interni(comp_2022[r]) for r in RAMI],
                                     "heatmap": heat,
                                     "ultime_principali": [_breve(v) for v in ultime[:config.EXPORT_ULTIME_PRINCIPALI]]})


def _temi(ctx, con, vot, provv, pos_g, pos_p, prof, escl) -> None:
    temi = righe(con, "SELECT id, nome, descrizione FROM tema ORDER BY ordine")
    n_tema = defaultdict(lambda: defaultdict(int))
    n_princ = defaultdict(lambda: defaultdict(int))
    # tipo della classificazione per regola (votazione.tipo, scritto dallo step `tipi` di classify_votazioni.py come
    # classificazione_votazione.tipo); la votazione principale è un tipo a sé
    n_tipo = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    for v in vot.values():
        if v["tema_id"]:
            tipo = TIPO_PRINCIPALE if v["is_principale"] else v["tipo"]
            for r in (v["ramo"], "parlamento"):
                n_tema[v["tema_id"]][r] += 1
                n_tipo[v["tema_id"]][r][tipo] += 1
                if v["is_principale"]:
                    n_princ[v["tema_id"]][r] += 1
    for t in temi:
        gruppi_pv = defaultdict(list)
        posizioni = {}
        for v in vot.values():
            if v["is_principale"] and v["tema_id"] == t["id"]:
                gruppi_pv[v["provvedimento_id"]].append(v)
        voci = []
        for pid, vs in gruppi_pv.items():
            vs.sort(key=lambda v: (v["data"], v["ramo"], v["numero"] or 0))
            voci.append({"provvedimento": provv_breve(provv[pid]) if pid else None,
                         "motivo": None if pid else "nessun_riferimento_all_atto",
                         "votazioni": [{k: v[k] for k in S.VotazioneTema.model_fields} for v in vs]})
            for v in vs:
                posizioni[v["id"]] = {"gruppi": {p["soggetto_id"]: p["posizione"] for p in pos_g.get(v["id"], [])},
                                      "partiti": {p["soggetto_id"]: p["posizione"] for p in pos_p.get(v["id"], [])}}
        voci.sort(key=lambda x: max(v["data"] for v in x["votazioni"]), reverse=True)
        profili_tema = [r for (tipo, _), rs in prof.items() if tipo != "persona" for r in rs if r["tema_id"] == t["id"]]
        ctx.scrivi(f"temi/{t['id']}.json", S.PaginaTema, {
            "tema": t, "n_votazioni_tema": dict(n_tema[t["id"]]), "n_votazioni_principali_tema": dict(n_princ[t["id"]]),
            "n_votazioni_tema_per_tipo": {r: dict(sorted(x.items())) for r, x in n_tipo[t["id"]].items()},
            "provvedimenti": voci, "profili": profili_tema, "votazioni_escluse": escl})
        ctx.scrivi(f"temi/{t['id']}/posizioni.json", S.PosizioniTema, {"tema_id": t["id"], "posizioni": posizioni})


def _rami(ctx, kpi, composizione, gruppi, coes_g, aff, escl) -> None:
    for ramo in RAMI:
        seggi = {g["gruppo_id"]: g["seggi"] for g in composizione[ramo]["gruppi"]}
        gr = [{"id": g["id"], "nome": g["nome_ufficiale"], "sigla": g["sigla"], "seggi": seggi.get(g["id"], 0),
               "coesione": next(iter(coes_g.get(g["id"], [])), _coesione_vuota(ramo))}
              for g in gruppi.values() if g["ramo"] == ramo]
        ctx.scrivi(f"rami/{ramo}.json", S.PaginaRamo, {
            "ramo": ramo, "composizione": composizione[ramo], "kpi": kpi[ramo], "gruppi": gr,
            "affinita": [a for a in aff if a["soggetto_tipo"] == "gruppo" and a["ramo"] == ramo and a["tema_id"] is None],
            "votazioni_escluse": escluse_per(escl, [ramo])})


def _coesione_vuota(ramo: str) -> dict:
    return {"ramo": ramo, "media_tutte": None, "n_votazioni_tutte": 0, "media_principali": None,
            "n_votazioni_principali": 0, "motivo": "nessuna_votazione"}


def _posizioni_principali(pos: dict[str, list[dict]], principali: list[dict], soggetto: str) -> list[dict]:
    out = []
    for v in principali:
        for p in pos.get(v["id"], []):
            if p["soggetto_id"] == soggetto:
                out.append({"votazione_id": v["id"], "posizione": p["posizione"], "agreement_index": p["agreement_index"],
                            "motivo": p["motivo"]})
    return out


def _periodi_governo(con, filtro: str, params: list) -> list[dict]:
    return righe(con, f"""SELECT partito_id, governo_id, ruolo, data_inizio, data_fine, fonte_uri FROM partito_governo
                          WHERE {filtro} ORDER BY partito_id, data_inizio""", params)


def _coalizioni(ctx, con, coes_c, prof, pos_c, principali, escl) -> None:
    for c in righe(con, "SELECT id, nome, tipo FROM coalizione ORDER BY tipo, ordine"):
        if c["tipo"] == "elettorale_2022":
            partiti = [r[0] for r in con.execute("SELECT id FROM partito WHERE coalizione_2022_id = ? ORDER BY id",
                                                 [c["id"]]).fetchall()]
            periodi = []
        else:
            periodi = _periodi_governo(con, "ruolo = ?", [c["id"]])
            partiti = sorted({p["partito_id"] for p in periodi})
        ctx.scrivi(f"coalizioni/{c['id']}.json", S.PaginaCoalizione, {
            **c, "partiti": partiti, "periodi_governo": periodi, "coesione": coes_c.get(c["id"], []),
            "profili": prof.get(("coalizione", c["id"]), []),
            "posizioni_principali": _posizioni_principali(pos_c, principali, c["id"]), "votazioni_escluse": escl})


def _membri(periodi: list[dict], filtro) -> list[dict]:
    return [{"persona_id": p["persona_id"], "ramo": p["ramo"], "dal": p["dal"], "al": p["al"], "n_voti": p["n_voti"]}
            for p in periodi if filtro(p)]


def periodi_in_parlamento(mappe: list[dict]) -> list[dict]:
    """Periodo del partito in ogni ramo e in Parlamento (D-165), dalle righe di mappatura con stato 'partito'
    (ramo, data_inizio, data_fine, fonte_uri): dal = prima data_inizio, al = ultima data_fine, null se una riga è
    aperta. Ogni data porta la fonte_uri della riga da cui viene. Nessuna riga in un ramo = nessun periodo."""
    out = []
    for ramo in (*RAMI, "parlamento"):
        rs = [m for m in mappe if ramo == "parlamento" or m["ramo"] == ramo]
        if not rs:
            continue
        primo = min(rs, key=lambda m: (m["data_inizio"], m["fonte_uri"]))
        aperta = any(m["data_fine"] is None for m in rs)
        ultimo = None if aperta else max(rs, key=lambda m: (m["data_fine"], m["fonte_uri"]))
        out.append({"ramo": ramo, "dal": primo["data_inizio"], "al": ultimo and ultimo["data_fine"],
                    "fonte_uri_dal": primo["fonte_uri"], "fonte_uri_al": ultimo and ultimo["fonte_uri"],
                    "dopo_composizione_2022": primo["data_inizio"] > config.DATA_COMPOSIZIONE_2022})
    return out


def _mappe_partito(con: duckdb.DuckDBPyConnection, partito_id: str) -> list[dict]:
    """Righe di mappatura del partito con il ramo: gruppo o componente (ramo del gruppo) e persona (ramo dei mandati)."""
    return righe(con, """
        SELECT g.ramo, mg.data_inizio, mg.data_fine, mg.fonte_uri FROM mappa_gruppo_partito mg
        JOIN gruppo g ON g.id = mg.gruppo_id WHERE mg.partito_id = ? AND mg.stato_partito = 'partito'
        UNION ALL
        SELECT m.ramo, mp.data_inizio, mp.data_fine, mp.fonte_uri FROM mappa_persona_partito mp
        JOIN (SELECT DISTINCT persona_id, ramo FROM mandato) m USING (persona_id)
        WHERE mp.partito_id = ? AND mp.stato_partito = 'partito'""", [partito_id, partito_id])


def _partiti(ctx, con, coes_p, prof, aff, pos_p, principali, periodi, escl) -> None:
    for p in righe(con, """SELECT p.id, p.nome, p.sigla, b.nome_breve, p.coalizione_2022_id FROM partito p
                          LEFT JOIN partito_nome_breve b ON b.id = p.id ORDER BY p.id"""):
        gruppi = righe(con, """SELECT gruppo_id, componente, data_inizio, data_fine, fonte_uri FROM mappa_gruppo_partito
                               WHERE partito_id = ? ORDER BY data_inizio, gruppo_id""", [p["id"]])
        ctx.scrivi(f"partiti/{p['id']}.json", S.PaginaPartito, {
            **p, "periodi_governo": _periodi_governo(con, "partito_id = ?", [p["id"]]), "gruppi": gruppi,
            "periodi_in_parlamento": periodi_in_parlamento(_mappe_partito(con, p["id"])),
            "membri": _membri(periodi, lambda x, pid=p["id"]: x["partito_id"] == pid),
            "coesione": coes_p.get(p["id"], []), "profili": prof.get(("partito", p["id"]), []),
            "affinita": [a for a in aff if a["soggetto_tipo"] == "partito" and p["id"] in (a["a_id"], a["b_id"])],
            "posizioni_principali": _posizioni_principali(pos_p, principali, p["id"]), "votazioni_escluse": escl})


def _gruppi(ctx, con, gruppi, composizione, coes_g, prof, aff, pos_g, principali, escl, comp_2022, comp_oggi,
            tutte_g: dict[str, dict] | None = None, denom: dict[str, list[dict]] | None = None) -> None:
    # D-92 (i), approvazione della redazione del 07/11/2026 (U2): il nome breve di un gruppo è il nome leggibile di
    # gruppi_nomi_brevi.csv; se manca, la sigla ufficiale (gruppo.sigla, dalla fonte)
    brevi = dict(con.execute("SELECT gruppo_id, nome_breve FROM gruppo_nome_breve").fetchall())
    for g in gruppi.values():
        seggi = {x["gruppo_id"]: x["seggi"] for x in composizione[g["ramo"]]["gruppi"]}
        ctx.scrivi(f"gruppi/{g['id']}.json", S.PaginaGruppo, {
            "id": g["id"], "ramo": g["ramo"], "nome": g["nome_ufficiale"], "sigla": g["sigla"],
            "nome_breve": brevi.get(g["id"]) or g["sigla"], "data_inizio": g["data_inizio"], "data_fine": g["data_fine"], "fonte_uri": g["fonte_uri"],
            "denominazioni": righe(con, """SELECT nome, sigla, data_inizio, data_fine, fonte_uri FROM gruppo_denominazione
                                           WHERE gruppo_id = ? ORDER BY data_inizio""", [g["id"]]),
            "seggi": seggi.get(g["id"], 0),
            "adesioni": righe(con, """SELECT persona_id, gruppo_id, componente, data_inizio, data_fine, fonte_uri
                                      FROM adesione_gruppo WHERE gruppo_id = ? ORDER BY data_inizio, persona_id""", [g["id"]]),
            "partiti": righe(con, """SELECT gruppo_id, componente, data_inizio, data_fine, fonte_uri FROM mappa_gruppo_partito
                                     WHERE gruppo_id = ? ORDER BY data_inizio, componente""", [g["id"]]),
            "coesione": coes_g.get(g["id"], [_coesione_vuota(g["ramo"])]), "profili": prof.get(("gruppo", g["id"]), []),
            "affinita": [a for a in aff if a["soggetto_tipo"] == "gruppo" and g["id"] in (a["a_id"], a["b_id"])],
            "posizioni_principali": _posizioni_principali(pos_g, [v for v in principali if v["ramo"] == g["ramo"]], g["id"]),
            "votazioni_escluse": escluse_per(escl, [g["ramo"]]),
            **_membri_gruppo(g, comp_2022[g["ramo"]], comp_oggi[g["ramo"]]),
            "percorsi_membri": percorsi_membri(con, g, comp_2022[g["ramo"]]["alla_data"],
                                               comp_oggi[g["ramo"]]["_membri"]["gruppi"].get(g["id"], []),
                                               comp_oggi[g["ramo"]]["alla_data"]),
            **_costituzione(con, g, comp_2022[g["ramo"]]["alla_data"]),
            "denominazioni_alla_data": (denom or {}).get(g["id"], []),
            "file_posizioni_tutte": (tutte_g or {}).get(g["id"], {}).get("file"),
            "n_posizioni_tutte": (tutte_g or {}).get(g["id"], {}).get("n", 0)})


def _membri_gruppo(g: dict, c2022: dict, oggi: dict) -> dict:
    """Membri alla data della composizione 2022 e alla data dei dati, in ordine alfabetico (D-92 (b), D-94). Un gruppo
    senza membri alla data 2022 ha l'elenco vuoto con il motivo: costituito dopo quella data (data di inizio del gruppo
    pubblicata dalla fonte) o senza membri alla data."""
    m22 = c2022["_membri"]["gruppi"].get(g["id"], [])
    motivo = None
    if not m22:
        motivo = "gruppo_costituito_dopo_la_data" if g["data_inizio"] and g["data_inizio"] > c2022["alla_data"] \
            else "nessun_membro_alla_data"
    return {"membri_2022": m22, "membri_2022_alla_data": c2022["alla_data"], "motivo_membri_2022": motivo,
            "membri_oggi": oggi["_membri"]["gruppi"].get(g["id"], []), "membri_oggi_alla_data": oggi["alla_data"]}


def _costituzione(con, g: dict, data_2022: date) -> dict:
    """Seggi del gruppo alla data di riferimento di «dall'inizio» (D-100): la più tarda tra la data della composizione
    2022 e la data di inizio del gruppo pubblicata dalla fonte; stessa regola di membri_alla_data (D-32)."""
    d = max(data_2022, g["data_inizio"]) if g["data_inizio"] else data_2022
    return {"seggi_costituzione": len(membri_alla_data(con, g["ramo"], d)["gruppi"].get(g["id"], [])),
            "seggi_costituzione_alla_data": d}


def _periodi_continui(ads: list[dict]) -> list[dict]:
    """Periodi di adesione allo stesso gruppo fusi quando il successivo inizia entro il giorno dopo la fine del precedente
    (per esempio cambi di componente nel Misto). Ogni periodo: inizio, fine (None = aperto), fonte_uri dell'ultima riga."""
    out: list[dict] = []
    for a in sorted(ads, key=lambda x: (x["data_inizio"], x["data_fine"] or date.max)):
        if out and (out[-1]["fine"] is None or a["data_inizio"] <= out[-1]["fine"] + timedelta(days=1)):
            if out[-1]["fine"] is not None:
                out[-1]["fine"] = None if a["data_fine"] is None else max(out[-1]["fine"], a["data_fine"])
            out[-1]["fonte_uri"] = a["fonte_uri"]
        else:
            out.append({"inizio": a["data_inizio"], "fine": a["data_fine"], "fonte_uri": a["fonte_uri"]})
    return out


def percorsi_membri(con, g: dict, data_2022: date, membri_oggi: list[str], oggi: date) -> list[dict]:
    """Percorsi dei parlamentari nel gruppo in tre blocchi (D-100), ciascuno in ordine alfabetico (D-94).

    In carica nel gruppo = in `membri_oggi` (composizione alla data dei dati, regola di D-32). Ingresso = inizio dell'ultimo
    periodo continuo nel gruppo; «dall'inizio» se l'ingresso è entro la più tarda tra la data della composizione 2022 e la
    data di inizio del gruppo. Provenienza: adesione a un altro gruppo dello stesso ramo che finisce il giorno
    dell'ingresso o il giorno prima. Per chi è uscito: uscita = fine dell'ultimo periodo (o fine del mandato, se
    l'adesione resta aperta); destinazione: adesione a un altro gruppo dello stesso ramo che inizia il giorno dell'uscita
    o il giorno dopo; altrimenti «mandato cessato» se il mandato nel ramo finisce il giorno dell'uscita o il giorno dopo.
    Nessun'altra deduzione: senza queste corrispondenze i campi sono null."""
    ramo = g["ramo"]
    ads = righe(con, """SELECT a.persona_id, a.gruppo_id, a.data_inizio, a.data_fine, a.fonte_uri
                        FROM adesione_gruppo a JOIN gruppo x ON x.id = a.gruppo_id WHERE x.ramo = ?
                        ORDER BY a.persona_id, a.data_inizio""", [ramo])
    mandati = defaultdict(list)
    for m in righe(con, "SELECT persona_id, data_inizio, data_fine FROM mandato WHERE ramo = ?", [ramo]):
        mandati[m["persona_id"]].append(m)
    nomi = {r["id"]: r for r in righe(con, "SELECT id, cognome, nome FROM persona")}
    per_persona: dict[str, list[dict]] = defaultdict(list)
    for a in ads:
        per_persona[a["persona_id"]].append(a)
    soglia = max(data_2022, g["data_inizio"]) if g["data_inizio"] else data_2022
    in_carica = set(membri_oggi)
    out = []
    for pid, lista in per_persona.items():
        mie = [a for a in lista if a["gruppo_id"] == g["id"]]
        if not mie:
            continue
        altre = [a for a in lista if a["gruppo_id"] != g["id"]]
        periodi = _periodi_continui(mie)
        if pid in in_carica:
            corrente = [p for p in periodi if p["inizio"] <= oggi and (p["fine"] is None or p["fine"] >= oggi)]
            if not corrente:
                raise ValueError(f"{g['id']}: {pid} tra i membri di oggi senza un periodo di adesione aperto al {oggi}")
            ultimo = corrente[-1]
        else:
            ultimo = periodi[-1]
        ingresso = ultimo["inizio"]
        prov = sorted((a for a in altre if a["data_fine"] is not None
                       and ingresso - timedelta(days=1) <= a["data_fine"] <= ingresso), key=lambda a: (a["data_fine"], a["gruppo_id"]))
        voce = {"persona_id": pid, "data_ingresso": ingresso, "provenienza_gruppo_id": prov[-1]["gruppo_id"] if prov else None,
                "data_uscita": None, "destinazione_gruppo_id": None, "mandato_cessato_il": None,
                "fonte_uri": ultimo["fonte_uri"]}
        if pid in in_carica:
            voce["blocco"] = "dall_inizio" if ingresso <= soglia else "entrato_dopo"
        else:
            voce["blocco"] = "uscito"
            fine_mandato = max((m["data_fine"] for m in mandati.get(pid, []) if m["data_fine"] is not None), default=None)
            uscita = ultimo["fine"]
            if uscita is None:
                uscita = fine_mandato  # adesione aperta nella fonte ma persona non in carica: fine del mandato
            voce["data_uscita"] = uscita
            if uscita is not None:
                dest = sorted((a for a in altre if uscita <= a["data_inizio"] <= uscita + timedelta(days=1)),
                              key=lambda a: (a["data_inizio"], a["gruppo_id"]))
                if dest:
                    voce["destinazione_gruppo_id"] = dest[0]["gruppo_id"]
                elif fine_mandato is not None and uscita <= fine_mandato <= uscita + timedelta(days=1) \
                        and not any(m["data_fine"] is None for m in mandati.get(pid, [])):
                    voce["mandato_cessato_il"] = fine_mandato
        out.append(voce)
    ordine = {"dall_inizio": 0, "entrato_dopo": 1, "uscito": 2}
    out.sort(key=lambda v: (ordine[v["blocco"]], chiave_alfabetica(nomi[v["persona_id"]]["cognome"], nomi[v["persona_id"]]["nome"], v["persona_id"])))
    if {v["persona_id"] for v in out if v["blocco"] != "uscito"} != in_carica:
        raise ValueError(f"{g['id']}: i membri in carica dei percorsi non coincidono con membri_oggi")
    return out


# codice di un carattere per la posizione del gruppo nel catalogo (S.PosizioniGruppoTutte)
CODICE_POSIZIONE = {"favorevole": "F", "contrario": "C", "astenuto": "A", "diviso": "D", "non_votante": "N", "assente": "S"}


def _catalogo_posizioni(ctx, con, vot: dict[str, dict]) -> dict[str, dict]:
    """Catalogo compatto, per ramo, delle votazioni con almeno una posizione di gruppo (dalla più recente) e, per ogni
    gruppo, la stringa delle sue posizioni nello stesso ordine (U2b, «Tutte le votazioni» della pagina del gruppo).
    File a blocchi sotto EXPORT_BLOCCO_BYTE; il sito li copia nella build e li carica solo su richiesta.
    Restituisce {gruppo_id: {"file": percorso, "n": votazioni con una posizione calcolata}}."""
    pos: dict[str, dict[str, str]] = defaultdict(dict)
    for vid, gid, p, motivo in con.execute("SELECT votazione_id, gruppo_id, posizione, motivo_non_calcolato FROM posizione_gruppo").fetchall():
        pos[gid][vid] = CODICE_POSIZIONE[p] if p is not None else "M"
    con_pos = {vid for d in pos.values() for vid in d}
    gruppi_ramo = defaultdict(list)
    for gid, ramo in con.execute("SELECT id, ramo FROM gruppo ORDER BY id").fetchall():
        gruppi_ramo[ramo].append(gid)
    out = {}
    for ramo in RAMI:
        lista = sorted((v for v in vot.values() if v["ramo"] == ramo and v["id"] in con_pos),
                       key=lambda v: (v["data"], v["seduta"] or 0, v["numero"] or 0, v["id"]), reverse=True)
        righe_cat = [{"i": v["id"], "d": v["data"], "e": {"approvata": "a", "respinta": "r"}.get(v["esito"]),
                      "t": v["tema_id"], "_titolo": v.get("titolo_breve"), "o": v["oggetto_breve"], "u": v["fonte_uri"],
                      "p": bool(v["is_principale"])} for v in lista]
        # il titolo pesa come una riga solo la prima volta che compare nel blocco: misura prudente (titolo sempre contato)
        blocchi = _a_blocchi(righe_cat, lambda r: _byte({k: x for k, x in r.items()}))
        file_cat, da = [], 0
        for n, bl in enumerate(blocchi, 1):
            titoli: list[str] = []
            idx: dict[str, int] = {}
            vs = []
            for r in bl:
                t = r.pop("_titolo")
                if t is not None and t not in idx:
                    idx[t] = len(titoli)
                    titoli.append(t)
                vs.append({**r, "k": idx[t] if t is not None else None})
            file = f"votazioni/catalogo/{ramo}-{n:03d}.json"
            ctx.scrivi(file, S.BloccoCatalogo, {"ramo": ramo, "blocco": n, "n_blocchi": len(blocchi), "da_indice": da,
                                                "titoli": titoli, "votazioni": vs})
            file_cat.append(file)
            da += len(bl)
        for gid in gruppi_ramo[ramo]:
            stringa = "".join(pos[gid].get(r["i"], "-") for r in righe_cat)
            file = f"gruppi/posizioni/{gid}.json"
            ctx.scrivi(file, S.PosizioniGruppoTutte, {"gruppo_id": gid, "ramo": ramo, "n_votazioni_catalogo": len(righe_cat),
                                                       "file_catalogo": file_cat, "posizioni": stringa})
            out[gid] = {"file": file, "n": sum(1 for c in stringa if c not in "-M")}
    return out


def foto_licenza(url: str | None) -> dict | None:
    """Stato delle condizioni d'uso della foto dall'host di foto_url (config.FOTO_LICENZA); None se non verificato."""
    host = urlparse(url).hostname if url else None
    voce = config.FOTO_LICENZA.get(host) if host else None
    return {**voce, "verificata_il": config.FOTO_LICENZA_VERIFICATA_IL} if voce else None


def _statistica(r: dict) -> dict:
    motivo = r["motivo_non_calcolato"]
    if motivo is None and (r["pct_presenza"] is None or r["pct_allineamento_gruppo"] is None):
        motivo = "nessuna_votazione" if not r["n_votazioni"] else "dato_non_disponibile"
    return {k: r[k] for k in S.Statistiche.model_fields if k != "motivo"} | {"motivo": motivo}


def _parlamentari(ctx, con, prof, periodi, principali, pos_g, file_st: dict[str, list[str]]) -> None:
    persone = righe(con, """SELECT id, nome, cognome, nome_fonte, cognome_fonte, genere, data_nascita, luogo_nascita,
                                   foto_url, uri_camera, uri_senato, fonte_uri FROM persona ORDER BY id""")
    per = lambda sql: _per_persona(righe(con, sql))  # noqa: E731
    mandati = per("""SELECT m.persona_id, m.id, m.ramo, m.tipo, m.data_inizio, m.data_fine, m.motivo_fine, m.circoscrizione,
                            m.collegio, m.sistema, m.lista_elezione, m.fonte_uri, na.nota AS nota_anomalia
                     FROM mandato m LEFT JOIN nota_anomalia na ON na.tipo_oggetto = 'mandato' AND na.oggetto_id = m.id
                          AND na.stato = 'approvata' ORDER BY m.data_inizio""")
    adesioni = _per_persona(righe(con, """SELECT persona_id, gruppo_id, componente, data_inizio, data_fine, fonte_uri
                                          FROM adesione_gruppo ORDER BY data_inizio"""), togli=False)
    senza_gruppo = per("SELECT persona_id, ramo, data_inizio, data_fine, fonte_uri FROM periodo_senza_gruppo ORDER BY data_inizio")
    presidenze = per("SELECT persona_id, ramo, data_inizio, data_fine, fonte_uri FROM presidenza_assemblea ORDER BY data_inizio")
    incarichi = per("""SELECT persona_id, tipo, organo, ruolo, data_inizio, data_fine, fonte_uri FROM incarico
                       ORDER BY data_inizio NULLS LAST, organo""")
    stat = per("SELECT * FROM statistiche_persona ORDER BY ramo")
    mensili = per("""SELECT persona_id, mese, ramo, n_votazioni, n_presenze, n_assenze, n_missioni, pct_presenza,
                            CASE WHEN pct_presenza IS NULL THEN 'solo_missioni' END AS motivo
                     FROM presenza_mensile ORDER BY ramo, mese""")
    atti_pf = per("""SELECT f.persona_id, a.id AS atto_id, a.ramo, a.numero, a.titolo, a.stato, a.data_presentazione,
                            a.fonte_uri FROM firma_atto f JOIN atto a ON a.id = f.atto_id
                     -- S5-01 (punto 1): stesse firme valide dei contatori (D-124, D-125), elenco lungo quanto il contatore
                     WHERE f.tipo = 'primo_firmatario' AND f.data_ritiro IS NULL
                       AND EXISTS (SELECT 1 FROM mandato m WHERE m.persona_id = f.persona_id AND m.ramo = a.ramo)
                     ORDER BY a.data_presentazione DESC NULLS LAST, a.id""")
    n_firme = conteggio_firme(con)
    per_periodo = _per_persona(periodi, togli=False)
    ids_princ = {v["id"] for v in principali}
    voti = _per_persona(righe(con, f"""
        SELECT x.persona_id, x.votazione_id, x.espressione, x.gruppo_id, x.stato_gruppo, v.modalita
        FROM voto x JOIN votazione v ON v.id = x.votazione_id WHERE v.is_principale
        ORDER BY v.data, v.ramo, v.numero"""))
    pos_idx = {(vid, p["soggetto_id"]): p for vid, ps in pos_g.items() if vid in ids_princ for p in ps}

    indice = []
    for p in persone:
        pid = p["id"]
        vp = []
        for x in voti.get(pid, []):
            pg = pos_idx.get((x["votazione_id"], x["gruppo_id"])) if x["gruppo_id"] else None
            posizione = pg["posizione"] if pg else None
            if x["modalita"] == "segreta":  # nessuna posizione sui voti segreti (D-41)
                motivo = "voto_segreto"
            elif x["stato_gruppo"] == "nessun_gruppo_registrato":
                motivo = "nessun_gruppo_registrato"
            elif pg is not None and posizione is None:
                motivo = pg["motivo"]
            else:
                motivo = None if posizione else "dato_non_disponibile"
            diverso = (x["espressione"] != posizione) if (x["espressione"] in SCELTE and posizione in POSIZIONI_NETTE) else None
            vp.append({"votazione_id": x["votazione_id"], "espressione": x["espressione"], "gruppo_id": x["gruppo_id"],
                       "posizione_gruppo": posizione, "diverso_dal_gruppo": diverso, "motivo": motivo})
        ms = mandati.get(pid, [])
        statistiche = [_statistica(r) for r in stat.get(pid, [])]
        ctx.scrivi(f"parlamentari/{pid}.json", S.Parlamentare, {
            **p, "foto_licenza": foto_licenza(p["foto_url"]), "mandati": ms, "adesioni": adesioni.get(pid, []),
            "partiti": [{k: r[k] for k in S.PartitoPeriodo.model_fields} for r in per_periodo.get(pid, [])],
            "periodi_senza_gruppo": senza_gruppo.get(pid, []), "presidenze_assemblea": presidenze.get(pid, []),
            "incarichi": incarichi.get(pid, []), "statistiche": statistiche, "presenze_mensili": mensili.get(pid, []),
            "profili": prof.get(("persona", pid), []), "voti_principali": vp, "file_senza_tema": file_st.get(pid, []), "n_atti_primo_firmatario": n_firme.get((pid, "primo_firmatario"), 0),
            "n_atti_cofirmatario": n_firme.get((pid, "cofirmatario"), 0), "atti_primo_firmatario": atti_pf.get(pid, [])})
        ultimo = max(ms, key=lambda m: m["data_inizio"]) if ms else None
        ad = adesioni.get(pid, [])
        pp = per_periodo.get(pid, [])
        sp = next((s for s in statistiche if s["ramo"] == "parlamento"), None)
        indice.append({
            "id": pid, "nome": p["nome"], "cognome": p["cognome"], "rami": sorted({m["ramo"] for m in ms}),
            "in_carica": any(m["data_fine"] is None for m in ms),
            "data_fine_mandato": None if not ultimo else ultimo["data_fine"],
            "gruppo_id": max(ad, key=lambda a: a["data_inizio"])["gruppo_id"] if ad else None,
            "partito_id": max(pp, key=lambda a: a["al"])["partito_id"] if pp else None,
            "circoscrizione": ultimo["circoscrizione"] if ultimo else None,
            "pct_presenza": sp["pct_presenza"] if sp else None,
            "pct_presenza_missioni_assenze": sp["pct_presenza_missioni_assenze"] if sp else None,
            "pct_missioni": sp["pct_missioni"] if sp else None,
            "pct_allineamento_gruppo": sp["pct_allineamento_gruppo"] if sp else None,
            "motivo": (sp["motivo"] if sp else "dato_non_disponibile") if not (sp and sp["pct_presenza"] is not None) else None})
    ctx.scrivi("parlamentari/index.json", S.IndiceParlamentari, {"parlamentari": indice})


# Voti nelle votazioni senza tema (D-67 esteso): perimetro della presenza (niente verifiche del numero legale e
# controprove), fuori il periodo della presidenza di Assemblea e `presidente` senza voto espresso (come il profilo per
# tema, D-66). Le missioni restano: sono un'espressione registrata, contata a parte.
SQL_VOTI_SENZA_TEMA = f"""
    SELECT x.persona_id, x.votazione_id, x.espressione, year(z.data) AS anno, vt.motivo_nullo
    FROM voto x JOIN votazione z ON z.id = x.votazione_id JOIN votazione_tema vt ON vt.votazione_id = z.id
    WHERE vt.tema_id IS NULL AND z.modalita IN ('nominale', 'appello', 'segreta')
      AND z.tipo NOT IN ({_sql_lista(TIPI_ESCLUSI)}) AND x.espressione <> 'presidente'
      AND NOT EXISTS (
          SELECT 1 FROM presidenza_assemblea pa
          WHERE pa.persona_id = x.persona_id AND pa.ramo = z.ramo
            AND z.data BETWEEN pa.data_inizio AND coalesce(pa.data_fine, DATE '9999-12-31'))
    ORDER BY x.persona_id, z.data, z.ramo, z.numero, z.id"""


def _senza_tema_persone(ctx, con) -> dict[str, list[str]]:
    """parlamentari/<id>-senza-tema.json: coppie (votazione_id, espressione) e conteggi per motivo e per espressione.
    Se il file supera il limite, un file per anno (<id>-senza-tema-<anno>.json). Nessun file senza voti."""
    per = defaultdict(list)
    for r in righe(con, SQL_VOTI_SENZA_TEMA):
        per[r["persona_id"]].append(r)
    out = {}
    for pid, rs in per.items():
        def payload(rs, anno):
            return {"persona_id": pid, "anno": anno, "n_votazioni": len(rs),
                    "per_motivo": _conta(r["motivo_nullo"] for r in rs),
                    "per_espressione": _conta(r["espressione"] for r in rs),
                    "testo_voto_segreto": config.TESTO_VOTO_SEGRETO,
                    "voti": [(r["votazione_id"], r["espressione"]) for r in rs]}
        intero = payload(rs, None)
        if len(ctx.busta_json(S.ParlamentareSenzaTema, intero)) <= config.EXPORT_MAX_BYTE:
            file = f"parlamentari/{pid}-senza-tema.json"
            ctx.scrivi(file, S.ParlamentareSenzaTema, intero)
            out[pid] = [file]
            continue
        out[pid] = []
        for anno in sorted({r["anno"] for r in rs}):
            file = f"parlamentari/{pid}-senza-tema-{anno}.json"
            ctx.scrivi(file, S.ParlamentareSenzaTema, payload([r for r in rs if r["anno"] == anno], anno))
            out[pid].append(file)
        log.warning("%s: votazioni senza tema divise per anno (%d file)", pid, len(out[pid]))
    return out


def _conta(valori) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for v in valori:
        out[v] += 1
    return dict(sorted(out.items()))


def _catalogo_senza_tema(ctx, con, vot, mz: list[dict]) -> None:
    """votazioni_senza_tema/: ogni votazione senza tema con motivo, sezione, esito e, per mozioni e immunità, il
    riferimento ufficiale dell'export delle sezioni; un file per ramo e anno, a blocchi sotto il limite."""
    motivi = dict(con.execute("SELECT votazione_id, motivo_nullo FROM votazione_tema WHERE tema_id IS NULL").fetchall())
    docs = defaultdict(list)
    for r in righe(con, "SELECT * FROM votazione_documento ORDER BY votazione_id, documento_id"):
        docs[r.pop("votazione_id")].append(r)
    rif_moz = {v["id"]: {"mozione_id": m["id"], "numero": m["numero"], "titolo": m["titolo"],
                         "titolo_fonte_uri": m["titolo_fonte_uri"], "testo_uri": m["testo_uri"]}
               for m in mz for v in m["votazioni"]}
    per = defaultdict(list)
    for v in vot.values():
        if v["tema_id"] is None:
            per[(v["ramo"], v["data"].year)].append({
                "votazione_id": v["id"], "data": v["data"], "ramo": v["ramo"], "oggetto": v["oggetto"], "tipo": v["tipo"],
                "motivo_senza_tema": motivi[v["id"]], "sezione": v["sezione"], "esito": v["esito"],
                "mozione": rif_moz.get(v["id"]) if v["sezione"] == "mozione" else None,
                "documenti": docs.get(v["id"], []) if v["sezione"] == "immunita" else [],
                "fonte": v["fonte"], "fonte_uri": v["fonte_uri"]})
    blocchi = []
    for (ramo, anno), lista in sorted(per.items()):
        for i, blocco in enumerate(_a_blocchi(lista, _byte), start=1):
            file = f"votazioni_senza_tema/{ramo}_{anno}_{i:02d}.json"
            ctx.scrivi(file, S.BloccoSenzaTema, {"ramo": ramo, "anno": anno, "blocco": i, "votazioni": blocco})
            blocchi.append({"file": file, "ramo": ramo, "anno": anno, "blocco": i, "dal": blocco[0]["data"],
                            "al": blocco[-1]["data"], "n_votazioni": len(blocco)})
    tutte = [x for lista in per.values() for x in lista]
    ctx.scrivi("votazioni_senza_tema/index.json", S.IndiceSenzaTema, {
        "n_votazioni": {**{r: sum(1 for x in tutte if x["ramo"] == r) for r in RAMI}, "parlamento": len(tutte)},
        "per_motivo": {**{r: _conta(x["motivo_senza_tema"] for x in tutte if x["ramo"] == r) for r in RAMI},
                       "parlamento": _conta(x["motivo_senza_tema"] for x in tutte)},
        "blocchi": blocchi})


def _per_persona(rs: list[dict], togli: bool = True) -> dict[str, list[dict]]:
    """Righe per persona; con `togli` la colonna persona_id esce dalla riga (i modelli non la prevedono)."""
    out: dict[str, list[dict]] = defaultdict(list)
    for r in rs:
        out[r.pop("persona_id") if togli else r["persona_id"]].append(r)
    return out


def _collegamento(r: dict) -> dict:
    testo = {"numero_oggetto": config.TESTO_NUMERO_OGGETTO,
             "decisione_documentata": config.TESTO_DECISIONE_DOCUMENTATA}.get(r["metodo"])
    return {"atto_uri": r["atto_uri"], "atto_id": r["atto_id"], "metodo": r["metodo"],
            "motivo_non_collegato": r["motivo_non_collegato"], "testo_pubblico": testo, "motivo": None}


def _votazioni(ctx, con, vot, provv, pos_g, pos_p, pos_c) -> None:
    pagine = [v for v in vot.values() if v["is_principale"] or v["sezione"] == "immunita"]
    ids = [v["id"] for v in pagine]
    coll = defaultdict(list)
    for r in righe(con, "SELECT votazione_id, atto_uri, atto_id, metodo, motivo_non_collegato FROM votazione_atto ORDER BY ALL"):
        coll[r["votazione_id"]].append(_collegamento(r))
    docs = defaultdict(list)
    for r in righe(con, "SELECT * FROM votazione_documento ORDER BY votazione_id, documento_id"):
        docs[r.pop("votazione_id")].append(r)
    motivi = {r["votazione_id"]: r["motivo_non_collegato"] for r in righe(con, "SELECT * FROM votazione_principale")}
    voti = defaultdict(list)
    for r in righe(con, """
        SELECT x.votazione_id, x.persona_id, x.espressione, x.gruppo_id, x.stato_gruppo, vp.partito_id, vp.stato_partito,
               x.presidente_turno
        FROM voto x JOIN votazione v ON v.id = x.votazione_id
        LEFT JOIN voto_partito vp ON vp.votazione_id = x.votazione_id AND vp.persona_id = x.persona_id
        WHERE v.is_principale OR v.sezione = 'immunita' ORDER BY x.votazione_id, x.persona_id"""):
        voti[r.pop("votazione_id")].append(r)
    for v in pagine:
        segreta = v["modalita"] == "segreta"
        pid = v["provvedimento_id"]
        ctx.scrivi(f"votazioni/{v['id']}.json", S.PaginaVotazione, {
            "votazione": _breve(v), "collegamenti": coll.get(v["id"], []), "documenti": docs.get(v["id"], []),
            "provvedimento": provv.get(pid) if pid else None,
            "motivo_senza_provvedimento": motivi.get(v["id"]) if v["is_principale"] and not pid else None,
            "posizioni_gruppi": pos_g.get(v["id"], []), "posizioni_partiti": pos_p.get(v["id"], []),
            "posizioni_coalizioni": pos_c.get(v["id"], []),
            "voti": None if segreta else voti.get(v["id"], []),
            "motivo_senza_voti": "voto_segreto" if segreta else None,
            "testo_voto_segreto": config.TESTO_VOTO_SEGRETO if segreta else None})

    # indice delle principali, raggruppate per provvedimento (D-39), dal più recente, a blocchi
    gruppi = defaultdict(list)
    for v in vot.values():
        if v["is_principale"]:
            gruppi[v["provvedimento_id"]].append({k: v[k] for k in S.VotazioneIndice.model_fields})
    voci = []
    for pid, vs in gruppi.items():
        p = provv.get(pid) if pid else None
        voci.append({"provvedimento_id": pid, "tipo": p["tipo"] if p else None, "titolo": p["titolo"] if p else None,
                     "tema_id": p["tema_id"] if p else None, "votazioni": vs,
                     "motivo": None if pid else "nessun_riferimento_all_atto"})
    voci.sort(key=lambda x: max(v["data"] for v in x["votazioni"]), reverse=True)
    blocchi = []
    for i, blocco in enumerate(_a_blocchi(voci, _byte), start=1):
        file = f"votazioni/indice/{i:02d}.json"
        ctx.scrivi(file, S.BloccoIndiceVotazioni, {"blocco": i, "provvedimenti": blocco})
        date_ = [v["data"] for x in blocco for v in x["votazioni"]]
        blocchi.append({"blocco": i, "file": file, "dal": min(date_), "al": max(date_), "n_provvedimenti": len(blocco),
                        "n_votazioni": sum(len(x["votazioni"]) for x in blocco)})
    ctx.scrivi("votazioni/index.json", S.IndiceVotazioni, {"blocchi": blocchi})
    log.info("pagine votazione: %d", len(ids))


def provv_breve(p: dict) -> dict:
    """Provvedimento per le liste (tema, indice): atti con numero e link, senza titoli e percorso (pagina della votazione)."""
    return {**{k: p[k] for k in S.ProvvedimentoBreve.model_fields if k != "atti"},
            "atti": [{k: a[k] for k in S.AttoBreve.model_fields} for a in p["atti"]]}


def _a_blocchi(voci: list[dict], misura) -> list[list[dict]]:
    """Divide `voci` in blocchi consecutivi sotto config.EXPORT_BLOCCO_BYTE (misura = byte stimati di una voce)."""
    blocchi, corrente, dim = [], [], 0
    for x in voci:
        n = misura(x)
        if corrente and dim + n > config.EXPORT_BLOCCO_BYTE:
            blocchi.append(corrente)
            corrente, dim = [], 0
        corrente.append(x)
        dim += n
    if corrente:
        blocchi.append(corrente)
    return blocchi


def _byte(x: dict) -> int:
    return len(json.dumps(x, default=str, ensure_ascii=False).encode()) + 1


def _archivio(ctx, vot) -> None:
    """Archivio completo (tutte le votazioni) a blocchi per ramo, in ordine di data (doc 05: ricerca, nessuna pagina)."""
    voci = []
    n = 0
    for ramo in RAMI:
        lista = [_breve(v) for v in vot.values() if v["ramo"] == ramo]
        for blocco in _a_blocchi(lista, _byte):
            n += 1
            file = f"votazioni/archivio/{n:03d}.json"
            ctx.scrivi(file, S.BloccoArchivio, {"blocco": n, "votazioni": blocco})
            voci.append({"blocco": n, "file": file, "ramo": ramo, "dal": blocco[0]["data"], "al": blocco[-1]["data"],
                         "n_votazioni": len(blocco)})
    ctx.scrivi("votazioni/archivio/index.json", S.IndiceArchivio, {"blocchi": voci})


def _affinita(ctx, aff) -> None:
    """Un file per ramo e tipo di soggetto (i gruppi solo per Camera e Senato, D-66); chiave del file: '<ramo>_<tipo>'."""
    file = {}
    for ramo, tipo in sorted({(a["ramo"], a["soggetto_tipo"]) for a in aff}):
        file[f"{ramo}_{tipo}"] = f"affinita/{ramo}_{tipo}.json"
        ctx.scrivi(file[f"{ramo}_{tipo}"], S.FileAffinita, {
            "ramo": ramo, "soggetto_tipo": tipo,
            "affinita": [a for a in aff if a["ramo"] == ramo and a["soggetto_tipo"] == tipo]})
    ctx.scrivi("affinita.json", S.IndiceAffinita, {"file": file})


def _sezioni(ctx, con, vot, refresh) -> list[dict]:
    """Sezioni a parte (D-70): mozioni (a blocchi) e immunità parlamentari. Le pagine si decidono in S3 (D-67)."""
    lista = []
    for m in moz.mozioni(con, refresh=refresh):
        motivo = m.pop("motivo_primo_firmatario")
        lista.append({**m, "motivo": motivo})
    voci = []
    for ramo in RAMI:
        for i, blocco in enumerate(_a_blocchi([m for m in lista if m["ramo"] == ramo], _byte), start=1):
            file = f"sezioni/mozioni/{ramo}_{i:02d}.json"
            ctx.scrivi(file, S.SezioneMozioni, {"ramo": ramo, "blocco": i, "mozioni": blocco})
            voci.append({"file": file, "ramo": ramo, "n_mozioni": len(blocco),
                         "n_votazioni": sum(len(m["votazioni"]) for m in blocco)})
    ctx.scrivi("sezioni/mozioni.json", S.IndiceMozioni, {"etichetta": moz.ETICHETTA, "blocchi": voci})

    docs = defaultdict(list)
    for r in righe(con, "SELECT * FROM votazione_documento ORDER BY votazione_id, documento_id"):
        docs[r.pop("votazione_id")].append(r)
    imm = []
    for v in vot.values():
        if v["sezione"] == "immunita":
            segreta = v["modalita"] == "segreta"
            imm.append({"votazione": _breve(v), "documenti": docs.get(v["id"], []), "voti_pubblici": not segreta,
                        "testo_voto_segreto": config.TESTO_VOTO_SEGRETO if segreta else None})
    ctx.scrivi("sezioni/immunita.json", S.SezioneImmunita, {"votazioni": imm})
    return lista
