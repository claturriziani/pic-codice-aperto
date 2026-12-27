"""Normalizzazione e caricamento di sedute, votazioni e voti (T1.7 Camera, T1.8 Senato).

Regole (docs/DATA_NOTES.md, docs/09_DECISIONI.md):
- id: `<ramo>_<anno>_<seduta 4 cifre>_<numero 3 cifre>` per le votazioni, `<ramo>_s<seduta 4 cifre>`
  per le sedute; la fiducia D-27 senza id ufficiale ha un id nostro (config.D27_VOTAZIONI);
- espressioni da mappe esplicite in config.py: un valore sconosciuto ferma l'ETL;
- Camera: gruppo al voto dal voto stesso (rif_gruppoParlamentare), con il controllo di coerenza
  sulle adesioni in checks.py; Senato: gruppo dalle adesioni alla data; senza gruppo e dentro un
  periodo documentato (D-35): stato 'nessun_gruppo_registrato';
- Senato: in carica alla data e senza espressione = 'assente', salvo il Presidente del Senato nel periodo della
  presidenza (vista presidenza_assemblea, D-50): senza record nella fonte non ha righe, come alla Camera (D-47);
  nel giorno di inizio o di fine del mandato non si contano le votazioni prima della prima (o dopo l'ultima)
  espressione registrata in quel giorno, tutte se non ne ha (D-62);
  osr:presidente = 'presidente', salvo che abbia
  anche un voto espresso (D-48, come D-45 alla Camera): allora conta quel voto e resta presidente_turno;
- voti segreti: chi ha partecipato ha 'voto_segreto' (D-41, proposta);
- verifiche del numero legale del Senato: solo totali, senza voti individuali (config.TIPI_SENZA_VOTI);
- `conteggio_fonte`: F/C/A contati sui voti grezzi della fonte, prima della normalizzazione (D-23);
- votazioni con namespace `intra` (vs19_376_012): caricate come dati ufficiali, annotate in `note`.

Il caricamento di un periodo è idempotente: cancella e reinserisce votazioni, voti e conteggi
del ramo con data nel periodo.
"""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import date, datetime
from typing import Iterable, Iterator

import duckdb
import pandas as pd

import config
import extract_votazioni as ex

log = logging.getLogger("votazioni")

FONTE = {"camera": "camera_sparql", "senato": "senato_sparql"}
NOTA_INTRA = ("Pubblicata nello SPARQL con il namespace errato http://dati.intra.camera.it/ocd/ "
              "(tipo intra:votazione); caricata come dato ufficiale, voti individuali con il namespace corretto")
NOTA_OPENPOLIS = "Voti nominali da Openpolis (D-27): dato assente nei dati ufficiali della Camera"

COLONNE_VOTAZIONE = ["id", "ramo", "seduta_id", "data", "numero", "oggetto", "atti_fonte", "tipo", "tipo_fonte",
                     "finale_fonte", "fiducia_fonte", "modalita", "esito", "presenti", "votanti", "favorevoli",
                     "contrari", "astenuti", "maggioranza", "fonte_id", "fonte_uri", "note"]


VOTI_ESPRESSI = {"favorevole", "contrario", "astenuto"}


class ValoreSconosciutoError(ValueError):
    """Un valore della fonte non è nelle mappe esplicite di config.py."""


def id_votazione(ramo: str, anno: int, seduta: int, numero: int) -> str:
    return f"{ramo}_{anno}_{seduta:04d}_{numero:03d}"


def id_seduta(ramo: str, seduta: int) -> str:
    return f"{ramo}_s{seduta:04d}"


def _int(v: str | None) -> int | None:
    return int(float(v)) if v not in (None, "") else None


def _bool(v: str | None) -> bool | None:
    return None if v in (None, "") else v in ("1", "true", "True")


# ---------- Votazioni ------------------------------------------------------

