"""Completezza delle votazioni della Camera (T1.7, D-26, D-28) e voti di D-27.

Riempie `votazione_mancante_fonte` con le votazioni che risultano svolte ma sono assenti dallo
SPARQL ufficiale, da tre riscontri (in quest'ordine di precedenza):
1. numerazione: numeri mancanti tra 1 e il massimo di ogni seduta (`vs19_<seduta>_<n>`);
2. Openpolis (solo verifica, D-05): votazioni con id ufficiale che lo SPARQL non ha, più la
   fiducia del 2024-12-10 senza id ufficiale (`manual_19_396_1`, D-27);
3. dump `votazione-19` (D-26): votazioni nel dump e non nello SPARQL.
I campi descrittivi presi da Openpolis restano in questa tabella e non vanno negli export.

D-27: le 3 votazioni importanti assenti si caricano con i voti nominali di Openpolis, dopo i
controlli di verifica_openpolis; se la Camera le pubblica, restano quelle ufficiali.
"""

from __future__ import annotations

import io
import logging
import re
import zipfile
from collections import Counter, defaultdict
from datetime import date

import duckdb
import httpx

import config
import openpolis_client
import transform_votazioni as tv
import verifica_openpolis

log = logging.getLogger("completezza")

DUMP_URL = "https://dati.camera.it/ocd/dump/votazione-19.rdf.zip"
DUMP_DIR = config.RAW_DIR / "camera" / "dump" / "votazione-19"
_RIGA_DUMP = re.compile(r"^<http://dati\.camera\.it/ocd/votazione\.rdf/vs19_(\d+)_(\d+)>\s+"
                        r"<http://purl\.org/dc/elements/1\.1/date>\s+\"(\d{8})\"")


def dump_votazioni(refresh: bool = False) -> dict[tuple[int, int], date]:
    """(seduta, numero) -> data delle votazioni nel dump votazione-19 (scaricato se manca o con refresh)."""
    path = DUMP_DIR / "votazione-19.rdf"
    if refresh or not path.exists():
        log.info("scarico il dump %s", DUMP_URL)
        r = httpx.get(DUMP_URL, timeout=300, headers={"User-Agent": config.USER_AGENT}, follow_redirects=True)
        r.raise_for_status()
        DUMP_DIR.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            nome = next(n for n in z.namelist() if n.endswith(".rdf"))
            path.write_bytes(z.read(nome))
    out: dict[tuple[int, int], date] = {}
    with path.open(encoding="utf-8") as f:
        for riga in f:
            m = _RIGA_DUMP.match(riga)
            if m:
                g = m.group(3)
                out[(int(m.group(1)), int(m.group(2)))] = date(int(g[:4]), int(g[4:6]), int(g[6:]))
    return out


def _openpolis_per_numero(elenco: list[dict]) -> dict[tuple[int, int], dict]:
    out = {}
    for v in elenco:
        m = re.fullmatch(r"vs19_(\d+)_(\d+)", v["identifier"])
        if m:
            out[(int(m.group(1)), int(m.group(2)))] = v
    return out


