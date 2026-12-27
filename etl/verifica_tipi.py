"""Verifica della classificazione dei tipi del Senato con Openpolis (T2.2, D-05: solo verifica, mai negli export).

Openpolis per ogni votazione del Senato ha `is_final`, `is_confidence` e `sub_vote_type`. Confronto:
- finale: nostro tipo 'finale' contro `is_final`;
- fiducia: nostro tipo 'fiducia' o 'sfiducia' contro `is_confidence` (Openpolis marca come fiducia anche le
  mozioni di sfiducia); la sfiducia si verifica a parte sull'oggetto;
- altri tipi: `sub_vote_type` tradotto con OPENPOLIS_SUB_TIPO (i sottotipi senza corrispondenza non si confrontano).
Produce `data/processed/qa/campione_tipi.csv` (40 votazioni del Senato stratificate per tipo + tutte le divergenze).
"""

from __future__ import annotations

import csv
import logging
import random
from collections import Counter, defaultdict

import duckdb

import classify_votazioni
import config
import openpolis_client

log = logging.getLogger("verifica_tipi")

OPENPOLIS_SUB_TIPO = {
    "Emendamenti": "emendamento", "Articolo": "articolo", "ODG": "odg", "Risoluzione": "risoluzione",
    "Questione pregiudiziale": "pregiudiziale", "Mozione": "mozione", "Questione sospensiva": "procedurale",
    "Non passaggio agli articoli": "procedurale",
}
TIPI_CONFRONTATI = ["finale", "fiducia", "emendamento", "articolo", "odg", "risoluzione", "pregiudiziale",
                    "mozione", "procedurale"]
CAMPIONE = 40
QA_DIR = config.PROCESSED_DIR / "qa"


def tipo_openpolis(op: dict) -> str | None:
    """Tipo atteso secondo Openpolis, nella nostra codifica (None = non confrontabile)."""
    if op.get("is_confidence"):
        return "fiducia"
    if op.get("is_final"):
        return "finale"
    return OPENPOLIS_SUB_TIPO.get(op.get("sub_vote_type"))


def _nostro_per_confronto(tipo: str) -> str:
    return "fiducia" if tipo == "sfiducia" else tipo


def confronta(nostre: list[dict], openpolis: dict[str, dict]) -> tuple[dict, list[dict]]:
    """(metriche per tipo {tipo: {tp, fp, fn, precisione, richiamo}}, divergenze).

    `nostre`: votazioni del Senato con id, identificativo di fonte (es. 19-4-1), tipo. Le votazioni assenti da
    Openpolis o con tipo Openpolis non confrontabile non entrano nelle metriche."""
    tp, fp, fn = Counter(), Counter(), Counter()
    divergenze = []
    for v in nostre:
        op = openpolis.get(v["identificativo"])
        if not op:
            continue
        atteso = tipo_openpolis(op)
        nostro = _nostro_per_confronto(v["tipo"])
        if atteso is None:
            continue
        if atteso == nostro:
            tp[nostro] += 1
            continue
        if nostro in TIPI_CONFRONTATI:
            fp[nostro] += 1
        fn[atteso] += 1
        divergenze.append({**v, "tipo_openpolis": atteso, "titolo_openpolis": op.get("title"),
                           "sub_vote_type": op.get("sub_vote_type"), "is_final": op.get("is_final"),
                           "is_confidence": op.get("is_confidence")})
    metriche = {}
    for t in TIPI_CONFRONTATI:
        p = tp[t] / (tp[t] + fp[t]) if tp[t] + fp[t] else None
        r = tp[t] / (tp[t] + fn[t]) if tp[t] + fn[t] else None
        metriche[t] = {"tp": tp[t], "fp": fp[t], "fn": fn[t], "precisione": p, "richiamo": r}
    return metriche, divergenze


def campione_stratificato(nostre: list[dict], n: int = CAMPIONE, seed: int = config.OPENPOLIS_SEED) -> list[dict]:
    """n votazioni casuali, ripartite tra i tipi (almeno una per tipo, il resto in proporzione)."""
    per_tipo = defaultdict(list)
    for v in sorted(nostre, key=lambda x: x["id"]):
        per_tipo[v["tipo"]].append(v)
    rng = random.Random(seed)
    tipi = sorted(per_tipo)
    quote = {t: 1 for t in tipi}
    resto = n - len(tipi)
    tot = sum(len(per_tipo[t]) for t in tipi)
    for t in tipi:
        quote[t] += int(resto * len(per_tipo[t]) / tot)
    while sum(quote.values()) < n:  # arrotondamenti: ai tipi più numerosi
        t = max(tipi, key=lambda x: len(per_tipo[x]) - quote[x])
        quote[t] += 1
    out = []
    for t in tipi:
        out += rng.sample(per_tipo[t], min(quote[t], len(per_tipo[t])))
    return out


