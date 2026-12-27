"""Verifica della metodologia (sola lettura: nessuna tabella del DB viene modificata, nessuna richiesta di rete).

1. Assenti del Senato contro Openpolis (D-05, solo verifica): per ogni senatore i conteggi di `statistiche_persona`
   contro i `memberships` Openpolis in cache; poi il confronto voto per voto sulle votazioni del Senato di cui la
   cache ha il dettaglio (`votings/<id>/`). Solo cache: le votazioni senza dettaglio in cache sono contate a parte.
2. Sensibilità delle soglie delle posizioni di gruppo (doc 04, D-55): una soglia alla volta, stessa query di
   `metrics.sql_posizioni_gruppo`; posizioni cambiate per ramo e gruppo, allineamento e affinità.

Output in data/processed/qa/ (non versionati): senato_assenti_openpolis.csv, senato_voti_diversi_openpolis.csv,
sensibilita_soglie.csv, sensibilita_passaggi.csv, sensibilita_affinita.csv e paragrafo_soglie.md (il paragrafo
"Quanto contano le soglie" del doc 04 con i numeri dei dati correnti, da riportare nel doc 04 prima del lancio).
Riepilogo e tabelle in docs/DATA_NOTES.md.
"""

from __future__ import annotations

import csv
import logging
from collections import Counter
from pathlib import Path

import duckdb

import config
import metrics
import openpolis_client

log = logging.getLogger("verifica_metodologia")

QA_DIR = config.PROCESSED_DIR / "qa"

# Voti Openpolis del dettaglio di una votazione -> nostre espressioni (PNV = presente non votante,
# RNV = richiedente non votante, SEC = partecipa a una votazione segreta).
# Un codice che non è qui è un errore, mai un default.
VOTI_OPENPOLIS = {"AYE": "favorevole", "NO": "contrario", "ABST": "astenuto", "ABSE": "assente",
                  "MIS": "missione", "PRES": "presidente", "PNV": "non_votante", "RNV": "non_votante",
                  "SEC": "voto_segreto"}
NESSUNA_RIGA = "(nessuna riga)"

# Varianti dell'analisi di sensibilità: una soglia alla volta, le altre come in config.
VARIANTI = {
    "maggioranza 45%": {"soglia_maggioranza": 0.45},
    "maggioranza 55%": {"soglia_maggioranza": 0.55},
    "distacco 5 punti": {"soglia_divario": 0.05},
    "distacco 15 punti": {"soglia_divario": 0.15},
    "soglia assente 15%": {"soglia_presenza": 0.15},
    "soglia assente 25%": {"soglia_presenza": 0.25},
}
SCELTE = "'favorevole', 'contrario', 'astenuto'"
# Paragrafo del doc 04: si nominano i gruppi in cui almeno una variante cambia più di questa quota (%) delle posizioni.
PARAGRAFO_SOGLIA_GRUPPI = 2.0


# ---------- 1. Assenti del Senato ----------------------------------------------

def confronta_voti(nostri: dict[str, str], openpolis: dict[str, str]) -> list[tuple[str, str, str]]:
    """(persona, nostra espressione, espressione Openpolis) per ogni persona con valori diversi.
    Una persona presente su un solo lato ha NESSUNA_RIGA sull'altro."""
    return [(p, nostri.get(p, NESSUNA_RIGA), openpolis.get(p, NESSUNA_RIGA))
            for p in sorted(set(nostri) | set(openpolis))
            if nostri.get(p, NESSUNA_RIGA) != openpolis.get(p, NESSUNA_RIGA)]


def _membri_openpolis() -> list[dict]:
    url = f"{config.OPENPOLIS_API}/memberships/?branch=S&page_size=500"
    out = []
    while url:
        pagina = openpolis_client.da_cache(url)
        if pagina is None:
            raise RuntimeError(f"memberships Openpolis non in cache: {url}")
        out.extend(pagina["results"])
        url = pagina.get("next")
    return out


def _votazioni_openpolis() -> list[dict]:
    url = f"{config.OPENPOLIS_API}/votings/?branch=S&page_size=500"
    out = []
    while url:
        pagina = openpolis_client.da_cache(url)
        if pagina is None:
            raise RuntimeError(f"elenco votazioni Openpolis non in cache: {url}")
        out.extend(pagina["results"])
        url = pagina.get("next")
    return out