def votazioni_mancanti_camera(con: duckdb.DuckDBPyConnection, da: date, a: date,
                              elenco_openpolis: list[dict], dump: dict[tuple[int, int], date]) -> list[dict]:
    """Righe per `votazione_mancante_fonte` (Camera, sedute con data in [da, a])."""
    presenti = {(r[0], r[1]) for r in con.execute(
        "SELECT s.numero, v.numero FROM votazione v JOIN seduta s ON s.id = v.seduta_id "
        "WHERE v.ramo = 'camera' AND v.fonte_id = 'camera_sparql'").fetchall()}
    date_sedute = dict(con.execute(
        "SELECT numero, data FROM seduta WHERE ramo = 'camera' AND data BETWEEN ? AND ?", [da, a]).fetchall())
    op = _openpolis_per_numero(elenco_openpolis)
    oggi = date.today()
    trovate: dict[tuple[int, int], dict] = {}

    def riga(seduta: int, numero: int, giorno: date, fonte: str) -> dict:
        o = op.get((seduta, numero), {})
        return {"votazione_id": tv.id_votazione("camera", giorno.year, seduta, numero), "ramo": "camera",
                "data": giorno, "seduta": seduta, "tipo": o.get("sub_vote_type"),
                "descrizione": o.get("title"), "id_riscontro": o.get("identifier") or f"vs19_{seduta:03d}_{numero:03d}",
                "rilevata_da": fonte, "rilevata_il": oggi}

    massimi: dict[int, int] = defaultdict(int)
    for s, n in presenti:
        massimi[s] = max(massimi[s], n)
    salti = []
    for s, massimo in massimi.items():
        if s not in date_sedute:
            continue
        for n in range(1, massimo):
            if (s, n) not in presenti:
                # un buco di numerazione è una votazione mancante solo se un altro riscontro la conferma
                # (Openpolis o dump); da solo non attesta una votazione (17 casi al 2026-10-20)
                if (s, n) in op or (s, n) in dump:
                    trovate[(s, n)] = riga(s, n, date_sedute[s], "numerazione")
                else:
                    salti.append(f"vs19_{s:03d}_{n:03d}")
    if salti:
        log.info("camera: %d numeri mancanti senza riscontro in Openpolis né nel dump (non registrati come votazioni mancanti): %s",
                 len(salti), ", ".join(sorted(salti)))
    for (s, n), o in op.items():
        giorno = date.fromisoformat(o["sitting"]["date"])
        if da <= giorno <= a and (s, n) not in presenti and (s, n) not in trovate:
            trovate[(s, n)] = riga(s, n, giorno, "openpolis")
    for (s, n), giorno in dump.items():
        if da <= giorno <= a and (s, n) not in presenti and (s, n) not in trovate:
            trovate[(s, n)] = riga(s, n, giorno, "dump")
    out = list(trovate.values())

    # id Openpolis senza numero ufficiale (manual_*): D-27 o duplicati noti; gli altri si segnalano
    for o in elenco_openpolis:
        ident = o["identifier"]
        if re.fullmatch(r"vs19_\d+_\d+", ident) or ident in config.OPENPOLIS_ID_DUPLICATI:
            continue
        giorno = date.fromisoformat(o["sitting"]["date"])
        if not da <= giorno <= a:
            continue
        nostro = config.D27_VOTAZIONI.get(ident, (None,))[0] or f"camera_{giorno.year}_{o['sitting']['number']:04d}_{ident}"
        out.append({"votazione_id": nostro, "ramo": "camera", "data": giorno, "seduta": o["sitting"]["number"],
                    "tipo": o.get("sub_vote_type"), "descrizione": o.get("title"), "id_riscontro": ident,
                    "rilevata_da": "openpolis", "rilevata_il": oggi})
        if ident not in config.D27_VOTAZIONI:
            log.warning("camera: id Openpolis senza numero ufficiale e non censito: %s (%s)", ident, giorno)
    return out


def aggiorna_mancanti(con: duckdb.DuckDBPyConnection, ramo: str, da: date, a: date, righe: list[dict]) -> None:
    con.execute("DELETE FROM votazione_mancante_fonte WHERE ramo = ? AND data BETWEEN ? AND ?", [ramo, da, a])
    if righe:
        col = list(righe[0])
        con.executemany(f"INSERT INTO votazione_mancante_fonte ({', '.join(col)}) VALUES ({', '.join('?' * len(col))})",
                        [[r[c] for c in col] for r in righe])
    log.info("%s: %d votazioni assenti dalla fonte ufficiale (%s)", ramo, len(righe),
             dict(Counter(r["rilevata_da"] for r in righe)))


def registra_mancanti_senato(con: duckdb.DuckDBPyConnection) -> int:
    """D-28 per il Senato: righe fisse di config.VOTAZIONI_MANCANTI_SENATO (idempotente). Restano registrate
    finché la fonte non pubblica la votazione; i voti si caricano con `carica_d61` (D-61)."""
    righe = config.VOTAZIONI_MANCANTI_SENATO
    registrate = 0
    for r in righe:
        con.execute("DELETE FROM votazione_mancante_fonte WHERE ramo = 'senato' AND id_riscontro = ?", [r["id_riscontro"]])
        if _ufficiale_presente_senato(con, r["seduta"], r["votazione_id"]):
            continue  # il Senato ha pubblicato la seduta: non è più mancante
        registrate += 1
        con.execute("DELETE FROM votazione_mancante_fonte WHERE votazione_id = ?", [r["votazione_id"]])
        col = list(r)
        con.execute(f"INSERT INTO votazione_mancante_fonte ({', '.join(col)}) VALUES ({', '.join('?' * len(col))})",
                    [r[c] for c in col])
    return registrate