def normalizza_votazioni_camera(raw: list[dict]) -> tuple[list[dict], list[dict], list[str]]:
    """Righe grezze (votazioni_camera + intra) -> (sedute, votazioni, avvisi)."""
    sedute: dict[str, dict] = {}
    out, avvisi = [], []
    for r in raw:
        seduta, numero = ex.numero_votazione_camera(r["votazione"])
        giorno = datetime.strptime(r["data"], "%Y%m%d").date()
        conflitti = {k: sorted(v) for k, v in (r.get("_conflitti") or {}).items()}
        if conflitti.keys() & {"segreta", "fiducia", "finale", "data", "seduta"}:
            raise ValoreSconosciutoError(f"camera: valori diversi per {sorted(conflitti)} in {r['votazione']}")
        # più dc:type sulla stessa votazione (es. "Altre" ed "Emendamento", sedute 385 e 388): nessuno
        # si sceglie; restano tutti in tipo_fonte e il tipo è 'altro' fino a T2.2 (D-43)
        tipi_fonte = conflitti.get("tipo") or [r.get("tipo")]
        for t in tipi_fonte:
            if t not in config.TIPI_CAMERA:
                raise ValoreSconosciutoError(f"camera: dc:type {t!r} non mappato ({r['votazione']})")
        tipo_fonte = " | ".join(tipi_fonte)
        fiducia = _bool(r.get("fiducia"))
        valori = {k: (None if k in conflitti else r.get(k)) for k in
                  ("presenti", "votanti", "favorevoli", "contrari", "astenuti", "maggioranza", "approvato")}
        if conflitti:
            avvisi.append(f"{r['votazione']}: più valori per {sorted(conflitti)} nella fonte: testi uniti, numeri NULL, tipo 'altro'")
        titolo = " | ".join(x.strip() for x in conflitti.get("titolo", [r.get("titolo") or ""]) if x.strip())
        descrizione = " | ".join(x.strip() for x in conflitti.get("descrizione", [r.get("descrizione") or ""]) if x.strip())
        oggetto = " – ".join(x for x in (titolo, descrizione) if x)
        if not oggetto:
            avvisi.append(f"{r['votazione']}: senza titolo né descrizione")
            oggetto = r["votazione"].rsplit("/", 1)[-1]  # l'identificativo ufficiale, non un testo inventato
        sid = id_seduta("camera", seduta)
        sedute.setdefault(sid, {"id": sid, "ramo": "camera", "numero": seduta, "data": giorno,
                                "fonte_uri": r.get("seduta") or f"http://dati.camera.it/ocd/seduta.rdf/s19_{seduta}"})
        out.append({
            "id": id_votazione("camera", giorno.year, seduta, numero), "ramo": "camera", "seduta_id": sid,
            "data": giorno, "numero": numero, "oggetto": oggetto,
            "atti_fonte": (r.get("atti") or []) + (r.get("aic") or []) or None,
            "tipo": "fiducia" if fiducia else (config.TIPI_CAMERA[tipo_fonte] if len(tipi_fonte) == 1 else "altro"),
            "tipo_fonte": tipo_fonte,
            "finale_fonte": _bool(r.get("finale")), "fiducia_fonte": fiducia,
            "modalita": "segreta" if _bool(r.get("segreta")) else "nominale",
            "esito": config.ESITI.get(valori["approvato"]) if valori["approvato"] is not None else None,
            **{k: _int(valori[k]) for k in ("presenti", "votanti", "favorevoli", "contrari", "astenuti", "maggioranza")},
            "fonte_id": FONTE["camera"], "fonte_uri": r["votazione"],
            "note": NOTA_INTRA if r.get("namespace_intra") or r.get("intra_anche") else None,
        })
    return list(sedute.values()), out, avvisi