def assenti_senato(con: duckdb.DuckDBPyConnection) -> tuple[list[dict], list[dict], dict]:
    """Per senatore: assenti nostri e Openpolis, con la scomposizione della differenza
    (aggregato Openpolis − dettagli Openpolis) + (dettagli Openpolis − nostri sulle votazioni comuni)
    − (nostri sulle votazioni assenti dall'elenco Openpolis). Poi le differenze voto per voto."""
    membri = [m for m in _membri_openpolis() if m.get("osr_identifier")]
    persona_uri = dict(con.execute("SELECT uri_senato, id FROM persona WHERE uri_senato IS NOT NULL").fetchall())
    slug_persona = {m["slug"]: persona_uri[m["osr_identifier"]] for m in membri if m["osr_identifier"] in persona_uri}
    membro = {slug_persona[m["slug"]]: m for m in membri if m["slug"] in slug_persona}

    nostre: dict[str, dict] = {}
    for ident, zid, tipo, modalita, pid, espr in con.execute("""
            SELECT regexp_extract(z.fonte_uri, '[^/]+$'), z.id, z.tipo, z.modalita, v.persona_id, v.espressione
            FROM votazione z JOIN voto v ON v.votazione_id = z.id WHERE z.ramo = 'senato'""").fetchall():
        nostre.setdefault(ident, {"id": zid, "tipo": tipo, "modalita": modalita, "voti": {}})["voti"][pid] = espr

    elenco = _votazioni_openpolis()
    differenze, senza_dettaglio = [], 0
    op_assenti, op_votazioni = Counter(), Counter()
    for x in elenco:
        d = openpolis_client.da_cache(openpolis_client.url_votazione(x["identifier"]))
        if d is None:
            senza_dettaglio += 1
            continue
        op = {}
        for m in d["members_votes"]:
            slug = m["membership"]["slug"]
            op[slug_persona.get(slug, f"non_abbinato:{slug}")] = VOTI_OPENPOLIS[m["vote"]]
        for pid, espr in op.items():
            op_votazioni[pid] += 1
            op_assenti[pid] += espr == "assente"
        z = nostre.get(x["identifier"])
        for pid, noi, loro in confronta_voti(z["voti"] if z else {}, op):
            differenze.append({"identificativo": x["identifier"], "votazione_id": z and z["id"],
                               "data": d["sitting"]["date"], "tipo": z and z["tipo"],
                               "modalita": z and z["modalita"], "persona_id": pid, "noi": noi, "openpolis": loro})

    # nostri assenti nel perimetro delle presenze (metrics), divisi tra votazioni comuni e solo nostre
    in_openpolis = {x["identifier"] for x in elenco}
    assenti_comuni, assenti_solo_noi = Counter(), Counter()
    for pid, ident in con.execute(f"""
            SELECT v.persona_id, regexp_extract(z.fonte_uri, '[^/]+$') FROM voto v JOIN votazione z ON z.id = v.votazione_id
            WHERE z.ramo = 'senato' AND z.modalita IN ('nominale', 'appello', 'segreta')
              AND z.tipo NOT IN ({metrics._sql_lista(metrics.TIPI_ESCLUSI)}) AND v.espressione = 'assente'""").fetchall():
        (assenti_comuni if ident in in_openpolis else assenti_solo_noi)[pid] += 1

    persone = []
    for pid, nv, npres, nass, nmis, in_carica in con.execute("""
            SELECT s.persona_id, s.n_votazioni, s.n_presenze, s.n_assenze, s.n_missioni,
                   bool_or(m.data_fine IS NULL) AS in_carica
            FROM statistiche_persona s JOIN mandato m ON m.persona_id = s.persona_id AND m.ramo = 'senato'
            WHERE s.ramo = 'senato' GROUP BY ALL ORDER BY s.persona_id""").fetchall():
        o = membro.get(pid)
        persone.append({
            "persona_id": pid, "in_carica": in_carica, "openpolis_slug": o and o["slug"],
            "votazioni_noi": nv, "votazioni_openpolis": o and o["n_voting"],
            "votazioni_openpolis_dettagli": op_votazioni[pid] if o else None,
            "presenti_noi": npres, "presenti_openpolis": o and o["n_present"],
            "missioni_noi": nmis, "missioni_openpolis": o and o["n_mission"],
            "assenti_noi": nass, "assenti_openpolis": o and o["n_absent"],
            "assenti_differenza": (o["n_absent"] - nass) if o and nass is not None else None,
            "assenti_openpolis_dettagli": op_assenti[pid] if o else None,
            "assenti_noi_votazioni_comuni": assenti_comuni[pid],
            "assenti_noi_solo_noi": assenti_solo_noi[pid],
        })
    info = {"votazioni_openpolis": len(elenco), "senza_dettaglio_in_cache": senza_dettaglio,
            "matrice": Counter((r["noi"], r["openpolis"]) for r in differenze)}
    return persone, differenze, info


