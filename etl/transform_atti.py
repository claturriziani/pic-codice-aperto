"""Normalizzazione e caricamento degli atti (T2.1): `atto`, `firma_atto`, `atto_commissione`, `votazione_atto`.

Regole (DATA_NOTES, "T2.1"):
- atti della Camera = progetti di legge di `atti.rq` (cache del 25/10/2026); atti del Senato = fasi con
  `osr:ramo` "S" di `ddl.rq`. Le fasi "C." pubblicate dal Senato non diventano atti: servono alla navetta,
  al tipo (natura) e alla legge delle letture della Camera;
- navetta (`atto_collegato_id`) solo da `osr:idDdl`, con cui il Senato raggruppa tutte le letture di un
  provvedimento; la fase "C.<n>" del Senato corrisponde all'atto Camera con numero <n>. Un abbinamento che
  richiede di ignorare maiuscole/minuscole è marcato in `nota_collegamento`;
- votazione -> atto solo dai riferimenti ufficiali (Camera `atti_fonte`, Senato `osr:relativoA`), in
  `votazione_atto`; mai per somiglianza del testo.
"""

from __future__ import annotations

import html
import logging
import re
from collections import defaultdict
from datetime import date, datetime

import duckdb

import config

log = logging.getLogger("transform_atti")

FONTE = {"camera": "camera_sparql", "senato": "senato_sparql"}
URI_ATTO_CAMERA = re.compile(r"/attocamera\.rdf/ac19_([^/]+)$")
URI_DDL_SENATO = re.compile(r"/ddl/(\d+)$")
NODO_ANONIMO = "nodeID://"
NORMATTIVA = "https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:{tipo}:{data};{numero}"

COLONNE_ATTO = ["id", "ramo", "tipo", "numero", "titolo", "data_presentazione", "iniziativa", "stato",
                "atto_collegato_id", "legge_numero", "url_normattiva", "descrittori", "fonte_id", "fonte_uri",
                "natura_fonte", "iniziativa_fonte", "legge_data", "id_ddl_senato", "nota_collegamento", "tipo_fonte_uri"]


class ValoreNonMappatoError(ValueError):
    """Un valore della fonte non è nelle mappe di config: si aggiunge alla mappa, non si indovina."""


def id_atto_camera(uri: str) -> str | None:
    m = URI_ATTO_CAMERA.search(uri)
    return f"camera_ac_{m.group(1)}" if m else None


def id_atto_senato(uri: str) -> str | None:
    m = URI_DDL_SENATO.search(uri)
    return f"senato_ddl_{m.group(1)}" if m else None


def pulisci_titolo(t: str) -> str:
    """Titolo come pubblicato, senza entità HTML (anche doppie: `&lt;em&gt;`), tag e spazi in eccesso."""
    t = html.unescape(html.unescape(t))
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _data(s: str | None) -> date | None:
    if not s:
        return None
    return datetime.strptime(s, "%Y%m%d").date() if re.fullmatch(r"\d{8}", s) else date.fromisoformat(s[:10])


def _mappa(mappa: dict, valore: str, cosa: str):
    if valore not in mappa:
        raise ValoreNonMappatoError(f"{cosa} non mappato: {valore!r}")
    return mappa[valore]


def url_normattiva(numero: str | None, data_legge: date | None, tipo: str) -> str | None:
    if not numero or not data_legge:
        return None
    urn_tipo = "legge.costituzionale" if tipo == "ddl_costituzionale" else "legge"
    return NORMATTIVA.format(tipo=urn_tipo, data=data_legge.isoformat(), numero=numero)


def _unico(righe: list[dict], chiave: str, campo: str, conflitti: list) -> str | None:
    valori = {r[campo] for r in righe if r.get(campo)}
    if len(valori) > 1:
        conflitti.append((righe[0][chiave], campo, sorted(valori)))
        return None
    return next(iter(valori), None)


# ---------- Fasi del Senato e navetta ---------------------------------------

def fasi_senato(ddl: list[dict]) -> dict[str, dict]:
    """Una riga per fase (URI del ddl), con le date convertite."""
    out = {}
    for r in ddl:
        out[r["ddl"]] = {**r, "data": _data(r.get("dataPresentazione")), "legge_data": _data(r.get("dataLegge"))}
    return out