def esegui(con: duckdb.DuckDBPyConnection) -> dict:
    nostre = [dict(zip(("id", "data", "oggetto", "tipo", "regola", "fonte_uri"), r)) for r in con.execute(
        """SELECT v.id, v.data, v.oggetto, c.tipo, c.regola, v.fonte_uri FROM votazione v
           JOIN classificazione_votazione c ON c.votazione_id = v.id WHERE v.ramo = 'senato' ORDER BY v.id""").fetchall()]
    for v in nostre:
        v["identificativo"] = v["fonte_uri"].rsplit("/", 1)[-1]
    openpolis = {x["identifier"]: x for x in openpolis_client.votazioni("senato")}
    metriche, divergenze = confronta(nostre, openpolis)
    campione = campione_stratificato([v for v in nostre if v["tipo"] not in ("verifica_numero_legale", "controprova")])
    QA_DIR.mkdir(parents=True, exist_ok=True)
    campi = ["motivo_riga", "id", "data", "ramo", "oggetto", "tipo", "regola", "tipo_openpolis", "titolo_openpolis",
             "fonte_uri", "corretto"]
    with open(QA_DIR / "campione_tipi.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campi, extrasaction="ignore")
        w.writeheader()
        op_tipo = {k: tipo_openpolis(x) for k, x in openpolis.items()}
        for v in campione:
            w.writerow({**v, "motivo_riga": "campione", "ramo": "senato",
                        "tipo_openpolis": op_tipo.get(v["identificativo"]),
                        "titolo_openpolis": (openpolis.get(v["identificativo"]) or {}).get("title")})
        for v in divergenze:
            w.writerow({**v, "motivo_riga": "divergenza_openpolis", "ramo": "senato"})
    scrivi_fiducia_da_verificare(con)
    log.info("confronto Openpolis (Senato): %s; divergenze %d; senza riscontro Openpolis %d",
             {t: (m["precisione"], m["richiamo"]) for t, m in metriche.items()}, len(divergenze),
             sum(1 for v in nostre if v["identificativo"] not in openpolis))
    return {"metriche": metriche, "divergenze": divergenze, "campione": campione,
            "senza_openpolis": [v["id"] for v in nostre if v["identificativo"] not in openpolis]}


# ---------- casi del Senato da verificare a mano sul resoconto (decisione della redazione, 26/10/2026) ----------

FIDUCIA_DA_VERIFICARE = QA_DIR / "senato_fiducia_da_verificare.csv"
COLONNE_DA_VERIFICARE = ["id", "data", "seduta", "oggetto", "tipo_attuale", "link_seduta",
                         "fiducia_nel_resoconto", "totali_resoconto", "url_resoconto"]
COLONNE_REDAZIONE = ["fiducia_nel_resoconto", "totali_resoconto", "url_resoconto"]
# URI della seduta pubblicato dallo SPARQL del Senato (query del 26/10/2026), per le sedute senza votazioni caricate
SEDUTE_SENZA_VOTAZIONI = {90: "http://dati.senato.it/sedutaassemblea/23997"}


def righe_fiducia_da_verificare(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """Votazioni del Senato per appello nominale su emendamenti del Governo ("Em. x.9000" o "il Governo"
    nell'oggetto) che non sono `fiducia` o lo sono per il resoconto (`fiducie_da_resoconto.csv`, restano nel file
    con l'esito della verifica), più le votazioni mancanti del Senato (D-28). Nessuna riclassificazione."""
    righe = [dict(zip(("id", "data", "seduta", "oggetto", "tipo_attuale", "link_seduta"), r)) for r in con.execute(
        """SELECT regexp_extract(v.fonte_uri, '[^/]+$'), v.data, s.numero, v.oggetto, v.tipo, s.fonte_uri
           FROM votazione v JOIN seduta s ON s.id = v.seduta_id
           WHERE v.ramo = 'senato' AND v.modalita = 'appello' AND v.fonte_id = 'senato_sparql'
             AND (v.tipo <> 'fiducia' OR v.id IN (SELECT UNNEST(?::VARCHAR[])))
             AND (regexp_matches(lower(v.oggetto), 'em\\.?\\s*[0-9]+\\.9000') OR lower(v.oggetto) LIKE '%il governo%')
           ORDER BY v.data, v.id""", [sorted(classify_votazioni.fiducie_da_resoconto())]).fetchall()]
    for vid, data, seduta in con.execute(
            "SELECT votazione_id, data, seduta FROM votazione_mancante_fonte WHERE ramo = 'senato' ORDER BY data").fetchall():
        tipo = con.execute("SELECT tipo FROM votazione WHERE id = ?", [vid]).fetchone()  # caricata con D-61
        righe.append({"id": vid, "data": data, "seduta": seduta,
                      "oggetto": "Nessuna votazione pubblicata dallo SPARQL del Senato per questa seduta (D-28)",
                      "tipo_attuale": tipo[0] if tipo else None, "link_seduta": SEDUTE_SENZA_VOTAZIONI.get(seduta)})
    return righe


def scrivi_fiducia_da_verificare(con: duckdb.DuckDBPyConnection) -> int:
    """Scrive il file conservando le colonne già compilate dalla redazione (il file è versionato)."""
    compilate = {}
    if FIDUCIA_DA_VERIFICARE.exists():
        with open(FIDUCIA_DA_VERIFICARE, encoding="utf-8") as f:
            compilate = {r["id"]: r for r in csv.DictReader(f)}
    righe = righe_fiducia_da_verificare(con)
    QA_DIR.mkdir(parents=True, exist_ok=True)
    with open(FIDUCIA_DA_VERIFICARE, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLONNE_DA_VERIFICARE)
        w.writeheader()
        for r in righe:
            w.writerow({**r, **{c: compilate.get(r["id"], {}).get(c, "") for c in COLONNE_REDAZIONE}})
    log.info("%s: %d righe", FIDUCIA_DA_VERIFICARE.name, len(righe))
    return len(righe)