# ---------- 2. Sensibilità delle soglie ----------------------------------------

def _crea_posizioni(con: duckdb.DuckDBPyConnection, tabella: str, **soglie: float) -> None:
    con.execute(f"""CREATE OR REPLACE TEMP TABLE {tabella} AS
                    SELECT p.votazione_id, p.gruppo_id, z.ramo, p.posizione
                    FROM ({metrics.sql_posizioni_gruppo(**soglie)}) p
                    JOIN votazione z ON z.id = p.votazione_id""")


def _allineamento(con: duckdb.DuckDBPyConnection, tabella: str) -> tuple[dict, dict]:
    """Per gruppo (voti concordi / confrontabili) e media delle persone per ramo, come statistiche_persona."""
    base = f"""SELECT x.persona_id, x.ramo, x.gruppo_id, x.espressione = p.posizione AS ok
               FROM _voti_allineamento x JOIN {tabella} p USING (votazione_id, gruppo_id)
               WHERE p.posizione IN ({SCELTE})"""
    per_gruppo = {(r, g): 100.0 * ok / n for r, g, n, ok in con.execute(
        f"SELECT ramo, gruppo_id, count(*), count(*) FILTER (WHERE ok) FROM ({base}) GROUP BY ALL").fetchall()}
    per_ramo = dict(con.execute(f"""SELECT ramo, avg(pct) FROM (
        SELECT persona_id, ramo, 100.0 * count(*) FILTER (WHERE ok) / count(*) AS pct FROM ({base}) GROUP BY ALL)
        GROUP BY 1""").fetchall())
    return per_gruppo, per_ramo


def _affinita(con: duckdb.DuckDBPyConnection, tabella: str) -> dict:
    """Doc 04, Affinità: stessa posizione netta, escluse le posizioni non nette. (ramo, g1, g2) -> (n, %)."""
    return {(r, g1, g2): (n, 100.0 * s / n) for r, g1, g2, n, s in con.execute(f"""
        SELECT a.ramo, a.gruppo_id, b.gruppo_id, count(*), count(*) FILTER (WHERE a.posizione = b.posizione)
        FROM {tabella} a JOIN {tabella} b ON a.votazione_id = b.votazione_id AND a.gruppo_id < b.gruppo_id
        WHERE a.posizione IN ({SCELTE}) AND b.posizione IN ({SCELTE}) GROUP BY ALL""").fetchall()}