def id_per_numero_camera(atti_raw: list[dict]) -> dict[str, str]:
    """Numero dell'atto Camera (dc:identifier, es. "536-891-910-B" per i testi unificati) -> id dell'atto,
    che viene dall'URI (es. ac19_536-B). Un numero con più atti non si usa per abbinare."""
    per_numero = defaultdict(set)
    for r in atti_raw:
        if r.get("numero"):
            per_numero[r["numero"]].add(id_atto_camera(r["atto"]))
    return {n: ids.pop() for n, ids in per_numero.items() if len(ids) == 1}


def abbina_fasi_camera(fasi: dict[str, dict], numeri_camera: dict[str, str]) -> dict[str, tuple[str, str | None]]:
    """Fase "C.<n>" del Senato -> (id dell'atto Camera con numero <n>, nota). Abbinamento esatto sul numero;
    se serve ignorare maiuscole/minuscole (es. "643-BIS" e "643-bis") l'abbinamento si fa ma si annota."""
    per_minuscolo = defaultdict(list)
    for n in numeri_camera:
        per_minuscolo[n.lower()].append(n)
    out = {}
    for uri, f in fasi.items():
        if f.get("ramo") != "C" or not f.get("fase", "").startswith("C."):
            continue
        n = f["fase"][2:]
        if n in numeri_camera:
            out[uri] = (numeri_camera[n], None)
        elif len(per_minuscolo.get(n.lower(), [])) == 1:
            m = per_minuscolo[n.lower()][0]
            out[uri] = (numeri_camera[m], f"fase Senato {f['fase']} abbinata all'atto Camera {m} ignorando maiuscole/minuscole")
    return out


def navetta(fasi: dict[str, dict], abbinamenti: dict[str, tuple[str, str | None]]) -> dict[str, dict]:
    """Per ogni lettura (atto Camera o fase S. del Senato) con lo stesso `osr:idDdl`: la lettura dell'altro ramo
    che la segue (o, se è l'ultima, quella che la precede), in ordine di data di presentazione.

    Restituisce {atto_id: {"id_ddl_senato", "atto_collegato_id", "nota"}}. Una lettura dell'altro ramo che non
    è tra gli atti caricati lascia `atto_collegato_id` NULL con la nota.
    """
    gruppi = defaultdict(list)
    for uri, f in fasi.items():
        if f.get("ramo") == "S":
            atto_id, nota = id_atto_senato(uri), None
        elif uri in abbinamenti:
            atto_id, nota = abbinamenti[uri]
        else:
            atto_id, nota = None, None  # fase della Camera senza atto Camera in cache
        gruppi[f["idDdl"]].append({"ramo": f.get("ramo"), "fase": f.get("fase"), "data": f["data"],
                                   "atto_id": atto_id, "nota": nota})
    out = {}
    for id_ddl, letture in gruppi.items():
        letture.sort(key=lambda x: (x["data"] or date.max, x["fase"] or ""))
        for i, le in enumerate(letture):
            if not le["atto_id"]:
                continue
            dopo = [x for x in letture[i + 1:] if x["ramo"] != le["ramo"]]
            prima = [x for x in letture[:i] if x["ramo"] != le["ramo"]]
            altra = dopo[0] if dopo else (prima[-1] if prima else None)
            note = [n for n in (le["nota"], altra and altra["nota"]) if n]
            if altra and not altra["atto_id"]:
                note.append(f"lettura {altra['fase']} non tra gli atti caricati")
            out[le["atto_id"]] = {"id_ddl_senato": id_ddl, "atto_collegato_id": altra and altra["atto_id"],
                                  "nota": "; ".join(note) or None}
    return out


# ---------- Atti -------------------------------------------------------------