def normalizza_votazioni_senato(raw: list[dict]) -> tuple[list[dict], list[dict], list[str]]:
    sedute: dict[str, dict] = {}
    out, avvisi = [], []
    for r in raw:
        seduta, numero = ex.numero_votazione_senato(r["votazione"])
        giorno = date.fromisoformat(r["data"][:10])
        tipo_fonte = r.get("tipoVotazione")
        if tipo_fonte not in config.TIPI_VOTAZIONE_SENATO:
            raise ValoreSconosciutoError(f"senato: osr:tipoVotazione {tipo_fonte!r} non mappato ({r['votazione']})")
        modalita, tipo = config.TIPI_VOTAZIONE_SENATO[tipo_fonte]
        esito = r.get("esito") or None
        if esito is not None and esito not in config.ESITI:
            raise ValoreSconosciutoError(f"senato: osr:esito {esito!r} non mappato ({r['votazione']})")
        conflitti = dict(r.get("_conflitti") or {})
        if conflitti:
            avvisi.append(f"{r['votazione']}: valori diversi per {sorted(conflitti)} nella fonte, lasciati NULL")
        if _int(r.get("numeroSeduta")) not in (None, seduta):
            avvisi.append(f"{r['votazione']}: numero di seduta {r.get('numeroSeduta')} diverso dall'URI ({seduta})")
        sid = id_seduta("senato", seduta)
        sedute.setdefault(sid, {"id": sid, "ramo": "senato", "numero": seduta, "data": giorno, "fonte_uri": r["seduta"]})
        out.append({
            "id": id_votazione("senato", giorno.year, seduta, numero), "ramo": "senato", "seduta_id": sid,
            "data": giorno, "numero": numero, "oggetto": (r.get("label") or "").strip() or r["votazione"].rsplit("/", 1)[-1],
            "atti_fonte": None, "tipo": tipo, "tipo_fonte": tipo_fonte, "finale_fonte": None, "fiducia_fonte": None,
            "modalita": modalita, "esito": config.ESITI.get(esito) if esito else None,
            **{k: (None if k in conflitti else _int(r.get(k)))
               for k in ("presenti", "votanti", "favorevoli", "contrari", "astenuti", "maggioranza")},
            "fonte_id": FONTE["senato"], "fonte_uri": r["votazione"], "note": None,
            # campi di servizio per i voti (non vanno in tabella)
            "_uri": r["votazione"], "_presidenti": r.get("presidenti") or [], "_votanti_segreta": r.get("votanti_segreta") or [],
        })
    return list(sedute.values()), out, avvisi


# ---------- Voti -----------------------------------------------------------

def espressione_camera(coppie: set[tuple[str, str | None]]) -> tuple[str, bool]:
    """(espressione, presidente di turno) dalle coppie (dc:type, dc:description) di un deputato in una votazione.

    D-45: se il presidente di turno ha anche un voto espresso (Favorevole, Contrario, Astensione) conta
    quel voto, come nei totali ufficiali; altrimenti l'espressione è 'presidente'. In entrambi i casi
    resta l'informazione che presiedeva (secondo valore). Senza presidenza la coppia deve essere una sola e nota.
    """
    presidente = any(nota == config.NOTA_PRESIDENTE_CAMERA for _, nota in coppie)
    if presidente:
        espressi = {tipo for tipo, _ in coppie if tipo in config.CONTEGGIO_FONTE_CAMERA}
        if len(espressi) > 1:
            raise ValoreSconosciutoError(f"camera: presidente di turno con più voti espressi: {sorted(coppie, key=str)}")
        if espressi:
            return config.ESPRESSIONI_CAMERA[(espressi.pop(), None)], True
        return "presidente", True
    if len(coppie) != 1:
        raise ValoreSconosciutoError(f"camera: espressioni multiple per lo stesso voto: {sorted(coppie, key=str)}")
    (coppia,) = coppie
    if coppia not in config.ESPRESSIONI_CAMERA:
        raise ValoreSconosciutoError(f"camera: espressione {coppia!r} non mappata")
    return config.ESPRESSIONI_CAMERA[coppia], False


