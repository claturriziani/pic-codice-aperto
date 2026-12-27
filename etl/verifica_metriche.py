"""Confronto delle metriche con Openpolis (T2.5; D-05, solo verifica; doc 04, "Verifica esterna").

Sola lettura: nessuna tabella del DB viene modificata, nessuna richiesta di rete (Openpolis solo dalla cache).

1. Parlamentari: config.OPENPOLIS_CAMPIONE_PERSONE_PER_RAMO deputati e senatori in carica dall'inizio della legislatura,
   estratti con random.Random(config.OPENPOLIS_SEED). Stessa formula sui due lati (`memberships` Openpolis):
   presenza 1 = presenti / (votazioni − missioni), presenza 2 = presenti / votazioni; voti diversi dal gruppo come
   conteggio (`n_rebels`) e in punti sulle nostre votazioni di allineamento.
2. Gruppi: config.OPENPOLIS_CAMPIONE_GRUPPI gruppi estratti con lo stesso seme tra quelli con almeno
   GRUPPI_MIN_VOTAZIONI votazioni in comune con il dettaglio Openpolis in cache (`votings/<id>/`, `groups_votes`).
   Il gruppo Openpolis di una votazione corrisponde al nostro gruppo più frequente tra i suoi membri in quella
   votazione. Si confrontano le quote di posizioni favorevoli, contrarie, astenute e "altre" e la concordanza sulle
   votazioni in cui entrambi hanno una posizione favorevole, contraria o astenuta.
3. Presenze di tutti i senatori (la stessa funzione del controllo `openpolis_presenze_senato`).

Gli scarti sopra config.OPENPOLIS_SOGLIA_ANALISI punti vanno in docs/DATA_NOTES.md con i numeri.
Output in data/processed/qa/ (non versionati): openpolis_metriche_persone.csv, openpolis_metriche_gruppi.csv,
openpolis_presenze_senato.csv.
"""

from __future__ import annotations

import csv
import logging
import random
from collections import Counter, defaultdict
from pathlib import Path

import duckdb

import checks
import config
import metrics
import openpolis_client

log = logging.getLogger("verifica_metriche")

QA_DIR = config.PROCESSED_DIR / "qa"
GRUPPI_MIN_VOTAZIONI = 150
# Voto del gruppo su Openpolis -> nostra posizione netta; gli altri codici (NV, NVOT, SEC) sono "altra".
VOTI_GRUPPO_OPENPOLIS = {"AYE": "favorevole", "NO": "contrario", "ABST": "astenuto"}
ALTRA = "altra"