def normalizza_camera(raw: dict[str, list[dict]], fasi: dict[str, dict],
                      abbinamenti: dict[str, tuple[str, str | None]]) -> tuple[list[dict], list]:
    """Atti della Camera dalla cache; tipo e legge dalla fase del Senato corrispondente, se c'è.
    Restituisce (atti, conflitti) dove conflitti sono campi con valori diversi per lo stesso atto."""
    conflitti: list = []
    per_atto = defaultdict(list)
    for r in raw["atti.rq"]:
        per_atto[r["atto"]].append(r)
    stati = defaultdict(set)
    for r in raw["atti_stati.rq"]:
        stati[r["atto"]].add((r.get("stato_data") or "", r["stato"], r.get("stato_titolo") or ""))
    fase_per_atto = {atto_id: fasi[uri] for uri, (atto_id, _) in abbinamenti.items()}
    out = []
    for uri, righe in sorted(per_atto.items()):
        atto_id = id_atto_camera(uri)
        numero = _unico(righe, "atto", "numero", conflitti)
        natura = _unico(righe, "atto", "natura", conflitti)
        iniz = _unico(righe, "atto", "iniziativa", conflitti)
        fase = fase_per_atto.get(atto_id)
        tipo = (_mappa(config.NATURE_SENATO, fase["natura"], "natura Senato") if fase and fase.get("natura")
                else _mappa(config.NATURE_CAMERA, natura, "natura Camera"))
        # stato attuale = stato dell'iter con la data più recente; se la fonte ne pubblica più di uno con
        # quella data, si conservano tutti (" | "), senza sceglierne uno, e si segnala
        ultimi = sorted(stati.get(uri, ()))
        stato = None
        if ultimi:
            data_max = ultimi[-1][0]
            titoli = sorted({t for d, _, t in ultimi if d == data_max})
            stato = " | ".join(titoli)
            if len(titoli) > 1:
                conflitti.append((uri, "stato", titoli))
        legge_numero = fase.get("numeroLegge") if fase else None
        legge_data = fase["legge_data"] if fase else None
        out.append({
            "id": atto_id, "ramo": "camera", "tipo": tipo, "numero": numero,
            "titolo": pulisci_titolo(_unico(righe, "atto", "titolo", conflitti) or ""),
            "data_presentazione": _data(_unico(righe, "atto", "data", conflitti)),
            "iniziativa": config.INIZIATIVE_CAMERA.get(iniz) if iniz else None,
            "iniziativa_fonte": iniz, "natura_fonte": natura, "stato": stato,
            # D-56 (3): provenienza del tipo, la fase del Senato quando il tipo viene dalla sua osr:natura
            "tipo_fonte_uri": fase["ddl"] if fase and fase.get("natura") else uri,
            "legge_numero": legge_numero, "legge_data": legge_data,
            "url_normattiva": url_normattiva(legge_numero, legge_data, tipo),
            "descrittori": None, "fonte_id": FONTE["camera"], "fonte_uri": uri,
        })
        if iniz and iniz not in config.INIZIATIVE_CAMERA and not iniz.startswith("Mista"):
            raise ValoreNonMappatoError(f"iniziativa Camera non mappata: {iniz!r}")
    return out, conflitti


def normalizza_senato(raw: dict[str, list[dict]], fasi: dict[str, dict]) -> list[dict]:
    """Atti del Senato: fasi con osr:ramo "S"; iniziativa da osr:tipoIniziativa dei firmatari, TESEO Generale."""
    tipi_iniz = defaultdict(set)
    for r in raw["firmatari"]:
        tipi_iniz[r["ddl"]].add(r["tipo"])
    teseo = defaultdict(set)
    for r in raw["teseo"]:
        teseo[r["ddl"]].add(r["etichetta"])
    out = []
    for uri, f in sorted(fasi.items()):
        if f.get("ramo") != "S":
            continue
        tipo = _mappa(config.NATURE_SENATO, f.get("natura"), "natura Senato")
        tipi = tipi_iniz.get(uri, set())
        for t in tipi:
            _mappa(config.INIZIATIVE_SENATO, t, "iniziativa Senato")
        iniziativa = config.INIZIATIVE_SENATO[next(iter(tipi))] if len(tipi) == 1 else None
        out.append({
            "id": id_atto_senato(uri), "ramo": "senato", "tipo": tipo, "numero": f.get("fase"),
            "titolo": pulisci_titolo(f["titolo"]), "data_presentazione": f["data"],
            "iniziativa": iniziativa, "iniziativa_fonte": " | ".join(sorted(tipi)) or None,
            "natura_fonte": f.get("natura"), "stato": f.get("statoDdl"), "tipo_fonte_uri": uri,
            "legge_numero": f.get("numeroLegge"), "legge_data": f["legge_data"],
            "url_normattiva": url_normattiva(f.get("numeroLegge"), f["legge_data"], tipo),
            "descrittori": "; ".join(sorted(teseo[uri])) or None,
            "fonte_id": FONTE["senato"], "fonte_uri": uri,
        })
    return out