def voti_camera(righe: Iterable[dict], id_per_uri: dict[str, str], persone: dict[str, str],
                non_attribuiti: list[tuple] | None = None) -> tuple[list[tuple], dict[str, Counter]]:
    """Righe grezze di un blocco -> (tuple (votazione_id, persona_id, espressione, gruppo_fonte_id,
    presidente_turno), conteggi di fonte).

    `id_per_uri`: URI votazione -> id; `persone`: URI deputato -> persona.id. Un voto il cui deputato non
    è nell'anagrafica non si attribuisce a nessuno: va in `non_attribuiti` (tabella voto_non_attribuito,
    controllata da checks.py) e resta contato in conteggio_fonte, che descrive la fonte com'è.
    """
    per_voto: dict[tuple[str, str], dict] = {}
    conteggi: dict[str, Counter] = defaultdict(Counter)
    visti: set[tuple] = set()
    for r in righe:
        chiave = (r["votazione"], r["deputato"])
        v = per_voto.setdefault(chiave, {"coppie": set(), "gruppi": set()})
        v["coppie"].add((r["espressione"], r.get("nota")))
        if r.get("gruppo"):
            v["gruppi"].add(r["gruppo"])
        grezzo = (r["votazione"], r["deputato"], r["espressione"])
        if r["espressione"] in config.CONTEGGIO_FONTE_CAMERA and grezzo not in visti:
            visti.add(grezzo)
            conteggi[id_per_uri[r["votazione"]]][config.CONTEGGIO_FONTE_CAMERA[r["espressione"]]] += 1
    out = []
    for (uri_v, uri_d), v in per_voto.items():
        if uri_d not in persone:
            if non_attribuiti is None:
                raise ValoreSconosciutoError(f"camera: deputato {uri_d} assente dall'anagrafica ({uri_v})")
            gruppo = next(iter(v["gruppi"]), None)
            for tipo, nota in sorted(v["coppie"], key=str):
                non_attribuiti.append((id_per_uri[uri_v], uri_d, tipo, nota,
                                       f"camera_{gruppo.rsplit('/', 1)[-1]}" if gruppo else None))
            continue
        if len(v["gruppi"]) > 1:
            raise ValoreSconosciutoError(f"camera: più gruppi sullo stesso voto {uri_v} {uri_d}: {sorted(v['gruppi'])}")
        gruppo = next(iter(v["gruppi"]), None)
        espressione, presidente = espressione_camera(v["coppie"])
        out.append((id_per_uri[uri_v], persone[uri_d], espressione,
                    f"camera_{gruppo.rsplit('/', 1)[-1]}" if gruppo else None, presidente))
    return out, conteggi


def voti_senato(righe: Iterable[dict], votazioni: dict[str, dict], persone: dict[str, str],
                in_carica: dict[date, set[str]]) -> tuple[list[tuple], dict[str, Counter], list[str]]:
    """Espressioni grezze di un blocco -> (voti, conteggi di fonte, avvisi). Una riga per senatore in carica.

    `votazioni`: URI -> votazione normalizzata (con _presidenti/_votanti_segreta); `in_carica`: data ->
    persone in carica. Chi ha un'espressione ma non risulta in carica viene caricato lo stesso (dato di
    fonte) e il controllo sui membri lo segnala.
    """
    espr: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    conteggi: dict[str, Counter] = defaultdict(Counter)
    visti: set[tuple] = set()
    for r in righe:
        if r["espressione"] not in config.ESPRESSIONI_SENATO:
            raise ValoreSconosciutoError(f"senato: espressione {r['espressione']!r} non mappata")
        if r["senatore"] not in persone:
            raise ValoreSconosciutoError(f"senato: senatore {r['senatore']} assente dall'anagrafica ({r['votazione']})")
        pid = persone[r["senatore"]]
        grezzo = (r["votazione"], pid, r["espressione"])
        if r["espressione"] in config.CONTEGGIO_FONTE_SENATO and grezzo not in visti:
            conteggi[votazioni[r["votazione"]]["id"]][config.CONTEGGIO_FONTE_SENATO[r["espressione"]]] += 1
        visti.add(grezzo)
        espr[r["votazione"]][pid].add(config.ESPRESSIONI_SENATO[r["espressione"]])
    out, avvisi = [], []
    for uri, v in votazioni.items():
        if uri not in espr and v["modalita"] != "segreta":
            continue  # votazione fuori da questo blocco
        presidenti = {persone[p] for p in v["_presidenti"] if p in persone}
        votanti = {persone[p] for p in v["_votanti_segreta"] if p in persone}
        per_persona = espr.get(uri, {})
        tutti = in_carica.get(v["data"], set()) | per_persona.keys() | presidenti | votanti
        for pid in sorted(tutti):
            espressi = per_persona.get(pid, set()) & VOTI_ESPRESSI
            if pid in presidenti:
                # D-48 (come D-45 alla Camera): chi presiede e ha anche un voto espresso conta con quel voto
                if len(espressi) > 1:
                    raise ValoreSconosciutoError(f"senato: presidente con più voti espressi in {uri}: {sorted(espressi)}")
                e = next(iter(espressi)) if espressi else "presidente"
            elif len(per_persona.get(pid, ())) > 1:
                raise ValoreSconosciutoError(f"senato: espressioni multiple per {pid} in {uri}: {sorted(per_persona[pid])}")
            elif pid in per_persona:
                e = next(iter(per_persona[pid]))
            elif pid in votanti:
                e = "voto_segreto"
            else:
                e = "assente"
            out.append((v["id"], pid, e, None, pid in presidenti))
    return out, conteggi, avvisi