def sensibilita(con: duckdb.DuckDBPyConnection) -> tuple[list[dict], list[dict], list[dict]]:
    """(righe per variante/ramo/gruppo, passaggi tra posizioni, riepilogo dell'affinità per ramo)."""
    _crea_posizioni(con, "_pos_base")
    diverse = con.execute("""SELECT count(*) FROM _pos_base b FULL JOIN posizione_gruppo p USING (votazione_id, gruppo_id)
                             WHERE b.posizione IS DISTINCT FROM p.posizione
                                OR b.votazione_id IS NULL OR p.votazione_id IS NULL""").fetchone()[0]
    if diverse:
        raise RuntimeError(f"la variante di base differisce da posizione_gruppo in {diverse} righe: rilanciare --step metriche")
    con.execute(f"""CREATE OR REPLACE TEMP TABLE _voti_allineamento AS
        SELECT v.persona_id, z.ramo, v.votazione_id, v.gruppo_id, v.espressione
        FROM voto v JOIN votazione z ON z.id = v.votazione_id
        WHERE z.modalita IN ('nominale', 'appello') AND z.tipo NOT IN ({metrics._sql_lista(metrics.TIPI_ESCLUSI)})
          AND v.stato_gruppo = 'registrato' AND v.espressione IN ({SCELTE})
          AND NOT EXISTS (SELECT 1 FROM presidenza_assemblea pa WHERE pa.persona_id = v.persona_id AND pa.ramo = z.ramo
                          AND z.data BETWEEN pa.data_inizio AND coalesce(pa.data_fine, DATE '9999-12-31'))""")
    nomi = dict(con.execute("SELECT id, coalesce(sigla, nome_ufficiale) FROM gruppo").fetchall())
    al_base, alr_base = _allineamento(con, "_pos_base")
    af_base = _affinita(con, "_pos_base")
    righe, passaggi, affinita = [], [], []
    for nome, soglie in VARIANTI.items():
        _crea_posizioni(con, "_pos_var", **soglie)
        al_v, alr_v = _allineamento(con, "_pos_var")
        af_v = _affinita(con, "_pos_var")
        for ramo, gruppo, n, cambiate in con.execute("""
                SELECT b.ramo, b.gruppo_id, count(*), count(*) FILTER (WHERE b.posizione IS DISTINCT FROM v.posizione)
                FROM _pos_base b JOIN _pos_var v USING (votazione_id, gruppo_id)
                GROUP BY GROUPING SETS ((b.ramo), (b.ramo, b.gruppo_id)) ORDER BY 1, 2 NULLS FIRST""").fetchall():
            if gruppo is None:
                ab, av = alr_base[ramo], alr_v[ramo]
                coppie = [abs(af_v[k][1] - af_base[k][1]) for k in af_base if k[0] == ramo and k in af_v]
            else:
                ab, av = al_base.get((ramo, gruppo)), al_v.get((ramo, gruppo))
                coppie = [abs(af_v[k][1] - af_base[k][1]) for k in af_base
                          if k[0] == ramo and gruppo in k[1:] and k in af_v]
            righe.append({
                "variante": nome, "ramo": ramo, "gruppo_id": gruppo or "TOTALE", "gruppo": nomi.get(gruppo, "TOTALE"),
                "posizioni": n, "cambiate": cambiate, "pct_cambiate": round(100 * cambiate / n, 3),
                "allineamento_base": None if ab is None else round(ab, 3),
                "allineamento_variante": None if av is None else round(av, 3),
                "allineamento_delta": None if ab is None or av is None else round(av - ab, 3),
                "affinita_coppie": len(coppie),
                "affinita_delta_medio": round(sum(coppie) / len(coppie), 3) if coppie else None,
                "affinita_delta_max": round(max(coppie), 3) if coppie else None,
            })
        for ramo, da, a, n in con.execute("""
                SELECT b.ramo, coalesce(b.posizione, 'NULL'), coalesce(v.posizione, 'NULL'), count(*)
                FROM _pos_base b JOIN _pos_var v USING (votazione_id, gruppo_id)
                WHERE b.posizione IS DISTINCT FROM v.posizione GROUP BY ALL ORDER BY 1, 4 DESC""").fetchall():
            passaggi.append({"variante": nome, "ramo": ramo, "da": da, "a": a, "n": n})
        for ramo in ("camera", "senato"):
            d = sorted(((abs(af_v[k][1] - af_base[k][1]), k) for k in af_base if k[0] == ramo and k in af_v),
                       reverse=True)
            delta, (_, g1, g2) = d[0]
            affinita.append({"variante": nome, "ramo": ramo, "coppie": len(d),
                             "delta_medio": round(sum(x for x, _ in d) / len(d), 3),
                             "coppie_oltre_1_punto": sum(1 for x, _ in d if x > 1),
                             "delta_max": round(delta, 3), "coppia_max": f"{nomi[g1]} – {nomi[g2]}",
                             "base": f"{af_base[(ramo, g1, g2)][1]:.2f}% su {af_base[(ramo, g1, g2)][0]}",
                             "variante_valore": f"{af_v[(ramo, g1, g2)][1]:.2f}% su {af_v[(ramo, g1, g2)][0]}"})
    return righe, passaggi, affinita


def _num(x: float, decimali: int) -> str:
    return f"{x:.{decimali}f}".replace(".", ",")


def _art(n: str, lo: str, elisa: str, altro: str) -> str:
    """Articolo davanti a un numero letto in italiano (lo 0,5 · l'8,4 · l'1,2 · l'11 · il 5,4)."""
    intero = n.split(",")[0]
    if intero == "0":
        return lo
    return elisa if intero in ("1", "11") or intero.startswith("8") else altro


def _pct(x: float, decimali: int, lo: str = "lo ", elisa: str = "l'", altro: str = "il ") -> str:
    n = _num(x, decimali)
    return f"{_art(n, lo, elisa, altro)}{n}%"