# ---------- Firme e commissioni ------------------------------------------------

def firme_camera(raw: dict[str, list[dict]], persone: dict[str, str]) -> tuple[list[dict], set[str]]:
    """(firme, URI di firmatari senza persona nell'anagrafica). Il primo firmatario prevale sul cofirmatario.
    I firmatari pubblicati come nodo anonimo (primi firmatari dei disegni di legge del Governo, DATA_NOTES)
    non sono deputati identificati: nessuna firma e non contano tra gli sconosciuti."""
    firme: dict[tuple, dict] = {}
    sconosciuti = set()
    for r in raw["atti_firmatari.rq"]:
        if r["firmatario"].startswith(NODO_ANONIMO):
            continue
        pid = persone.get(r["firmatario"])
        if not pid:
            sconosciuti.add(r["firmatario"])
            continue
        tipo = "primo_firmatario" if r["ruolo"].endswith("/primo_firmatario") else "cofirmatario"
        k = (id_atto_camera(r["atto"]), pid)
        if k not in firme or tipo == "primo_firmatario":
            firme[k] = {"atto_id": k[0], "persona_id": pid, "tipo": tipo, "data_firma": None, "data_ritiro": None}
    return list(firme.values()), sconosciuti


def firme_senato(raw: dict[str, list[dict]], persone: dict[str, str], atti_ids: set[str]) -> tuple[list[dict], set[str]]:
    """Firme delle fasi S. caricate. Firmatario = osr:senatore o ocd:rif_deputato; le iniziative senza
    persona (governo, regioni, CNEL, popolare) non producono firme."""
    firme: dict[tuple, dict] = {}
    sconosciuti = set()
    for r in raw["firmatari"]:
        atto_id = id_atto_senato(r["ddl"])
        if atto_id not in atti_ids:
            continue
        uri = r.get("senatore") or r.get("deputato")
        if not uri:
            continue
        pid = persone.get(uri)
        if not pid:
            sconosciuti.add(uri)
            continue
        tipo = "primo_firmatario" if r.get("primo") == "1" else "cofirmatario"
        nuova = {"atto_id": atto_id, "persona_id": pid, "tipo": tipo,
                 "data_firma": _data(r.get("dataAggiunta")), "data_ritiro": _data(r.get("dataRitiro"))}
        k = (atto_id, pid)
        if k not in firme or tipo == "primo_firmatario":
            firme[k] = nuova
    return list(firme.values()), sconosciuti


def commissioni_senato(raw: dict[str, list[dict]], atti_ids: set[str]) -> list[dict]:
    out = {}
    for r in raw["assegnazioni"]:
        atto_id = id_atto_senato(r["ddl"])
        if atto_id not in atti_ids:
            continue
        k = (atto_id, r["organo"], r.get("tipoCommissione"))
        riga = {"atto_id": atto_id, "commissione_uri": r["organo"],
                "commissione_nome": pulisci_titolo(r["etichetta"]) if r.get("etichetta") else None,
                "tipo": r.get("tipoCommissione"), "sede": r.get("sede"),
                "data_assegnazione": _data(r.get("dataAssegnazione")),
                "fonte_id": FONTE["senato"], "fonte_uri": r["ddl"]}
        # riassegnazioni alla stessa commissione: vale la più recente
        if k not in out or (riga["data_assegnazione"] or date.min) > (out[k]["data_assegnazione"] or date.min):
            out[k] = riga
    return list(out.values())


TIPO_COMMISSIONE_CAMERA = "non_indicato"  # la fonte della Camera non distingue primaria e consultiva (D-134)