# ---------- Caricamento ----------------------------------------------------

def _righe(con: duckdb.DuckDBPyConnection, sql: str, params: list | None = None) -> list[dict]:
    cur = con.execute(sql, params or [])
    nomi = [d[0] for d in cur.description]
    return [dict(zip(nomi, r)) for r in cur.fetchall()]


def persone_per_uri(con: duckdb.DuckDBPyConnection, ramo: str) -> dict[str, str]:
    col = f"uri_{ramo}"
    return {r[col]: r["id"] for r in _righe(con, f"SELECT id, {col} FROM persona WHERE {col} IS NOT NULL")}


def in_carica_per_data(con: duckdb.DuckDBPyConnection, ramo: str, giorni: Iterable[date]) -> dict[date, set[str]]:
    """Parlamentari da cui ci si attende un voto: in carica alla data, escluso il Presidente di Assemblea nel
    periodo della presidenza (D-47, D-50), che nei dati ufficiali non ha voti espressi."""
    def dentro(r: dict, g: date) -> bool:
        return r["data_inizio"] <= g and (r["data_fine"] is None or g <= r["data_fine"])

    mandati = _righe(con, "SELECT persona_id, data_inizio, data_fine FROM mandato WHERE ramo = ?", [ramo])
    presidenze = _righe(con, "SELECT persona_id, data_inizio, data_fine FROM presidenza_assemblea WHERE ramo = ?", [ramo])
    return {g: {m["persona_id"] for m in mandati if dentro(m, g)} - {p["persona_id"] for p in presidenze if dentro(p, g)}
            for g in set(giorni)}


def sql_non_contate_subentro(voti: str) -> str:
    """D-62 (Senato): coppie (votazione_id, persona_id) non contate nel giorno di inizio o di fine del mandato.

    Ordine ufficiale delle votazioni del giorno: numero della seduta, poi numero della votazione. Giorno di
    inizio: non contano le votazioni che precedono la prima espressione registrata del senatore in quel
    giorno; giorno di fine: quelle che seguono l'ultima; senza espressioni in quel giorno: nessuna. Le
    espressioni registrate sono le righe di `voti` diverse da 'assente' (che al Senato è ricavata).
    """
    return f"""
        WITH ordine AS (
            SELECT z.id, z.data, s.numero * 100000 + z.numero AS pos
            FROM votazione z JOIN seduta s ON s.id = z.seduta_id WHERE z.ramo = 'senato'
        ),
        estremi AS (
            SELECT persona_id, data_inizio AS giorno, 'inizio' AS lato FROM mandato WHERE ramo = 'senato'
            UNION ALL
            SELECT persona_id, data_fine, 'fine' FROM mandato WHERE ramo = 'senato' AND data_fine IS NOT NULL
        ),
        espresse AS (
            SELECT v.persona_id, o.data, min(o.pos) AS prima, max(o.pos) AS ultima
            FROM {voti} v JOIN ordine o ON o.id = v.votazione_id
            WHERE v.espressione <> 'assente'
            GROUP BY 1, 2
        )
        SELECT DISTINCT o.id AS votazione_id, e.persona_id
        FROM estremi e JOIN ordine o ON o.data = e.giorno
        LEFT JOIN espresse x ON x.persona_id = e.persona_id AND x.data = e.giorno
        WHERE x.prima IS NULL
           OR (e.lato = 'inizio' AND o.pos < x.prima)
           OR (e.lato = 'fine' AND o.pos > x.ultima)
    """