def _inserisci_o_aggiorna(con: duckdb.DuckDBPyConnection, votazione: dict) -> None:
    """Inserisce la votazione; se c'è già (riferita da classificazione, metriche ecc.) ne aggiorna oggetto e note."""
    if con.execute("SELECT 1 FROM votazione WHERE id = ? AND fonte_id = 'openpolis'", [votazione["id"]]).fetchone():
        con.execute("UPDATE votazione SET oggetto = ?, note = ? WHERE id = ?",
                    [votazione["oggetto"], votazione["note"], votazione["id"]])
        return
    con.execute(f"INSERT INTO votazione ({', '.join(tv.COLONNE_VOTAZIONE)}) "
                f"VALUES ({', '.join('?' * len(tv.COLONNE_VOTAZIONE))})",
                [votazione.get(c) for c in tv.COLONNE_VOTAZIONE])


def _togli_votazione_openpolis(con: duckdb.DuckDBPyConnection, nostro: str) -> None:
    con.execute("DELETE FROM votazione WHERE id = ? AND fonte_id = 'openpolis'", [nostro])


def _togli_openpolis_se_diversa(con: duckdb.DuckDBPyConnection, nostro: str, ufficiale: str) -> None:
    """La fonte ufficiale pubblica la votazione: via voti e record Openpolis di `nostro`, mai i dati dell'ufficiale."""
    if ufficiale != nostro:
        con.execute("DELETE FROM voto WHERE votazione_id = ?", [nostro])
        con.execute("DELETE FROM conteggio_fonte WHERE votazione_id = ?", [nostro])
        # D-173 (29/11/2026): pubblicata con un altro id (C.705 → camera_2022_0029_150), non è più assente dalla fonte
        con.execute("DELETE FROM votazione_mancante_fonte WHERE votazione_id = ?", [nostro])
    _togli_votazione_openpolis(con, nostro)


def oggetto_da_atto(con: duckdb.DuckDBPyConnection, nostro: str, tipo: str) -> str:
    """Oggetto delle votazioni con voti Openpolis: tipo della votazione + titolo ufficiale dell'atto (tabella `atto`);
    se l'atto non è caricato, solo tipo e numero dell'atto. Nessun testo di Openpolis."""
    atto_id, numero = config.ATTO_VOTAZIONI_OPENPOLIS[nostro]
    etichetta = config.ETICHETTA_TIPO_OPENPOLIS.get(tipo, "Votazione")
    r = con.execute("SELECT titolo FROM atto WHERE id = ?", [atto_id]).fetchone()
    return f"{etichetta} – {r[0]}" if r and r[0] else f"{etichetta} – {numero}"


# ---------- D-27 -----------------------------------------------------------

def _ufficiale_presente(con: duckdb.DuckDBPyConnection, id_openpolis: str, dettaglio: dict) -> str | None:
    """Id della votazione ufficiale corrispondente, se la Camera l'ha pubblicata."""
    m = re.fullmatch(r"vs19_(\d+)_(\d+)", id_openpolis)
    if m:
        r = con.execute("SELECT v.id FROM votazione v JOIN seduta s ON s.id = v.seduta_id WHERE v.ramo = 'camera' "
                        "AND v.fonte_id = 'camera_sparql' AND s.numero = ? AND v.numero = ?",
                        [int(m.group(1)), int(m.group(2))]).fetchone()
        return r[0] if r else None
    # fiducia senza id ufficiale: stessa seduta, flag di fiducia, stesso atto
    atti = [b["identifier"].split(".")[-1] for b in dettaglio.get("bills") or [] if b.get("identifier", "").startswith("C.")]
    for vid, atti_fonte in con.execute(
            "SELECT v.id, v.atti_fonte FROM votazione v JOIN seduta s ON s.id = v.seduta_id WHERE v.ramo = 'camera' "
            "AND v.fonte_id = 'camera_sparql' AND s.numero = ? AND v.fiducia_fonte", [dettaglio["sitting"]["number"]]).fetchall():
        if any(str(u).endswith(f"ac19_{n}") for u in atti_fonte or [] for n in atti):
            return vid
    return None