def commissioni_camera(raw: dict[str, list[dict]], atti_ids: set[str]) -> list[dict]:
    """Assegnazioni della Camera (D-58 punto 2, D-134): una riga per organo (`ocd:rif_organo`; due o più per le
    commissioni riunite). Nome = rdfs:label dell'organo, come pubblicato (solo spazi normalizzati); NULL se l'organo
    non è in `commissioni_denominazioni.rq`. `tipo` = 'non_indicato'; `sede` come pubblicata, minuscola come al Senato;
    `fonte_uri` = URI del nodo dell'assegnazione. Più assegnazioni dello stesso atto allo stesso organo: vale la più recente."""
    nomi = {r["organo"]: re.sub(r"\s+", " ", r["nome"]).strip() for r in raw.get("organi", []) if r.get("nome")}
    out: dict[tuple, dict] = {}
    for r in raw.get("assegnazioni", []):
        atto_id = id_atto_camera(r["atto"])
        if atto_id not in atti_ids:
            continue
        k = (atto_id, r["organo"], TIPO_COMMISSIONE_CAMERA)
        riga = {"atto_id": atto_id, "commissione_uri": r["organo"], "commissione_nome": nomi.get(r["organo"]),
                "tipo": TIPO_COMMISSIONE_CAMERA, "sede": r["sede"].strip().lower() if r.get("sede") else None,
                "data_assegnazione": _data(r.get("dataAssegnazione")),
                "fonte_id": FONTE["camera"], "fonte_uri": r["assegnazione"]}
        if k not in out or (riga["data_assegnazione"] or date.min) > (out[k]["data_assegnazione"] or date.min):
            out[k] = riga
    return list(out.values())


# ---------- Votazione -> atto ----------------------------------------------------

# Numero dell'atto scritto nell'oggetto della votazione: Camera "DDL 1632-A", "TU PDL 1208-A", "PDL 30-A E ABB"
# ("-A" è il testo della commissione, non fa parte del numero); Senato "DDL n. 924-bis", "Disegno di legge n. 1184-bis-B".
# D-69 (estensione di D-57): anche "A.C. 2911-A", "DDL.n. 2920-A", "C.2822-B", "C. 2822-B" (Camera) e "Ddl n.345",
# "DDL. n. 1561", "DDL  n. 1944", "Disegno di Legge n.2047", "A.S 442" (Senato), con gli stessi controlli di coerenza.
_NUM = r"(\d+(?:-(?:bis|ter|quater|quinquies))?(?:-[BCD])?)\b"
NUMERO_OGGETTO = {
    "camera": ([re.compile(r"\b(?:DDL|PDL)\s+" + _NUM),
                re.compile(r"\b(?i:ddl|pdl)\.?\s*(?i:n\.)\s*" + _NUM),
                re.compile(r"\bA\.\s?C\.\s?" + _NUM),
                re.compile(r"(?<![\w.])C\.\s?" + _NUM)], ""),
    "senato": ([re.compile(r"(?:DDL|Disegno di legge) n\. ?" + _NUM),
                re.compile(r"\b(?i:ddl|disegno di legge)\.?\s*(?i:n\.)\s*" + _NUM),
                re.compile(r"\bA\.\s?S\.?\s+" + _NUM)], "S."),
}


def numeri_oggetto(ramo: str, oggetto: str) -> set[str]:
    """Numeri di atto scritti nell'oggetto ufficiale della votazione, in tutti i formati letti (D-57, D-69)."""
    regexes, _ = NUMERO_OGGETTO[ramo]
    return {n for rx in regexes for n in rx.findall(oggetto)}


# D-27, D-44, D-61: votazioni con voti Openpolis senza riferimento all'atto nella fonte; l'atto è quello verificato da
# la redazione e registrato in config.ATTO_VOTAZIONI_OPENPOLIS (metodo `decisione_documentata`).
NOTA_DECISIONE_DOCUMENTATA = "atto da config.ATTO_VOTAZIONI_OPENPOLIS (D-27, D-44, D-61)"
NOTA_NUMERO_OGGETTO = ("incerto: la fonte non collega nessun atto alla votazione; atto trovato dal numero scritto "
                       "nell'oggetto della votazione")