def escludi_giorni_subentro(con: duckdb.DuckDBPyConnection, tabella: str = "voto_stg") -> int:
    """D-62: toglie le righe 'assente' ricavate per le votazioni non contate (né presenza né assenza).

    Nel caricamento agisce sullo staging; con `tabella="voto"` applica la regola ai voti già caricati
    (stesso risultato di un ricaricamento, senza toccare le tabelle che dipendono dalle votazioni)."""
    n = con.execute(f"""
        DELETE FROM {tabella} WHERE espressione = 'assente'
          AND (votazione_id, persona_id) IN (SELECT votazione_id, persona_id FROM ({sql_non_contate_subentro(tabella)}))
        RETURNING 1""").fetchall()
    return len(n)


def cancella_periodo(con: duckdb.DuckDBPyConnection, ramo: str, da: date, a: date) -> None:
    """Toglie votazioni, voti e conteggi del ramo con data in [da, a] (transazioni separate: D-18). Toglie anche le
    posizioni di gruppo e partito delle stesse votazioni (chiave esterna verso `votazione`): sono derivate e lo step
    `metriche` le ricalcola. Senza, ricaricare un periodo dopo le metriche (procedura notturna, D-131) fallisce."""
    sel = "SELECT id FROM votazione WHERE ramo = ? AND data BETWEEN ? AND ?"
    for sql in (f"DELETE FROM voto WHERE votazione_id IN ({sel})",
                f"DELETE FROM voto_non_attribuito WHERE votazione_id IN ({sel})",
                f"DELETE FROM conteggio_fonte WHERE votazione_id IN ({sel})",
                f"DELETE FROM posizione_gruppo WHERE votazione_id IN ({sel})",
                f"DELETE FROM posizione_partito WHERE votazione_id IN ({sel})"):
        con.execute(sql, [ramo, da, a])
    con.execute("DELETE FROM votazione WHERE ramo = ? AND data BETWEEN ? AND ?", [ramo, da, a])
    con.execute("DELETE FROM seduta s WHERE ramo = ? AND NOT EXISTS (SELECT 1 FROM votazione v WHERE v.seduta_id = s.id)",
                [ramo])


def inserisci_votazioni(con: duckdb.DuckDBPyConnection, sedute: list[dict], votazioni: list[dict]) -> None:
    if not votazioni:
        return
    con.executemany(
        "INSERT INTO seduta (id, ramo, numero, data, fonte_uri) VALUES (?, ?, ?, ?, ?) ON CONFLICT (id) DO NOTHING",
        [[s["id"], s["ramo"], s["numero"], s["data"], s["fonte_uri"]] for s in sedute])
    con.executemany(
        f"INSERT INTO votazione ({', '.join(COLONNE_VOTAZIONE)}) VALUES ({', '.join('?' * len(COLONNE_VOTAZIONE))})",
        [[v.get(c) for c in COLONNE_VOTAZIONE] for v in votazioni])