def paragrafo_soglie(con: duckdb.DuckDBPyConnection, righe: list[dict]) -> str:
    """Paragrafo "Quanto contano le soglie" del doc 04 (testo approvato dalla redazione il 27/10/2026), con i numeri
    rigenerati da `righe` (output di `sensibilita`)."""
    data = con.execute("SELECT max(data) FROM votazione").fetchone()[0]
    totali = [r for r in righe if r["gruppo_id"] == "TOTALE"]
    n_pos = sum(r["posizioni"] for r in totali if r["variante"] == next(iter(VARIANTI)))
    per_variante = {v: 100 * sum(r["cambiate"] for r in totali if r["variante"] == v) / n_pos for v in VARIANTI}
    frasi_ramo = []
    for ramo, nome_ramo, art in (("camera", "Camera", "Alla"), ("senato", "Senato", "Al")):
        top = max((r for r in totali if r["ramo"] == ramo), key=lambda r: r["cambiate"] / r["posizioni"])
        frasi_ramo.append(f"{art} {nome_ramo} la variante con più cambiamenti ({top['variante']}) cambia "
                          f"{_pct(100 * top['cambiate'] / top['posizioni'], 1)} delle posizioni del ramo.")
    delta_al = max(abs(r["allineamento_delta"]) for r in totali)
    nomi = dict(con.execute("SELECT id, nome_ufficiale FROM gruppo").fetchall())
    massimi: dict[tuple[str, str], float] = {}
    for r in righe:
        if r["gruppo_id"] != "TOTALE":
            k = (r["ramo"], r["gruppo_id"])
            massimi[k] = max(massimi.get(k, 0.0), 100 * r["cambiate"] / r["posizioni"])
    gruppi = []
    for (ramo, g), m in sorted(massimi.items(), key=lambda kv: (kv[0][0], -kv[1])):
        if m > PARAGRAFO_SOGLIA_GRUPPI:
            nome = nomi[g].capitalize() if nomi[g].isupper() else nomi[g]
            gruppi.append(f"{nome} {'della Camera' if ramo == 'camera' else 'del Senato'} "
                          f"(fino {_pct(m, 1, 'allo ', 'all' + chr(39), 'al ')} delle sue posizioni)")
    elenco = ", ".join(gruppi[:-1]) + " e " + gruppi[-1] if len(gruppi) > 1 else "".join(gruppi)
    return (
        "**Quanto contano le soglie.** Abbiamo ricalcolato tutte le posizioni di gruppo cambiando una soglia alla "
        "volta: maggioranza al 45% o al 55% invece del 50%, distacco di 5 o 15 punti invece di 10, soglia di assenza "
        "al 15% o al 25% invece del 20%. "
        f"Con i dati al {data:%d/%m/%Y} ({n_pos:,} posizioni di gruppo nei due rami), ciascuna variante cambia tra "
        f"{_pct(min(per_variante.values()), 2)} e {_pct(max(per_variante.values()), 2)} delle posizioni dei due rami "
        f"insieme. {' '.join(frasi_ramo)} L'allineamento medio dei parlamentari al proprio gruppo cambia al massimo "
        f"di {_num(delta_al, 2)} punti. "
        + (f"Una variante cambia più del {_num(PARAGRAFO_SOGLIA_GRUPPI, 0)}% delle posizioni di un gruppo solo nei "
           f"gruppi {elenco}. " if gruppi else "")
        + "La tabella completa, per variante e per gruppo, è nel file `sensibilita_soglie.csv` del dataset pubblico, scaricabile dalla pagina Dati."
    ).replace(f"{n_pos:,}", f"{n_pos:,}".replace(",", "."))


# ---------- Esecuzione ----------------------------------------------------------

def _scrivi(nome: str, righe: list[dict]) -> Path:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    path = QA_DIR / nome
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(righe[0]))
        w.writeheader()
        w.writerows(righe)
    return path


def esegui(con: duckdb.DuckDBPyConnection) -> None:
    persone, differenze, info = assenti_senato(con)
    _scrivi("senato_assenti_openpolis.csv", persone)
    if differenze:
        _scrivi("senato_voti_diversi_openpolis.csv", differenze)
    log.info("assenti Senato: %d senatori, %d votazioni Openpolis (%d senza dettaglio in cache), %d voti diversi",
             len(persone), info["votazioni_openpolis"], info["senza_dettaglio_in_cache"], len(differenze))
    for (noi, loro), n in info["matrice"].most_common():
        log.info("  noi %-15s openpolis %-15s %d", noi, loro, n)
    righe, passaggi, affinita = sensibilita(con)
    _scrivi("sensibilita_soglie.csv", righe)
    _scrivi("sensibilita_passaggi.csv", passaggi)
    _scrivi("sensibilita_affinita.csv", affinita)
    testo = paragrafo_soglie(con, righe)
    (QA_DIR / "paragrafo_soglie.md").write_text(testo + "\n", encoding="utf-8")
    log.info("paragrafo del doc 04 rigenerato in %s:\n%s", QA_DIR / "paragrafo_soglie.md", testo)
    for r in righe:
        if r["gruppo_id"] == "TOTALE":
            log.info("sensibilità %-20s %-7s %6d/%d (%.3f%%) allineamento %s -> %s", r["variante"], r["ramo"],
                     r["cambiate"], r["posizioni"], r["pct_cambiate"], r["allineamento_base"], r["allineamento_variante"])