def incoerenza_numero_oggetto(ramo: str, data_voto: date | None, atto: dict) -> str | None:
    """D-57 (a): motivo per cui un atto trovato dal numero nell'oggetto non si collega, o None se è coerente.
    L'atto deve essere dello stesso ramo e presentato non dopo la data della votazione."""
    if atto["ramo"] != ramo:
        return "numero_oggetto_altro_ramo"
    if not data_voto or not atto.get("data_presentazione"):
        return "numero_oggetto_data_non_verificabile"
    if data_voto < atto["data_presentazione"]:
        return "numero_oggetto_atto_successivo_al_voto"
    return None


def collegamenti(votazioni: list[tuple], raw_senato: dict[str, list[dict]], atti: list[dict]) -> list[dict]:
    """Righe di `votazione_atto`. `votazioni` = (id, ramo, fonte_uri, atti_fonte, oggetto, data).

    Prima i riferimenti ufficiali (metodo 'fonte'). Solo per le votazioni senza nessun riferimento nella fonte,
    il numero dell'atto scritto nell'oggetto (metodo 'numero_oggetto', nota "incerto", D-57); un oggetto con più
    numeri diversi non si collega; un atto che non passa il controllo di coerenza resta con atto_id NULL e il motivo.
    """
    atti_ids = {a["id"] for a in atti}
    per_numero = {(a["ramo"], a["numero"]): a for a in atti if a.get("numero")}
    per_uri_senato = {v[2]: v[0] for v in votazioni if v[1] == "senato"}
    out = {}

    def aggiungi(vid: str, atto_uri: str, atto_id: str | None, motivo: str | None) -> None:
        if atto_id and atto_id not in atti_ids:
            atto_id, motivo = None, "atto_non_caricato"
        out[(vid, atto_uri)] = {"votazione_id": vid, "atto_uri": atto_uri, "atto_id": atto_id,
                                "motivo_non_collegato": None if atto_id else motivo, "metodo": "fonte", "nota": None}

    for vid, ramo, _, atti_fonte, _, _ in votazioni:
        if ramo != "camera":
            continue
        for u in atti_fonte or []:
            if "/aic.rdf/" in u:
                aggiungi(vid, u, None, "atto_indirizzo_controllo")
            else:
                aggiungi(vid, u, id_atto_camera(u), "atto_non_caricato")
    for r in raw_senato["votazioni_atti"]:
        vid = per_uri_senato.get(r["votazione"])
        if not vid:
            continue  # votazione non caricata (es. fuori dal periodo del DB)
        if r["classe"].endswith("/Documento"):
            aggiungi(vid, r["atto"], None, "documento_senato")
        else:
            aggiungi(vid, r["atto"], id_atto_senato(r["atto"]), "atto_non_caricato")

    con_riferimento = {k[0] for k in out}
    for vid, ramo, _, _, oggetto, data_voto in votazioni:
        if vid in con_riferimento or not oggetto:
            continue
        prefisso = NUMERO_OGGETTO[ramo][1]
        numeri = numeri_oggetto(ramo, oggetto)
        atto = per_numero.get((ramo, prefisso + numeri.pop())) if len(numeri) == 1 else None
        if atto:
            motivo = incoerenza_numero_oggetto(ramo, data_voto, atto)
            out[(vid, atto["fonte_uri"])] = {"votazione_id": vid, "atto_uri": atto["fonte_uri"],
                                             "atto_id": None if motivo else atto["id"], "motivo_non_collegato": motivo,
                                             "metodo": "numero_oggetto", "nota": NOTA_NUMERO_OGGETTO}
    con_collegamento = {k[0] for k in out}
    per_id = {a["id"]: a for a in atti}
    for vid, _, _, _, _, _ in votazioni:
        if vid in con_collegamento or vid not in config.ATTO_VOTAZIONI_OPENPOLIS:
            continue
        atto = per_id.get(config.ATTO_VOTAZIONI_OPENPOLIS[vid][0])
        if atto:
            out[(vid, atto["fonte_uri"])] = {"votazione_id": vid, "atto_uri": atto["fonte_uri"], "atto_id": atto["id"],
                                             "motivo_non_collegato": None, "metodo": "decisione_documentata",
                                             "nota": NOTA_DECISIONE_DOCUMENTATA}
    return list(out.values())


# ---------- Votazione -> documento (D-70) -------------------------------------------