def crea_staging(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("CREATE OR REPLACE TEMP TABLE voto_stg (votazione_id TEXT, persona_id TEXT, espressione TEXT, "
                "gruppo_fonte_id TEXT, presidente_turno BOOLEAN)")


def aggiungi_staging(con: duckdb.DuckDBPyConnection, voti: list[tuple]) -> None:
    if voti:
        df = pd.DataFrame(voti, columns=["votazione_id", "persona_id", "espressione", "gruppo_fonte_id", "presidente_turno"])
        con.execute("INSERT INTO voto_stg SELECT * FROM df")


def staging_a_voto(con: duckdb.DuckDBPyConnection) -> int:
    """Dallo staging a `voto`. Gruppo: quello scritto sul voto (Camera) se è un gruppo dell'anagrafica
    ufficiale, altrimenti l'adesione alla data (D-42: es. gr4153 "NM-M", non descritto nella fonte);
    il valore pubblicato resta in `gruppo_fonte_id` e checks.controllo_gruppo_voto_adesioni confronta
    i due. Senza gruppo lo stato è 'nessun_gruppo_registrato' (ammesso solo nei periodi documentati)."""
    sconosciuti = con.execute(
        "SELECT gruppo_fonte_id, count(*) FROM voto_stg WHERE gruppo_fonte_id IS NOT NULL "
        "AND gruppo_fonte_id NOT IN (SELECT id FROM gruppo) GROUP BY 1").fetchall()
    for g, n in sconosciuti:
        log.warning("gruppo sul voto %s assente dall'anagrafica dei gruppi (%d voti): vale l'adesione alla data (D-42)", g, n)
    con.execute(
        """
        INSERT INTO voto (votazione_id, persona_id, espressione, gruppo_id, gruppo_fonte_id, presidente_turno, stato_gruppo)
        WITH ade AS (
            SELECT s.votazione_id, s.persona_id, a.gruppo_id
            FROM voto_stg s
            JOIN votazione z ON z.id = s.votazione_id
            JOIN adesione_gruppo a ON a.persona_id = s.persona_id
                 AND z.data BETWEEN a.data_inizio AND coalesce(a.data_fine, DATE '9999-12-31')
            JOIN gruppo g ON g.id = a.gruppo_id AND g.ramo = z.ramo
            QUALIFY row_number() OVER (PARTITION BY s.votazione_id, s.persona_id ORDER BY a.data_inizio DESC) = 1
        ),
        base AS (
            SELECT s.*, coalesce(gf.id, ade.gruppo_id) AS gruppo_id
            FROM voto_stg s
            LEFT JOIN gruppo gf ON gf.id = s.gruppo_fonte_id
            LEFT JOIN ade USING (votazione_id, persona_id)
        )
        SELECT votazione_id, persona_id, espressione, gruppo_id, gruppo_fonte_id, presidente_turno,
               CASE WHEN gruppo_id IS NULL THEN 'nessun_gruppo_registrato' ELSE 'registrato' END
        FROM base
        """
    )
    n = con.execute("SELECT count(*) FROM voto_stg").fetchone()[0]
    con.execute("DROP TABLE voto_stg")
    return n


def inserisci_conteggi(con: duckdb.DuckDBPyConnection, conteggi: dict[str, Counter], uri: dict[str, str],
                       votazioni_con_voti: set[str]) -> None:
    """conteggio_fonte per ogni votazione con voti individuali caricati (0 se la fonte non ne pubblica di quel tipo)."""
    righe = [[vid, conteggi.get(vid, Counter())["favorevoli"], conteggi.get(vid, Counter())["contrari"],
              conteggi.get(vid, Counter())["astenuti"], uri[vid]] for vid in sorted(votazioni_con_voti)]
    if righe:
        con.executemany("INSERT INTO conteggio_fonte (votazione_id, favorevoli, contrari, astenuti, fonte_uri) "
                        "VALUES (?, ?, ?, ?, ?)", righe)


def controlla_duplicati(ramo: str, votazioni: list[dict], primi: int = 20) -> None:
    """Ferma il caricamento se due righe hanno la stessa URI o lo stesso id, elencando i casi (NOTTE-DOM)."""
    per_uri = Counter(v["fonte_uri"] for v in votazioni)
    uri_ripetute = sorted(u for u, n in per_uri.items() if n > 1)
    uri_per_id: dict[str, set[str]] = defaultdict(set)
    for v in votazioni:
        uri_per_id[v["id"]].add(v["fonte_uri"])
    id_ripetuti = sorted(i for i, u in uri_per_id.items() if len(u) > 1)
    if not uri_ripetute and not id_ripetuti:
        return
    parti = []
    if uri_ripetute:
        parti.append(f"{len(uri_ripetute)} URI ripetute ("
                     + ", ".join(f"{u} ×{per_uri[u]}" for u in uri_ripetute[:primi])
                     + (", …" if len(uri_ripetute) > primi else "") + ")")
    if id_ripetuti:
        parti.append(f"{len(id_ripetuti)} id con più URI ("
                     + "; ".join(f"{i}: {', '.join(sorted(uri_per_id[i]))}" for i in id_ripetuti[:primi])
                     + ("; …" if len(id_ripetuti) > primi else "") + ")")
    raise ValueError(f"{ramo}: id di votazione duplicati: " + " · ".join(parti))


def carica_periodo(con: duckdb.DuckDBPyConnection, ramo: str, da: date, a: date, raw_votazioni: list[dict],
                   blocchi: Iterator[list[dict]]) -> dict[str, int]:
    """Carica votazioni e voti di un ramo con data in [da, a]. I blocchi di voti arrivano uno alla volta."""
    if ramo == "camera":
        sedute, votazioni, avvisi = normalizza_votazioni_camera(raw_votazioni)
    else:
        sedute, votazioni, avvisi = normalizza_votazioni_senato(raw_votazioni)
    for a_ in avvisi:
        log.warning(a_)
    controlla_duplicati(ramo, votazioni)
    persone = persone_per_uri(con, ramo)
    id_per_uri = {v["fonte_uri"]: v["id"] for v in votazioni}
    per_uri = {v["fonte_uri"]: v for v in votazioni}
    in_carica = in_carica_per_data(con, ramo, {v["data"] for v in votazioni}) if ramo == "senato" else {}
    senza_voti = {v["fonte_uri"] for v in votazioni if v["tipo"] in config.TIPI_SENZA_VOTI}

    cancella_periodo(con, ramo, da, a)
    con.execute("BEGIN TRANSACTION")
    try:
        inserisci_votazioni(con, sedute, votazioni)
        crea_staging(con)
        conteggi: dict[str, Counter] = defaultdict(Counter)
        con_voti: set[str] = set()
        buffer: list[tuple] = []
        non_attribuiti: list[tuple] = []
        for righe in blocchi:
            righe = [r for r in righe if r["votazione"] not in senza_voti]
            if ramo == "camera":
                voti, cont = voti_camera(righe, id_per_uri, persone, non_attribuiti)
            else:
                uri_blocco = {r["votazione"] for r in righe}
                voti, cont, avv = voti_senato(righe, {u: per_uri[u] for u in uri_blocco}, persone, in_carica)
            for vid, c in cont.items():
                conteggi[vid].update(c)
            con_voti.update(t[0] for t in voti)
            buffer.extend(voti)
            if len(buffer) > 500_000:
                aggiungi_staging(con, buffer)
                buffer = []
        if ramo == "senato":
            # segrete senza espressioni nei blocchi (nessuno in missione né non votante): solo votanti e assenti
            restanti = {u: v for u, v in per_uri.items() if v["modalita"] == "segreta" and v["id"] not in con_voti}
            if restanti:
                voti, _, _ = voti_senato([], restanti, persone, in_carica)
                con_voti.update(t[0] for t in voti)
                buffer.extend(voti)
        aggiungi_staging(con, buffer)
        if ramo == "senato":
            n_subentro = escludi_giorni_subentro(con)
            if n_subentro:
                log.info("senato: %d assenze ricavate non contate nei giorni di inizio o fine del mandato (D-62)",
                         n_subentro)
        n_voti = staging_a_voto(con)
        if non_attribuiti:
            con.executemany("INSERT INTO voto_non_attribuito VALUES (?, ?, ?, ?, ?)", non_attribuiti)
            log.warning("%s: %d voti non attribuibili a un parlamentare dell'anagrafica (voto_non_attribuito): %s",
                        ramo, len(non_attribuiti), sorted({t[1] for t in non_attribuiti})[:10])
        # conteggio di fonte anche per le votazioni nominali senza alcun voto individuale pubblicato
        # (es. seduta 385 n. 1-3): la fonte pubblica 0 voti, e il confronto D-23 lo dice
        nominali = {v["id"] for v in votazioni if v["modalita"] != "segreta" and v["tipo"] not in config.TIPI_SENZA_VOTI}
        inserisci_conteggi(con, conteggi, {v["id"]: v["fonte_uri"] for v in votazioni}, con_voti | nominali)
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    senza = [v["id"] for v in votazioni if v["id"] not in con_voti and v["tipo"] not in config.TIPI_SENZA_VOTI]
    if senza:
        log.warning("%s: %d votazioni senza voti individuali nella fonte: %s", ramo, len(senza), senza[:20])
    log.info("%s %s..%s: %d sedute, %d votazioni, %d voti", ramo, da, a, len(sedute), len(votazioni), n_voti)
    return {"sedute": len(sedute), "votazioni": len(votazioni), "voti": n_voti, "senza_voti": len(senza)}