def _scrivi(path: Path, righe: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        if not righe:
            f.write("")
            return
        w = csv.DictWriter(f, fieldnames=list(righe[0]))
        w.writeheader()
        w.writerows(righe)


def _da_cache_tutte(url: str) -> list[dict]:
    out = []
    while url:
        pagina = openpolis_client.da_cache(url)
        if pagina is None:
            raise RuntimeError(f"pagina Openpolis non in cache: {url}")
        out.extend(pagina["results"])
        url = pagina.get("next")
    return out


def _membri_openpolis() -> list[dict]:
    # l'API restituisce entrambi i rami con qualsiasi `branch` (DATA_NOTES, controllo openpolis_partiti)
    return _da_cache_tutte(f"{config.OPENPOLIS_API}/memberships/?branch=C&page_size=500")


def _chiave_persona(m: dict) -> tuple[str, str] | None:
    if m.get("osr_identifier"):
        return "senato", m["osr_identifier"]
    if m.get("ocd_identifier"):
        num = m["ocd_identifier"].rsplit("/p", 1)[-1]
        return "camera", f"http://dati.camera.it/ocd/deputato.rdf/d{num}_19"
    return None


def _persone_openpolis(con: duckdb.DuckDBPyConnection) -> dict[str, dict]:
    """slug Openpolis -> {persona_id, ramo, membership}."""
    uri = {("camera", u): p for p, u in con.execute("SELECT id, uri_camera FROM persona WHERE uri_camera IS NOT NULL").fetchall()}
    uri |= {("senato", u): p for p, u in con.execute("SELECT id, uri_senato FROM persona WHERE uri_senato IS NOT NULL").fetchall()}
    out = {}
    for m in _membri_openpolis():
        k = _chiave_persona(m)
        if k in uri:
            out[m["slug"]] = {"persona_id": uri[k], "ramo": k[0], "membership": m}
    return out


# ---------- 1. Parlamentari -----------------------------------------------------

def campione_persone(con: duckdb.DuckDBPyConnection) -> list[tuple[str, str]]:
    rnd = random.Random(config.OPENPOLIS_SEED)
    out = []
    for ramo in ("camera", "senato"):
        candidati = [r[0] for r in con.execute("""
            SELECT m.persona_id FROM mandato m
            WHERE m.ramo = ? AND m.data_inizio <= ? AND m.data_fine IS NULL
              AND NOT EXISTS (SELECT 1 FROM presidenza_assemblea pa WHERE pa.persona_id = m.persona_id)
            ORDER BY m.persona_id""", [ramo, config.DATA_INIZIO_LEGISLATURA]).fetchall()]
        out += [(ramo, p) for p in rnd.sample(candidati, config.OPENPOLIS_CAMPIONE_PERSONE_PER_RAMO)]
    return out


def _pct(num, den):
    return 100 * num / den if num is not None and den else None


def confronto_persone(con: duckdb.DuckDBPyConnection, persone_op: dict[str, dict]) -> list[dict]:
    per_persona = {(v["ramo"], v["persona_id"]): v["membership"] for v in persone_op.values()}
    righe = []
    for ramo, pid in campione_persone(con):
        nv, npres, nass, nmis, n_all, n_div = con.execute("""
            SELECT n_votazioni, n_presenze, n_assenze, n_missioni, n_votazioni_allineamento, n_voti_diversi_gruppo
            FROM statistiche_persona WHERE persona_id = ? AND ramo = ?""", [pid, ramo]).fetchone()
        m = per_persona.get((ramo, pid), {})
        op = {k: m.get(k) for k in ("n_voting", "n_present", "n_absent", "n_mission", "n_rebels")}
        p1, p1_op = _pct(npres, nv - nmis), _pct(op["n_present"], (op["n_voting"] or 0) - (op["n_mission"] or 0))
        p2, p2_op = _pct(npres, nv), _pct(op["n_present"], op["n_voting"])
        div_punti = (_pct(op["n_rebels"], n_all) - _pct(n_div, n_all)) if op["n_rebels"] is not None and n_all else None
        riga = {"ramo": ramo, "persona_id": pid, "votazioni": nv, "votazioni_op": op["n_voting"],
                "presenti": npres, "presenti_op": op["n_present"], "assenti": nass, "assenti_op": op["n_absent"],
                "missioni": nmis, "missioni_op": op["n_mission"],
                "presenza1": p1, "presenza1_op": p1_op, "delta_presenza1": None if None in (p1, p1_op) else p1 - p1_op,
                "presenza2": p2, "presenza2_op": p2_op, "delta_presenza2": None if None in (p2, p2_op) else p2 - p2_op,
                "voti_diversi": n_div, "voti_diversi_op": op["n_rebels"], "votazioni_allineamento": n_all,
                "delta_voti_diversi_punti": div_punti}
        riga["sopra_soglia"] = any(abs(riga[k]) > config.OPENPOLIS_SOGLIA_ANALISI for k in
                                   ("delta_presenza1", "delta_presenza2", "delta_voti_diversi_punti")
                                   if riga[k] is not None)
        righe.append(riga)
    return righe


# ---------- 2. Gruppi -----------------------------------------------------------

def _id_openpolis_votazioni(con: duckdb.DuckDBPyConnection) -> dict[str, str]:
    """id Openpolis -> nostra votazione, nel perimetro delle posizioni."""
    out = {r[0]: r[1] for r in con.execute(f"""
        SELECT regexp_extract(z.fonte_uri, '[^/]+$'), z.id FROM votazione z
        WHERE {metrics.PERIMETRO_POSIZIONI} AND z.fonte_id IN ('camera_sparql', 'senato_sparql')""").fetchall()}
    perimetro = {r[0] for r in con.execute(
        f"SELECT z.id FROM votazione z WHERE {metrics.PERIMETRO_POSIZIONI}").fetchall()}
    for id_op, (vid, *_resto) in config.D27_VOTAZIONI.items():
        if vid in perimetro:
            out[id_op] = vid
    for id_op, d in config.D61_VOTAZIONI.items():
        if d["id"] in perimetro:
            out[id_op] = d["id"]
    return out


def voti_gruppo_openpolis(con: duckdb.DuckDBPyConnection, persone_op: dict[str, dict]) -> dict[tuple[str, str], str]:
    """(nostra votazione, nostro gruppo) -> voto del gruppo su Openpolis, per le votazioni con dettaglio in cache."""
    votazioni = _id_openpolis_votazioni(con)
    gruppo_al_voto = defaultdict(dict)  # votazione -> persona -> gruppo
    for vid, pid, gid in con.execute(f"""
            SELECT v.votazione_id, v.persona_id, v.gruppo_id FROM voto v JOIN votazione z ON z.id = v.votazione_id
            WHERE {metrics.PERIMETRO_POSIZIONI} AND v.gruppo_id IS NOT NULL""").fetchall():
        gruppo_al_voto[vid][pid] = gid
    out = {}
    for id_op, vid in votazioni.items():
        d = openpolis_client.da_cache(openpolis_client.url_votazione(id_op))
        if not d or "groups_votes" not in d:
            continue
        membri = defaultdict(Counter)  # acronimo Openpolis -> nostri gruppi dei suoi membri
        for mv in d.get("members_votes") or []:
            slug = (mv.get("membership") or {}).get("slug")
            acr = (mv.get("group") or {}).get("acronym")
            pid = persone_op.get(slug, {}).get("persona_id")
            if pid and acr and pid in gruppo_al_voto[vid]:
                membri[acr][gruppo_al_voto[vid][pid]] += 1
        for g in d["groups_votes"]:
            acr = g["group"]["acronym"]
            if g["group"].get("branch") == "parlamento" or not membri[acr]:
                continue  # Maggioranza, Opposizione, Nessun gruppo: non sono gruppi parlamentari
            nostro = membri[acr].most_common(1)[0][0]
            out[(vid, nostro)] = g["vote"]
    return out


def confronto_gruppi(con: duckdb.DuckDBPyConnection, op: dict[tuple[str, str], str]) -> list[dict]:
    nostre = {(v, g): p for v, g, p in con.execute(
        "SELECT votazione_id, gruppo_id, posizione FROM posizione_gruppo").fetchall()}
    comuni = defaultdict(list)
    for (vid, gid), voto in op.items():
        if (vid, gid) in nostre:
            comuni[gid].append((nostre[(vid, gid)], VOTI_GRUPPO_OPENPOLIS.get(voto, ALTRA), voto))
    candidati = sorted(g for g, c in comuni.items() if len(c) >= GRUPPI_MIN_VOTAZIONI)
    scelti = sorted(random.Random(config.OPENPOLIS_SEED).sample(candidati, config.OPENPOLIS_CAMPIONE_GRUPPI))
    nomi = dict(con.execute("SELECT id, coalesce(sigla, nome_ufficiale) FROM gruppo").fetchall())
    righe = []
    for gid in scelti:
        coppie = comuni[gid]
        n = len(coppie)
        noi = Counter(p if p in metrics.POSIZIONI_NETTE else ALTRA for p, _, _ in coppie)
        loro = Counter(o for _, o, _ in coppie)
        n_nette, n_uguali = metrics.pct_concordanza([p for p, _, _ in coppie], [o for _, o, _ in coppie])
        riga = {"gruppo_id": gid, "sigla": nomi.get(gid), "votazioni_comuni": n,
                "votazioni_nette_entrambi": n_nette, "concordanza": n_uguali}
        for q in (*metrics.POSIZIONI_NETTE, ALTRA):
            riga[f"pct_{q}"] = 100 * noi[q] / n
            riga[f"pct_{q}_op"] = 100 * loro[q] / n
            riga[f"delta_{q}"] = riga[f"pct_{q}"] - riga[f"pct_{q}_op"]
        riga["nostre_altre"] = "; ".join(f"{k}:{v}" for k, v in sorted(Counter(
            p or "NULL" for p, _, _ in coppie if p not in metrics.POSIZIONI_NETTE).items()))
        riga["op_altre"] = "; ".join(f"{k}:{v}" for k, v in sorted(Counter(
            v for _, o, v in coppie if o == ALTRA).items()))
        riga["sopra_soglia"] = (n_uguali is not None and 100 - n_uguali > config.OPENPOLIS_SOGLIA_ANALISI) or any(
            abs(riga[f"delta_{q}"]) > config.OPENPOLIS_SOGLIA_ANALISI for q in (*metrics.POSIZIONI_NETTE, ALTRA))
        righe.append(riga)
    return righe


def esegui(con: duckdb.DuckDBPyConnection) -> dict[str, list[dict]]:
    persone_op = _persone_openpolis(con)
    risultati = {
        "persone": confronto_persone(con, persone_op),
        "gruppi": confronto_gruppi(con, voti_gruppo_openpolis(con, persone_op)),
        "presenze_senato": checks.presenze_senato_openpolis(con),
    }
    for nome, righe in risultati.items():
        _scrivi(QA_DIR / f"openpolis_metriche_{nome}.csv" if nome != "presenze_senato"
                else QA_DIR / "openpolis_presenze_senato.csv", righe)
    log.info("metriche-qa: %d parlamentari (%d sopra %s punti), %d gruppi (%d sopra soglia), %d senatori",
             len(risultati["persone"]), sum(r["sopra_soglia"] for r in risultati["persone"]),
             config.OPENPOLIS_SOGLIA_ANALISI, len(risultati["gruppi"]),
             sum(r["sopra_soglia"] for r in risultati["gruppi"]), len(risultati["presenze_senato"]))
    return risultati