# Numero ufficiale del documento scritto nell'oggetto della votazione della Camera: "(Doc. XXII, n. 7)",
# "DOC IV-TER, N 15-A", "Doc. IV-ter n. 5". Il prefisso "Votazione Doc. XXI –" è il tipo troncato dalla fonte e non conta:
# serve anche il numero ("n.").
DOC_OGGETTO = re.compile(r"\bdocc?\.?\s*([IVXLC]+(?:-(?:bis|ter|quater|quinquies))?)\s*,?\s*n\.?\s*(\d+)", re.IGNORECASE)


def _romano(r: str) -> str:
    base, _, suff = r.partition("-")
    return base.upper() + (f"-{suff.lower()}" if suff else "")


def documenti_votazioni(votazioni: list[tuple], legami: list[dict], documenti: list[dict]) -> list[dict]:
    """Righe di `votazione_documento`: Senato dal collegamento ufficiale a un osr:Documento (metodo 'fonte'), con numero
    romano, numero, tipo e titolo pubblicati; Camera dal numero del documento scritto nell'oggetto ufficiale (metodo
    'numero_oggetto', come D-57), senza titolo. `documento_id` = '<ramo>_doc_<numero romano>_<numero>'."""
    meta = {d["d"]: d for d in documenti}
    out = {}
    for l in legami:
        d = meta.get(l["atto_uri"]) if l["motivo_non_collegato"] == "documento_senato" else None
        if d and d.get("numeroRomano") and d.get("numeroDoc"):
            did = f"senato_doc_{_romano(d['numeroRomano'])}_{d['numeroDoc']}"
            out[(l["votazione_id"], did)] = {"votazione_id": l["votazione_id"], "documento_id": did,
                                             "numero_romano": _romano(d["numeroRomano"]), "numero": d["numeroDoc"],
                                             "tipo_documento": d.get("tipoDoc"), "titolo": d.get("titolo"),
                                             "metodo": "fonte", "fonte_uri": d["d"]}
    for vid, ramo, _, _, oggetto, _ in votazioni:
        if ramo != "camera" or not oggetto:
            continue
        for rom, num in DOC_OGGETTO.findall(html.unescape(html.unescape(oggetto))):
            did = f"camera_doc_{_romano(rom)}_{int(num)}"
            out[(vid, did)] = {"votazione_id": vid, "documento_id": did, "numero_romano": _romano(rom),
                               "numero": str(int(num)), "tipo_documento": None, "titolo": None,
                               "metodo": "numero_oggetto", "fonte_uri": None}
    return list(out.values())


# ---------- Caricamento ---------------------------------------------------------

def carica(con: duckdb.DuckDBPyConnection, atti: list[dict], firme: list[dict], commissioni: list[dict],
           legami: list[dict]) -> None:
    """Idempotente. Le tabelle figlie si ricaricano per intero; `atto` con upsert (può essere referenziata,
    è referenziata da `votazione`) e cancellazione degli atti spariti dalla fonte in una transazione separata
    (DuckDB non cancella un padre nella stessa transazione dei figli)."""
    for t in ("votazione_atto", "atto_commissione", "firma_atto"):
        con.execute(f"DELETE FROM {t}")
    segn = ", ".join("?" * len(COLONNE_ATTO))
    aggiorna = ", ".join(f"{c} = excluded.{c}" for c in COLONNE_ATTO[1:])
    con.executemany(f"INSERT INTO atto ({', '.join(COLONNE_ATTO)}) VALUES ({segn}) ON CONFLICT (id) DO UPDATE SET {aggiorna}",
                    [[a.get(c) for c in COLONNE_ATTO] for a in atti])
    con.execute("DELETE FROM atto WHERE NOT list_contains(?, id)", [[a["id"] for a in atti]])
    con.executemany("INSERT INTO firma_atto (atto_id, persona_id, tipo, data_firma, data_ritiro) VALUES (?, ?, ?, ?, ?)",
                    [[f["atto_id"], f["persona_id"], f["tipo"], f["data_firma"], f["data_ritiro"]] for f in firme])
    col_c = ["atto_id", "commissione_uri", "commissione_nome", "tipo", "sede", "data_assegnazione", "fonte_id", "fonte_uri"]
    con.executemany(f"INSERT INTO atto_commissione ({', '.join(col_c)}) VALUES ({', '.join('?' * len(col_c))})",
                    [[c[k] for k in col_c] for c in commissioni])
    col_l = ["votazione_id", "atto_uri", "atto_id", "motivo_non_collegato", "metodo", "nota"]
    con.executemany(f"INSERT INTO votazione_atto ({', '.join(col_l)}) VALUES ({', '.join('?' * len(col_l))})",
                    [[l[k] for k in col_l] for l in legami])
    log.info("caricati: %d atti, %d firme, %d assegnazioni, %d collegamenti votazione-atto",
             len(atti), len(firme), len(commissioni), len(legami))