def carica_d27(con: duckdb.DuckDBPyConnection, refresh: bool = False) -> dict[str, str]:
    """Carica le votazioni di D-27 con i voti Openpolis. Restituisce id -> esito."""
    membri = {m["slug"]: m for m in openpolis_client.membri("camera", refresh)}
    persone = tv.persone_per_uri(con, "camera")
    esiti: dict[str, str] = {}
    for id_op, (nostro, resoconto, url_resoconto) in config.D27_VOTAZIONI.items():
        d = openpolis_client.votazione(id_op, refresh)
        ufficiale = _ufficiale_presente(con, id_op, d)
        if ufficiale:
            # NOTTE-DOM (16/11/2026): la votazione ufficiale può avere lo stesso id (vs19_376_006 → camera_2024_0376_006):
            # i suoi voti, appena caricati da carica_periodo, non si toccano; si toglie solo il record Openpolis
            _togli_openpolis_se_diversa(con, nostro, ufficiale)
            esiti[nostro] = f"pubblicata dalla Camera come {ufficiale}: voti Openpolis non caricati"
            continue
        con.execute("DELETE FROM voto WHERE votazione_id = ?", [nostro])
        con.execute("DELETE FROM conteggio_fonte WHERE votazione_id = ?", [nostro])
        voti, abbinamento = [], {}
        for mv in d.get("members_votes") or []:
            slug = mv["membership"]["slug"]
            if mv["vote"] not in config.ESPRESSIONI_OPENPOLIS:
                raise tv.ValoreSconosciutoError(f"openpolis: voto {mv['vote']!r} non mappato ({id_op})")
            ocd = (membri.get(slug) or {}).get("ocd_identifier") or ""
            m = re.search(r"/p(\d+)$", ocd)
            uri = f"http://dati.camera.it/ocd/deputato.rdf/d{m.group(1)}_19" if m else None
            if uri in persone:
                abbinamento[slug] = persone[uri]
            voti.append((slug, config.ESPRESSIONI_OPENPOLIS[mv["vote"]]))
        dichiarati = (d.get("n_ayes"), d.get("n_nos"), d.get("n_abstained"))
        errori = verifica_openpolis.verifica_voti_openpolis(voti, abbinamento, dichiarati, resoconto)
        if errori:
            esiti[nostro] = "NON caricata: " + "; ".join(errori)
            log.warning("D-27 %s non caricata: %s", nostro, errori)
            continue
        giorno = date.fromisoformat(d["sitting"]["date"])
        seduta = d["sitting"]["number"]
        sid = tv.id_seduta("camera", seduta)
        con.execute("INSERT INTO seduta (id, ramo, numero, data, fonte_uri) VALUES (?, 'camera', ?, ?, ?) "
                    "ON CONFLICT (id) DO NOTHING", [sid, seduta, giorno, f"http://dati.camera.it/ocd/seduta.rdf/s19_{seduta}"])
        m = re.fullmatch(r"vs19_\d+_(\d+)", id_op)
        tipo = "fiducia" if d.get("is_confidence") else ("finale" if d.get("is_final") else "altro")
        votazione = {
            "id": nostro, "ramo": "camera", "seduta_id": sid, "data": giorno, "numero": int(m.group(1)) if m else None,
            "oggetto": oggetto_da_atto(con, nostro, tipo), "atti_fonte": None, "tipo": tipo,
            "tipo_fonte": d.get("sub_vote_type"), "finale_fonte": None, "fiducia_fonte": None, "modalita": "nominale",
            "esito": {"Approvata": "approvata", "Respinta": "respinta"}.get(d.get("outcome")),
            "presenti": d.get("n_present"), "votanti": d.get("n_voting"),
            "favorevoli": dichiarati[0], "contrari": dichiarati[1], "astenuti": dichiarati[2],
            "maggioranza": d.get("n_majority"), "fonte_id": "openpolis",
            "fonte_uri": url_resoconto or openpolis_client.url_votazione(id_op),
            "note": NOTA_D27 + f"; titolo Openpolis (solo interno): {d.get('original_title') or d.get('title')}"
                    + (f"; totali verificati sul resoconto stenografico; voti nominali: {openpolis_client.url_votazione(id_op)}"
                                if url_resoconto else ""),
        }
        _inserisci_o_aggiorna(con, votazione)
        # chi presiede l'Assemblea nel periodo della presidenza non ha voti nei dati ufficiali della Camera:
        # le sue righe Openpolis ("ABSE"/"PRES") non si caricano (verifica fatta sull'elenco completo)
        presidenza = {r[0] for r in con.execute(
            "SELECT persona_id FROM presidenza_assemblea WHERE ramo = 'camera' AND ? BETWEEN data_inizio "
            "AND coalesce(data_fine, DATE '9999-12-31')", [giorno]).fetchall()}
        tv.crea_staging(con)
        tv.aggiungi_staging(con, [(nostro, abbinamento[s], e, None, e == "presidente") for s, e in voti
                                  if abbinamento[s] not in presidenza])
        tv.staging_a_voto(con)
        c = Counter(e for _, e in voti)
        con.execute("INSERT INTO conteggio_fonte VALUES (?, ?, ?, ?, ?)",
                    [nostro, c["favorevole"], c["contrario"], c["astenuto"], votazione["fonte_uri"]])
        esiti[nostro] = (f"caricata con {len(voti) - sum(abbinamento[s_] in presidenza for s_, _ in voti)} voti Openpolis"
                         + (f" (escluso il Presidente della Camera: {sorted(presidenza)})" if presidenza else ""))
    for k, v in esiti.items():
        log.info("D-27 %s: %s", k, v)
    return esiti