def esegui(con: duckdb.DuckDBPyConnection, raw_camera: dict[str, list[dict]], raw_senato: dict[str, list[dict]]) -> dict:
    """Normalizza e carica entrambi i rami (la navetta li richiede insieme). Restituisce un riepilogo."""
    fasi = fasi_senato(raw_senato["ddl"])
    abbinamenti = abbina_fasi_camera(fasi, id_per_numero_camera(raw_camera["atti.rq"]))
    atti_c, conflitti = normalizza_camera(raw_camera, fasi, abbinamenti)
    atti_s = normalizza_senato(raw_senato, fasi)
    nav = navetta(fasi, abbinamenti)
    atti = atti_c + atti_s
    for a in atti:
        n = nav.get(a["id"], {})
        a["id_ddl_senato"] = n.get("id_ddl_senato")
        a["atto_collegato_id"] = n.get("atto_collegato_id")
        a["nota_collegamento"] = n.get("nota")
    atti_ids = {a["id"] for a in atti}
    for a in atti:
        if a["atto_collegato_id"] and a["atto_collegato_id"] not in atti_ids:
            a["nota_collegamento"] = "; ".join(filter(None, [a["nota_collegamento"],
                                                             f"{a['atto_collegato_id']} non tra gli atti caricati"]))
            a["atto_collegato_id"] = None

    persone = dict(con.execute("SELECT uri_camera, id FROM persona WHERE uri_camera IS NOT NULL "
                               "UNION ALL SELECT uri_senato, id FROM persona WHERE uri_senato IS NOT NULL").fetchall())
    f_c, sc_c = firme_camera(raw_camera, persone)
    f_s, sc_s = firme_senato(raw_senato, persone, atti_ids)
    commissioni_c = commissioni_camera(raw_camera, atti_ids)
    commissioni = commissioni_senato(raw_senato, atti_ids) + commissioni_c
    votazioni = con.execute("SELECT id, ramo, fonte_uri, atti_fonte, oggetto, data FROM votazione").fetchall()
    legami = collegamenti(votazioni, raw_senato, atti)
    carica(con, atti, f_c + f_s, commissioni, legami)
    documenti = documenti_votazioni(votazioni, legami, raw_senato.get("documenti", []))
    col_d = ["votazione_id", "documento_id", "numero_romano", "numero", "tipo_documento", "titolo", "metodo", "fonte_uri"]
    con.execute("DELETE FROM votazione_documento")
    if documenti:
        con.executemany(f"INSERT INTO votazione_documento ({', '.join(col_d)}) VALUES ({', '.join('?' * len(col_d))})",
                        [[d[k] for k in col_d] for d in documenti])
    anonimi = {r["firmatario"] for r in raw_camera["atti_firmatari.rq"] if r["firmatario"].startswith(NODO_ANONIMO)}
    riepilogo = {"firmatari_nodo_anonimo_camera": len(anonimi), "atti_camera": len(atti_c), "atti_senato": len(atti_s), "firme": len(f_c) + len(f_s),
                 "firmatari_sconosciuti_camera": sorted(sc_c), "firmatari_sconosciuti_senato": sorted(sc_s),
                 "conflitti": conflitti, "assegnazioni": len(commissioni), "assegnazioni_camera": len(commissioni_c),
                 "assegnazioni_camera_pagine_mancanti": raw_camera.get("pagine_mancanti"), "collegamenti": len(legami),
                 "documenti_votazioni": len(documenti)}
    log.info("firmatari senza persona: Camera %d, Senato %d; campi in conflitto: %d",
             len(sc_c), len(sc_s), len(conflitti))
    return riepilogo