NOTA_D27 = tv.NOTA_OPENPOLIS


# ---------- D-61 (Senato) --------------------------------------------------

def _ufficiale_presente_senato(con: duckdb.DuckDBPyConnection, seduta: int, nostro: str) -> str | None:
    """Votazioni ufficiali del Senato pubblicate per la stessa seduta (SPARQL): se ce ne sono, quelle sostituiscono Openpolis."""
    r = con.execute("SELECT v.id FROM votazione v JOIN seduta s ON s.id = v.seduta_id WHERE v.ramo = 'senato' "
                    "AND v.fonte_id = 'senato_sparql' AND s.numero = ? ORDER BY v.numero LIMIT 1", [seduta]).fetchone()
    return r[0] if r else None


def carica_d61(con: duckdb.DuckDBPyConnection, refresh: bool = False) -> dict[str, str]:
    """Carica le votazioni del Senato di D-61 con i voti Openpolis, dopo i controlli di D-27 (abbinamento al 100%,
    nessuna persona ripetuta, somma dei voti = totali del resoconto) più presenti/votanti/maggioranza proclamati.
    Solo le votazioni di `config.D61_VOTAZIONI`; D-62 applicata. Restituisce id -> esito."""
    membri = {m["slug"]: m for m in openpolis_client.membri("senato", refresh)}
    persone = tv.persone_per_uri(con, "senato")
    esiti: dict[str, str] = {}
    for id_op, cfg in config.D61_VOTAZIONI.items():
        nostro = cfg["id"]
        d = openpolis_client.votazione(id_op, refresh)
        seduta = d["sitting"]["number"]
        ufficiale = _ufficiale_presente_senato(con, seduta, nostro)
        if ufficiale:
            _togli_openpolis_se_diversa(con, nostro, ufficiale)
            esiti[nostro] = f"seduta {seduta} pubblicata dal Senato (votazione {ufficiale}): voti Openpolis non caricati"
            continue
        con.execute("DELETE FROM voto WHERE votazione_id = ?", [nostro])
        con.execute("DELETE FROM conteggio_fonte WHERE votazione_id = ?", [nostro])
        voti, abbinamento = [], {}
        for mv in d.get("members_votes") or []:
            slug = mv["membership"]["slug"]
            if mv["vote"] not in config.ESPRESSIONI_OPENPOLIS:
                raise tv.ValoreSconosciutoError(f"openpolis: voto {mv['vote']!r} non mappato ({id_op})")
            osr = (membri.get(slug) or {}).get("osr_identifier")
            if osr in persone:
                abbinamento[slug] = persone[osr]
            voti.append((slug, config.ESPRESSIONI_OPENPOLIS[mv["vote"]]))
        dichiarati = (d.get("n_ayes"), d.get("n_nos"), d.get("n_abstained"))
        errori = verifica_openpolis.verifica_voti_openpolis(voti, abbinamento, dichiarati, cfg["totali"])
        proclamati = (cfg["presenti"], cfg["votanti"], cfg["maggioranza"])
        if (d.get("n_present"), d.get("n_voting"), d.get("n_majority")) != proclamati:
            errori.append(f"presenti/votanti/maggioranza {(d.get('n_present'), d.get('n_voting'), d.get('n_majority'))} "
                          f"diversi dal resoconto {proclamati}")
        if errori:
            esiti[nostro] = "NON caricata: " + "; ".join(errori)
            log.warning("D-61 %s non caricata: %s", nostro, errori)
            continue
        giorno = date.fromisoformat(d["sitting"]["date"])
        sid = tv.id_seduta("senato", seduta)
        con.execute("INSERT INTO seduta (id, ramo, numero, data, fonte_uri) VALUES (?, 'senato', ?, ?, ?) "
                    "ON CONFLICT (id) DO NOTHING", [sid, seduta, giorno, cfg["seduta_uri"]])
        votazione = {
            "id": nostro, "ramo": "senato", "seduta_id": sid, "data": giorno, "numero": cfg["numero"],
            "oggetto": oggetto_da_atto(con, nostro, cfg["tipo"]), "atti_fonte": None, "tipo": cfg["tipo"],
            "tipo_fonte": None, "finale_fonte": None, "fiducia_fonte": None, "modalita": "nominale",
            "esito": {"Approvata": "approvata", "Respinta": "respinta"}.get(d.get("outcome")),
            "presenti": cfg["presenti"], "votanti": cfg["votanti"], "favorevoli": cfg["totali"][0],
            "contrari": cfg["totali"][1], "astenuti": cfg["totali"][2], "maggioranza": cfg["maggioranza"],
            "fonte_id": "openpolis", "fonte_uri": cfg["resoconto"],
            "note": NOTA_D61 + f"; titolo Openpolis (solo interno): {d.get('original_title') or d.get('title')}"
                    f"; totali verificati sul resoconto stenografico; voti nominali: "
                    f"{openpolis_client.url_votazione(id_op)}",
        }
        _inserisci_o_aggiorna(con, votazione)
        # D-50: il Presidente del Senato non riceve righe `assente`/`missione` (nessun voto ufficiale nel periodo)
        presidenza = {r[0] for r in con.execute(
            "SELECT persona_id FROM presidenza_assemblea WHERE ramo = 'senato' AND ? BETWEEN data_inizio "
            "AND coalesce(data_fine, DATE '9999-12-31')", [giorno]).fetchall()}
        tenuti = [(s, e) for s, e in voti if not (abbinamento[s] in presidenza and e in ("assente", "missione"))]
        tv.crea_staging(con)
        tv.aggiungi_staging(con, [(nostro, abbinamento[s], e, None, e == "presidente") for s, e in tenuti])
        tv.staging_a_voto(con)
        c = Counter(e for _, e in voti)
        con.execute("INSERT INTO conteggio_fonte VALUES (?, ?, ?, ?, ?)",
                    [nostro, c["favorevole"], c["contrario"], c["astenuto"], votazione["fonte_uri"]])
        tolte = tv.escludi_giorni_subentro(con, "voto")  # D-62
        esiti[nostro] = (f"caricata con {len(tenuti)} voti Openpolis"
                         + (f" (escluso il Presidente del Senato: {sorted(presidenza)})" if len(tenuti) < len(voti) else "")
                         + f"; D-62: {tolte} assenze non contate")
    for k, v in esiti.items():
        log.info("D-61 %s: %s", k, v)
    return esiti


NOTA_D61 = "Voti nominali da Openpolis (D-61): dato assente nei dati ufficiali del Senato"
