"""Normalizzazione e caricamento dell'anagrafica (T1.5 Camera, T1.6 Senato).

Le due ontologie (ocd: Camera, osr: Senato) finiscono sulle stesse tabelle: `persona`,
`mandato`, `gruppo`, `gruppo_denominazione`, `adesione_gruppo`, `incarico`.

Regole (vedi docs/DATA_NOTES.md e docs/09_DECISIONI.md):
- id persona = slug `nome-cognome`; tra omonimi il nuovo arrivato prende il suffisso con
  l'anno di nascita, chi ha già un id lo tiene (id stabili). La stessa persona nei due rami
  (stesso nome, cognome e data di nascita) ha un solo id;
- adesioni contigue o sovrapposte allo stesso gruppo (e alla stessa componente) si fondono:
  al Senato un cambio di carica nel gruppo apre una nuova adesione;
- adesioni a intervalli chiusi: nel giorno di un cambio di gruppo vale il nuovo gruppo
  (la Camera chiude la vecchia adesione il giorno stesso del cambio, il Senato il giorno prima);
- Camera: le adesioni al Misto si dividono per componente politica (componenti_misto.rq);
- incarichi di governo (dalla Camera) solo per persone già presenti come parlamentari;
- mappature editoriali: adesioni_integrazioni.csv (adesioni mancanti con fonte ufficiale, D-36)
  e correzioni_nomi.csv (grafia per la visualizzazione; la fonte resta in nome_fonte/cognome_fonte, D-33);
- nessun valore inventato: un campo che la fonte non dà resta NULL.

Il caricamento di un ramo è idempotente: cancella e reinserisce mandati, adesioni,
denominazioni e incarichi del ramo, e fa upsert di persone e gruppi.
"""

from __future__ import annotations

import csv
import hashlib
import logging
import re
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from typing import Iterable

import duckdb

import config

log = logging.getLogger("anagrafica")

FONTE = {"camera": "camera_sparql", "senato": "senato_sparql"}

COLONNE = {
    "persona": ["id", "nome", "cognome", "nome_fonte", "cognome_fonte", "genere", "data_nascita", "luogo_nascita", "foto_url",
                "uri_camera", "uri_senato", "fonte_id", "fonte_uri"],
    "mandato": ["id", "persona_id", "ramo", "tipo", "data_inizio", "data_fine", "motivo_fine",
                "circoscrizione", "collegio", "sistema", "lista_elezione", "fonte_id", "fonte_uri"],
    "gruppo": ["id", "ramo", "nome_ufficiale", "sigla", "data_inizio", "data_fine", "fonte_id", "fonte_uri"],
    "gruppo_denominazione": ["gruppo_id", "nome", "sigla", "data_inizio", "data_fine", "fonte_id", "fonte_uri"],
    "adesione_gruppo": ["persona_id", "gruppo_id", "componente", "data_inizio", "data_fine", "fonte_id", "fonte_uri"],
    "incarico": ["id", "persona_id", "tipo", "organo", "ruolo", "data_inizio", "data_fine", "fonte_id", "fonte_uri"],
}

# Ruoli negli incarichi di gruppo che sono "presidenza del gruppo"; gli altri (tesoriere,
# segretario, delegato d'aula, ...) sono tipo 'altro'.
RUOLI_PRESIDENZA_GRUPPO = {"presidente", "vicepresidente", "vicepres. vicario", "vicepresidente vicario",
                           "presidente - portavoce"}


# ---------- Utilità --------------------------------------------------------

def data_iso(valore: str | None) -> date | None:
    """'AAAAMMGG' (Camera) o 'AAAA-MM-GG' (Senato) -> date; None se manca."""
    if not valore:
        return None
    v = valore.strip()
    if re.fullmatch(r"\d{8}", v):
        return date(int(v[:4]), int(v[4:6]), int(v[6:]))
    return date.fromisoformat(v[:10])


# Preposizioni che nei nomi di luogo restano minuscole se non sono la prima parola.
_PREPOSIZIONI_LUOGO = {"di", "del", "della", "dei", "delle", "al", "in", "nel", "nell'", "sul", "sull'", "d'"}


def nome_proprio(testo: str | None, luogo: bool = False) -> str | None:
    """Nomi della Camera, pubblicati in MAIUSCOLO: 'DE CORATO' -> 'De Corato', "D'ALEMA" -> "D'Alema".

    Il testo in maiuscolo/minuscolo (Senato) resta com'è. Con `luogo=True` le preposizioni
    interne restano minuscole ("REGGIO NELL'EMILIA" -> "Reggio nell'Emilia"). Gli accenti che la
    Camera scrive con l'apostrofo ("BONAFE'") restano come pubblicati: è o é non si può dedurre.
    """
    if testo is None:
        return None
    t = " ".join(testo.split())
    if t != t.upper():
        return t
    out = re.sub(r"[^\s'’\-]+", lambda m: m.group(0)[:1].upper() + m.group(0)[1:].lower(), t.lower())
    if luogo:
        out = re.sub(r"(?<=\s)(\w+'?)", lambda m: m.group(1).lower() if m.group(1).lower() in _PREPOSIZIONI_LUOGO else m.group(1), out)
    return out


def _senza_accenti(testo: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", testo) if not unicodedata.combining(c))


def chiave_testo(testo: str | None) -> str:
    """Forma normalizzata per i confronti: minuscolo, senza accenti né punteggiatura."""
    return re.sub(r"[^a-z0-9]+", "", _senza_accenti(testo or "").lower())


def slug(nome: str, cognome: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", _senza_accenti(f"{nome} {cognome}").lower()).strip("-")


def chiave_persona(nome: str, cognome: str, nascita: date | None) -> tuple:
    return (chiave_testo(nome), chiave_testo(cognome), nascita)


def coda_uri(uri: str) -> str:
    return uri.rstrip("/").rsplit("/", 1)[-1]


def _id_hash(*parti) -> str:
    return hashlib.sha1("|".join("" if p is None else str(p) for p in parti).encode()).hexdigest()[:16]


def _genere(valore: str | None) -> str | None:
    return {"male": "M", "female": "F", "m": "M", "f": "F"}.get((valore or "").strip().lower(), valore)


def _uri_fonte(uri: str | None, ripiego: str) -> str:
    """I nodi blank (nodeID://...) non sono URI stabili né risolvibili: si usa l'URI della persona."""
    return uri if uri and not uri.startswith("nodeID:") else ripiego


# ---------- Adesioni -------------------------------------------------------

def fondi_adesioni(adesioni: Iterable[dict]) -> list[dict]:
    """Fonde le adesioni contigue (o sovrapposte) della stessa persona allo stesso gruppo e componente.

    Contigue = la successiva inizia entro il giorno dopo la fine della precedente.
    """
    per_chiave: dict[tuple, list[dict]] = defaultdict(list)
    for a in adesioni:
        per_chiave[(a["persona_id"], a["gruppo_id"], a.get("componente"))].append(dict(a))
    out = []
    for righe in per_chiave.values():
        righe.sort(key=lambda r: r["data_inizio"])
        corrente = righe[0]
        for r in righe[1:]:
            fine = corrente["data_fine"]
            if fine is None or r["data_inizio"] <= fine + timedelta(days=1):
                if fine is not None and (r["data_fine"] is None or r["data_fine"] > fine):
                    corrente["data_fine"] = r["data_fine"]
            else:
                out.append(corrente)
                corrente = r
        out.append(corrente)
    return sorted(out, key=lambda r: (r["persona_id"], r["data_inizio"], r["gruppo_id"]))


def normalizza_cambi(adesioni: Iterable[dict]) -> list[dict]:
    """Porta tutte le adesioni a intervalli chiusi [data_inizio, data_fine].

    Alla Camera, in un cambio di gruppo (o di componente), l'adesione lasciata finisce lo stesso
    giorno in cui inizia la nuova; al Senato finisce il giorno prima. Qui il giorno del cambio va
    alla nuova adesione: la precedente finisce il giorno prima. Le altre sovrapposizioni restano
    come sono (le segnala il test di non sovrapposizione).
    """
    per_persona: dict[str, list[dict]] = defaultdict(list)
    for a in adesioni:
        per_persona[a["persona_id"]].append(dict(a))
    out = []
    for righe in per_persona.values():
        righe.sort(key=lambda r: (r["data_inizio"], r["data_fine"] or date.max))
        for prec, succ in zip(righe, righe[1:]):
            if prec["data_fine"] is not None and succ["data_inizio"] == prec["data_fine"]:
                prec["data_fine"] = prec["data_fine"] - timedelta(days=1)
        for r in righe:
            if r["data_fine"] is not None and r["data_fine"] < r["data_inizio"]:
                log.info("adesione di un solo giorno assorbita dal cambio successivo: %s", r)
                continue
            out.append(r)
    return sorted(out, key=lambda r: (r["persona_id"], r["data_inizio"], r["gruppo_id"]))


def dividi_per_componente(adesione: dict, componenti: list[dict]) -> list[dict]:
    """Divide un'adesione al Misto nei periodi di appartenenza a una componente politica.

    `componenti`: dict con `componente`, `data_inizio`, `data_fine` della stessa persona.
    I periodi senza componente restano con componente NULL. Nessuna sovrapposizione.
    """
    inizio, fine = adesione["data_inizio"], adesione["data_fine"]
    MAX = date.max
    tagli = []
    for c in sorted(componenti, key=lambda c: c["data_inizio"]):
        ci, cf = max(c["data_inizio"], inizio), min(c["data_fine"] or MAX, fine or MAX)
        if ci <= cf:
            tagli.append((ci, cf, c["componente"]))
    out = []
    cursore = inizio
    for ci, cf, comp in tagli:
        if ci < cursore:  # componenti sovrapposte nella fonte: vince la prima, si tronca la seconda
            ci = cursore
            if ci > cf:
                continue
        if ci > cursore:
            out.append({**adesione, "componente": None, "data_inizio": cursore, "data_fine": ci - timedelta(days=1)})
        out.append({**adesione, "componente": comp, "data_inizio": ci, "data_fine": None if cf == MAX else cf})
        if cf == MAX:
            return out
        cursore = cf + timedelta(days=1)
    if fine is None or cursore <= fine:
        out.append({**adesione, "componente": None, "data_inizio": cursore, "data_fine": fine})
    return out


# ---------- Camera ---------------------------------------------------------

_TITOLO_GRUPPO_CAMERA = re.compile(r"^(?P<nome>.*?)\s*\((?P<sigla>[^()]*(?:\([^()]*\)[^()]*)*)\)\s*\(\d{2}\.\d{2}\.\d{4}.*$")
_DATA_IN_CODA = re.compile(r"\s*\(\d{2}\.\d{2}\.\d{4}[^()]*\)?\s*$")


def nome_gruppo_camera(titolo: str, sigla: str | None) -> str:
    """'FRATELLI D'ITALIA (FDI) (18.10.2022' -> "FRATELLI D'ITALIA"."""
    t = titolo.strip()
    if sigla and f"({sigla})" in t:
        return t[: t.rindex(f"({sigla})")].strip()
    m = _TITOLO_GRUPPO_CAMERA.match(t)
    return m.group("nome").strip() if m else _DATA_IN_CODA.sub("", t).strip()


def _sistema_camera(tipo: str | None) -> str | None:
    t = (tipo or "").lower()
    if t.startswith("maggioritario"):
        return "uninominale"
    if t.startswith("proporzionale"):
        return "plurinominale"
    return None


def _tipo_organo(nome: str) -> str:
    n = nome.upper()
    if "UFFICIO DI PRESIDENZA" in n:
        return "ufficio_presidenza"
    if n.startswith("GIUNTA"):
        return "giunta"
    if "COMMISSIONE" in n:
        return "commissione"
    return "altro"


def normalizza_camera(raw: dict[str, list[dict]]) -> dict[str, list[dict]]:
    fonte = FONTE["camera"]
    nascita = {r["deputato"]: r for r in raw["nascita"]}
    elezione = {r["mandato"]: r for r in raw["elezione"]}

    persone, mandati = [], []
    for r in raw["mandati"]:
        uri = r["deputato"]
        n = nascita.get(uri, {})
        persone.append({
            "uri": uri, "nome": nome_proprio(r["nome"]), "cognome": nome_proprio(r["cognome"]),
            "nome_fonte": r["nome"], "cognome_fonte": r["cognome"],
            "genere": _genere(r.get("genere")), "data_nascita": data_iso(n.get("dataNascita")),
            "luogo_nascita": nome_proprio(n.get("luogoNascita"), luogo=True), "foto_url": r.get("foto"),
            "uri_camera": uri, "uri_senato": None, "fonte_id": fonte, "fonte_uri": uri,
        })
        e = elezione.get(r["mandato"], {})
        sistema = _sistema_camera(e.get("tipoElezione"))
        collegio = e.get("uninominale") if sistema == "uninominale" else e.get("plurinominale")
        pluri = e.get("plurinominale")
        mandati.append({
            "id": f"camera_{coda_uri(r['mandato'])}", "persona_uri": uri, "ramo": "camera", "tipo": "elettivo",
            "data_inizio": data_iso(r.get("inizio")), "data_fine": data_iso(r.get("fine")),
            "motivo_fine": r.get("motivoFine"),
            "circoscrizione": pluri.split(" - ")[0].strip() if pluri else None,
            "collegio": collegio, "sistema": sistema, "lista_elezione": None,
            "fonte_id": fonte, "fonte_uri": r["mandato"],
        })

    gruppi, denominazioni, id_gruppo = [], [], {}
    for r in raw["gruppi"]:
        gid = f"camera_{coda_uri(r['gruppo'])}"
        id_gruppo[r["gruppo"]] = gid
        nome = nome_gruppo_camera(r["titolo"], r.get("sigla")) if r.get("titolo") else None
        inizio, fine = data_iso(r.get("inizio")), data_iso(r.get("fine"))
        gruppi.append({"id": gid, "ramo": "camera", "nome_ufficiale": nome, "sigla": r.get("sigla"),
                       "data_inizio": inizio, "data_fine": fine, "fonte_id": fonte, "fonte_uri": r["gruppo"]})
        if nome and inizio:
            denominazioni.append({"gruppo_id": gid, "nome": nome, "sigla": r.get("sigla"), "data_inizio": inizio,
                                  "data_fine": fine, "fonte_id": fonte, "fonte_uri": r["gruppo"]})
    nomi_gruppo = {g["fonte_uri"]: g["nome_ufficiale"] for g in gruppi}

    # componenti del Misto per persona
    comp_per_persona: dict[str, list[dict]] = defaultdict(list)
    for r in raw["componenti_misto"]:
        if "deputato" in r and r.get("inizio"):
            comp_per_persona[r["deputato"]].append({
                "componente": r.get("sigla") or coda_uri(r["componente"]),
                "data_inizio": data_iso(r["inizio"]), "data_fine": data_iso(r.get("fine")),
            })
    misto = {uri for uri, g in nomi_gruppo.items() if g and g.upper() == "MISTO"}

    adesioni = []
    for r in raw["adesioni"]:
        a = {"persona_uri": r["deputato"], "gruppo_uri": r["gruppo"], "componente": None,
             "data_inizio": data_iso(r.get("inizio")), "data_fine": data_iso(r.get("fine")),
             "fonte_id": fonte, "fonte_uri": r["deputato"]}
        if r["gruppo"] in misto and comp_per_persona.get(r["deputato"]):
            adesioni.extend(dividi_per_componente(a, comp_per_persona[r["deputato"]]))
        else:
            adesioni.append(a)

    incarichi = []
    for r in raw["incarichi"]:
        tipo_src = coda_uri(r["tipo"])
        ruolo_src = r.get("carica") or r.get("ruolo")
        if tipo_src == "rif_incarico":
            organo = nomi_gruppo.get(r.get("gruppo"))
            ruolo = (ruolo_src or "").lower() or None
            tipo = "presidenza_gruppo" if ruolo in RUOLI_PRESIDENZA_GRUPPO else "altro"
        else:
            organo = _DATA_IN_CODA.sub("", r["nomeOrgano"]).strip() if r.get("nomeOrgano") else None
            tipo = _tipo_organo(organo) if organo else None
            ruolo = "componente" if tipo_src == "membro" else (ruolo_src or "").lower() or None
        incarichi.append({
            "id": "camera_" + _id_hash(r["deputato"], tipo_src, r.get("organo") or r.get("gruppo"), ruolo, r.get("inizio")),
            "persona_uri": r["deputato"], "tipo": tipo, "organo": organo, "ruolo": ruolo,
            "data_inizio": data_iso(r.get("inizio")), "data_fine": data_iso(r.get("fine")),
            "fonte_id": fonte, "fonte_uri": _uri_fonte(r["incarico"], r["deputato"]),
        })

    return {"persone": persone, "mandati": mandati, "gruppi": gruppi, "denominazioni": denominazioni,
            "adesioni": adesioni, "incarichi": incarichi, "id_gruppo": id_gruppo}


# ---------- Senato ---------------------------------------------------------

def _tipo_mandato_senato(tipo: str | None) -> str | None:
    t = (tipo or "").lower()
    if t.startswith("elettivo"):
        return "elettivo"
    if t.startswith("di diritto"):
        return "di_diritto"
    if t.startswith("a vita"):
        return "a_vita"
    return None


def _sistema_senato(tipo: str | None) -> str | None:
    t = (tipo or "").lower()
    if "estero" in t or "estere" in t:
        return "estero"
    if "uninominale" in t:
        return "uninominale"
    if "proporzionale" in t:
        return "plurinominale"
    return None


def _valida_nella_xix(inizio: date, fine: date | None) -> bool:
    return fine is None or fine >= config.DATA_INIZIO_LEGISLATURA


def _denominazione_al(denominazioni: list[dict], giorno: date) -> dict | None:
    for d in denominazioni:
        if d["data_inizio"] <= giorno and (d["data_fine"] is None or giorno <= d["data_fine"]):
            return d
    return None


def _tipo_commissione_senato(titolo: str, categoria: str | None) -> str:
    c = (categoria or "").lower()
    if c.startswith("giunte"):
        return "giunta"
    if c.startswith("commissioni"):
        return "commissione"
    t = titolo.lower()
    if t.startswith("giunta"):
        return "giunta"
    if t.startswith("commissione") or t.startswith("sottocommissione"):
        return "commissione"
    return "altro"


# Campi delle righe di senatori.rq (una riga per mandato): con più valori nella fonte quelli anagrafici diventano NULL
# («Dato non disponibile», nessun valore scelto); quelli che identificano la persona o il mandato fermano il caricamento.
CAMPI_SENATO_NULL_SE_DIVERSI = ("genere", "dataNascita", "cittaNascita", "foto")


class ValoriMultipliError(ValueError):
    """La fonte pubblica più valori per un campo che identifica la persona o il mandato."""


def unisci_righe_mandato_senato(righe: list[dict]) -> tuple[list[dict], list[str]]:
    """Una riga per mandato. Più righe per lo stesso mandato (es. due date di nascita per la stessa senatrice,
    S_19_32598_1 dal 16/11/2026) vengono unite: valori uguali restano, per i campi di CAMPI_SENATO_NULL_SE_DIVERSI
    valori diversi diventano NULL con un avviso; per gli altri campi valori diversi fermano il caricamento.
    Decisione della redazione del 16/11/2026 (NOTTE-DOM). Restituisce (righe, avvisi)."""
    per_mandato: dict[str, list[dict]] = defaultdict(list)
    for r in righe:
        per_mandato[r["mandato"]].append(r)
    out, avvisi = [], []
    for mandato, gruppo in per_mandato.items():
        if len(gruppo) == 1:
            out.append(gruppo[0])
            continue
        unita: dict = {}
        for k in sorted(set().union(*gruppo)):
            valori = {r.get(k) for r in gruppo}
            if len(valori) == 1:
                unita[k] = valori.pop()
            elif k in CAMPI_SENATO_NULL_SE_DIVERSI:
                unita[k] = None
                avvisi.append(f"senato: {gruppo[0]['senatore']} ({coda_uri(mandato)}): più valori per {k} nella fonte "
                              f"{sorted(str(v) for v in valori)}: campo NULL")
            else:
                raise ValoriMultipliError(f"senato: più valori per {k} nel mandato {mandato}: "
                                          f"{sorted(str(v) for v in valori)}")
        out.append(unita)
    return out, avvisi


def normalizza_senato(raw: dict[str, list[dict]]) -> dict[str, list[dict]]:
    fonte = FONTE["senato"]
    persone, mandati, viste = [], [], set()
    righe_mandati, avvisi = unisci_righe_mandato_senato(raw["mandati"])
    for a in avvisi:
        log.warning(a)
    for r in righe_mandati:
        uri = r["senatore"]
        if uri not in viste:
            viste.add(uri)
            persone.append({
                "uri": uri, "nome": nome_proprio(r["nome"]), "cognome": nome_proprio(r["cognome"]),
                "nome_fonte": r["nome"], "cognome_fonte": r["cognome"],
                "genere": _genere(r.get("genere")), "data_nascita": data_iso(r.get("dataNascita")),
                "luogo_nascita": r.get("cittaNascita"), "foto_url": r.get("foto"),
                "uri_camera": None, "uri_senato": uri, "fonte_id": fonte, "fonte_uri": uri,
            })
        mandati.append({
            "id": f"senato_{coda_uri(r['mandato'])}", "persona_uri": uri, "ramo": "senato",
            "tipo": _tipo_mandato_senato(r.get("tipoMandato")),
            "data_inizio": data_iso(r["inizio"]), "data_fine": data_iso(r.get("fine")),
            "motivo_fine": r.get("tipoFine"), "circoscrizione": r.get("regione"), "collegio": None,
            "sistema": _sistema_senato(r.get("tipoElezione")), "lista_elezione": None,
            "fonte_id": fonte, "fonte_uri": r["mandato"],
        })

    # gruppi con almeno un'adesione XIX; denominazioni valide nella XIX
    uri_gruppi = sorted({r["gruppo"] for r in raw["adesioni"]})
    den_per_gruppo: dict[str, list[dict]] = defaultdict(list)
    for r in raw["gruppi"]:
        den_per_gruppo[r["gruppo"]].append({
            "nome": r["titolo"], "sigla": r.get("titoloBreve"),
            "data_inizio": data_iso(r["inizio"]), "data_fine": data_iso(r.get("fine")),
        })
    gruppi, denominazioni, id_gruppo = [], [], {}
    for uri in uri_gruppi:
        gid = f"senato_gr{coda_uri(uri)}"
        id_gruppo[uri] = gid
        tutte = sorted(den_per_gruppo.get(uri, []), key=lambda d: d["data_inizio"])
        xix = [d for d in tutte if _valida_nella_xix(d["data_inizio"], d["data_fine"])]
        ultima = xix[-1] if xix else None
        gruppi.append({
            "id": gid, "ramo": "senato", "nome_ufficiale": ultima["nome"] if ultima else None,
            "sigla": ultima["sigla"] if ultima else None,
            "data_inizio": tutte[0]["data_inizio"] if tutte else None,
            "data_fine": tutte[-1]["data_fine"] if tutte else None,
            "fonte_id": fonte, "fonte_uri": uri,
        })
        for d in xix:
            denominazioni.append({"gruppo_id": gid, **d, "fonte_id": fonte, "fonte_uri": uri})
    den_xix = defaultdict(list)
    for d in denominazioni:
        den_xix[d["gruppo_id"]].append(d)

    adesioni, incarichi = [], []
    for r in raw["adesioni"]:
        inizio, fine = data_iso(r["inizio"]), data_iso(r.get("fine"))
        adesioni.append({"persona_uri": r["senatore"], "gruppo_uri": r["gruppo"], "componente": None,
                         "data_inizio": inizio, "data_fine": fine, "fonte_id": fonte, "fonte_uri": r["senatore"]})
        carica = (r.get("carica") or "").strip().lower()
        if carica and carica != "membro":
            gid = id_gruppo[r["gruppo"]]
            d = _denominazione_al(den_xix[gid], inizio)
            incarichi.append({
                "id": "senato_" + _id_hash(r["senatore"], "gruppo", r["gruppo"], carica, inizio),
                "persona_uri": r["senatore"],
                "tipo": "presidenza_gruppo" if carica in RUOLI_PRESIDENZA_GRUPPO else "altro",
                "organo": (d or {}).get("nome") or next(g["nome_ufficiale"] for g in gruppi if g["id"] == gid),
                "ruolo": carica, "data_inizio": inizio, "data_fine": fine,
                "fonte_id": fonte, "fonte_uri": r["senatore"],
            })

    den_comm: dict[str, list[dict]] = defaultdict(list)
    for r in raw["commissioni_denominazioni"]:
        den_comm[r["commissione"]].append({
            "titolo": r["titolo"], "breve": r.get("titoloBreve"), "categoria": r.get("categoria"),
            "data_inizio": data_iso(r["inizio"]), "data_fine": data_iso(r.get("fine")),
        })
    for r in raw["commissioni"]:
        inizio = data_iso(r["inizio"])
        d = _denominazione_al(den_comm.get(r["commissione"], []), inizio)
        organo = None
        if d:
            organo = d["titolo"] if not d["breve"] or d["breve"] in d["titolo"] else f"{d['titolo']} ({d['breve']})"
        carica = (r.get("carica") or "").strip().lower() or None
        incarichi.append({
            "id": "senato_" + _id_hash(r["senatore"], "commissione", r["commissione"], carica, inizio),
            "persona_uri": r["senatore"],
            "tipo": _tipo_commissione_senato(d["titolo"], d["categoria"]) if d else None,
            "organo": organo, "ruolo": "componente" if carica == "membro" else carica,
            "data_inizio": inizio, "data_fine": data_iso(r.get("fine")),
            "fonte_id": fonte, "fonte_uri": r["commissione"],
        })

    return {"persone": persone, "mandati": mandati, "gruppi": gruppi, "denominazioni": denominazioni,
            "adesioni": adesioni, "incarichi": incarichi, "id_gruppo": id_gruppo}


# ---------- Governo (dalla Camera) -----------------------------------------

def ruolo_governo(etichetta: str | None) -> str | None:
    """Ruolo da rdfs:label del membro di governo ('Vice Ministra dell'Ambiente ...' -> 'viceministro')."""
    e = (etichetta or "").strip().lower()
    if e.startswith("presidente del consiglio"):
        return "presidente del consiglio"
    if e.startswith("vicepresidente del consiglio"):
        return "vicepresidente del consiglio"
    if e.startswith("vice ministr") or e.startswith("viceministr"):
        return "viceministro"
    if e.startswith("sottosegretari"):
        return "sottosegretario"
    if e.startswith("ministr"):
        return "ministro"
    return None


def normalizza_governo(raw: list[dict], persone_db: list[dict]) -> tuple[list[dict], list[dict]]:
    """Incarichi di governo per le persone già in `persona`. Restituisce (incarichi, scartati).

    Aggancio, in ordine: (1) persona Camera p<id> -> deputato d<id>_19; (2) nome, cognome e data
    di nascita; (3) se la Camera registra un mandato Senato XIX della persona, il senatore con lo
    stesso cognome (unico, oppure unico anche per nome). Nessun aggancio per somiglianza.
    """
    per_uri_camera = {p["uri_camera"]: p["id"] for p in persone_db if p["uri_camera"]}
    per_chiave: dict[tuple, list[str]] = defaultdict(list)
    senatori_per_cognome: dict[str, list[dict]] = defaultdict(list)
    for p in persone_db:
        per_chiave[chiave_persona(p["nome"], p["cognome"], p["data_nascita"])].append(p["id"])
        if p["uri_senato"]:
            senatori_per_cognome[chiave_testo(p["cognome"])].append(p)
    incarichi, scartati = [], []
    for r in raw:
        m = re.search(r"/p(\d+)$", r["persona"])
        pid = per_uri_camera.get(f"http://dati.camera.it/ocd/deputato.rdf/d{m.group(1)}_19") if m else None
        if pid is None and r.get("dataNascita"):
            cand = per_chiave.get(chiave_persona(r.get("nome"), r.get("cognome"), data_iso(r["dataNascita"])), [])
            pid = cand[0] if len(cand) == 1 else None
        if pid is None and r.get("mandatoSenato19"):
            cand = senatori_per_cognome.get(chiave_testo(r.get("cognome")), [])
            if len(cand) > 1:
                cand = [p for p in cand if chiave_testo(p["nome"]) == chiave_testo(r.get("nome"))]
            if not cand and r.get("cognome") and r.get("nome"):
                # S5-01: la Camera registra a volte solo la prima parte di un cognome composto (p200012 «ALBERTI»,
                # al Senato «ALBERTI CASELLATI»). Con il mandato Senato XIX: stesso nome e cognome Senato che inizia con
                # il cognome Camera come parola intera; aggancio solo se il senatore è unico.
                cand = [p for lista in senatori_per_cognome.values() for p in lista
                        if len(p["cognome"].split()) > 1 and chiave_testo(p["cognome"].split()[0]) == chiave_testo(r["cognome"])
                        and chiave_testo(p["nome"]) == chiave_testo(r["nome"])]
            pid = cand[0]["id"] if len(cand) == 1 else None
            if pid:
                log.info("governo: %s %s agganciato al senatore %s tramite il mandato Senato XIX",
                         r.get("nome"), r.get("cognome"), pid)
        if pid is None:
            scartati.append(r)
            continue
        incarichi.append({
            "id": f"governo_{coda_uri(r['membro'])}", "persona_id": pid, "tipo": "governo",
            # se l'organo non ha titolo nella fonte, si usa l'etichetta dell'incarico senza la data
            "organo": r.get("nomeOrgano") or (_DATA_IN_CODA.sub("", r["etichetta"]).strip() if r.get("etichetta") else None),
            "ruolo": ruolo_governo(r.get("etichetta")),
            "data_inizio": data_iso(r.get("inizio")), "data_fine": data_iso(r.get("fine")),
            "fonte_id": FONTE["camera"], "fonte_uri": r["membro"],
        })
    return incarichi, scartati


# ---------- Identità delle persone -----------------------------------------

def assegna_id_persone(persone: list[dict], ramo: str, esistenti: list[dict]) -> dict[str, str]:
    """URI di fonte -> id persona. Riusa gli id esistenti (per URI del ramo o per nome, cognome
    e data di nascita se la persona viene dall'altro ramo); ai nuovi omonimi aggiunge l'anno di nascita.
    """
    col_uri = f"uri_{ramo}"
    per_uri = {p[col_uri]: p["id"] for p in esistenti if p.get(col_uri)}
    per_chiave = {chiave_persona(p["nome"], p["cognome"], p["data_nascita"]): p["id"] for p in esistenti}
    usati = {p["id"] for p in esistenti}

    mappa, nuove = {}, []
    for p in persone:
        pid = per_uri.get(p["uri"]) or per_chiave.get(chiave_persona(p["nome"], p["cognome"], p["data_nascita"]))
        if pid:
            mappa[p["uri"]] = pid
        else:
            nuove.append(p)

    per_slug: dict[str, list[dict]] = defaultdict(list)
    for p in nuove:
        per_slug[slug(p["nome"], p["cognome"])].append(p)
    for base, gruppo in per_slug.items():
        if len(gruppo) == 1 and base not in usati:
            mappa[gruppo[0]["uri"]] = base
            usati.add(base)
            continue
        for p in gruppo:
            if p["data_nascita"] is None:
                raise ValueError(f"omonimia su {base!r} senza data di nascita per {p['uri']}: id non assegnabile")
            pid = f"{base}-{p['data_nascita'].year}"
            if pid in usati:
                raise ValueError(f"omonimia su {base!r} non risolta dall'anno di nascita ({p['uri']})")
            mappa[p["uri"]] = pid
            usati.add(pid)
            log.warning("omonimia: %s -> %s", p["uri"], pid)
    return mappa


# ---------- Mappature editoriali: integrazioni e correzioni ----------------

FILE_INTEGRAZIONI = "adesioni_integrazioni.csv"
FILE_CORREZIONI_NOMI = "correzioni_nomi.csv"  # solo il file approvato; la .bozza.csv non si applica
DOMINI_UFFICIALI = ("https://www.camera.it/", "https://www.senato.it/", "https://documenti.camera.it/",
                    "http://dati.camera.it/", "https://dati.camera.it/", "http://dati.senato.it/", "https://dati.senato.it/")


def _leggi_mappatura(nome: str) -> list[dict]:
    path = config.MAPPATURE_DIR / nome
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return [{k: (v or "").strip() or None for k, v in r.items()} for r in csv.DictReader(f)
                if any((v or "").strip() for v in r.values())]


def leggi_integrazioni() -> list[dict]:
    return _leggi_mappatura(FILE_INTEGRAZIONI)


def integrazioni_adesioni(righe: list[dict], ramo: str, persone: set[str], gruppi: set[str],
                          adesioni_fonte: list[dict]) -> list[dict]:
    """Adesioni da data/mappature/adesioni_integrazioni.csv per i gruppi di questo ramo (D-36).

    Ogni riga deve citare una pagina ufficiale (camera.it o senato.it) e non sovrapporsi a
    un'adesione già pubblicata: un errore ferma il caricamento, non si scarta in silenzio.
    """
    out = []
    for r in righe:
        if r.get("gruppo_id") not in gruppi:
            if not (r.get("gruppo_id") or "").startswith(("camera_", "senato_")):
                raise ValueError(f"{FILE_INTEGRAZIONI}: gruppo sconosciuto {r.get('gruppo_id')!r}")
            if r["gruppo_id"].startswith(f"{ramo}_"):
                raise ValueError(f"{FILE_INTEGRAZIONI}: gruppo {r['gruppo_id']!r} non presente nella fonte")
            continue
        if r.get("persona_id") not in persone:
            raise ValueError(f"{FILE_INTEGRAZIONI}: persona {r.get('persona_id')!r} senza mandato {ramo}")
        if not r.get("data_inizio"):
            raise ValueError(f"{FILE_INTEGRAZIONI}: data_inizio mancante per {r['persona_id']}")
        if not (r.get("fonte_uri") or "").startswith(DOMINI_UFFICIALI):
            raise ValueError(f"{FILE_INTEGRAZIONI}: {r['persona_id']} senza fonte ufficiale (fonte_uri {r.get('fonte_uri')!r})")
        a = {"persona_id": r["persona_id"], "gruppo_id": r["gruppo_id"], "componente": r.get("componente"),
             "data_inizio": date.fromisoformat(r["data_inizio"]),
             "data_fine": date.fromisoformat(r["data_fine"]) if r.get("data_fine") else None,
             "fonte_id": "manuale", "fonte_uri": r["fonte_uri"]}
        for f in adesioni_fonte:
            if (f["persona_id"] == a["persona_id"] and f["data_inizio"] <= (a["data_fine"] or date.max)
                    and a["data_inizio"] <= (f["data_fine"] or date.max)):
                raise ValueError(f"{FILE_INTEGRAZIONI}: l'integrazione {a} si sovrappone a un'adesione della fonte {f}")
        out.append(a)
    if out:
        log.info("%s: %d adesioni integrate da %s", ramo, len(out), FILE_INTEGRAZIONI)
    return out


def applica_correzioni_nomi(con: duckdb.DuckDBPyConnection) -> int:
    """Applica correzioni_nomi.csv (approvato) a persona.nome/cognome; il valore di fonte resta in
    nome_fonte/cognome_fonte. Una correzione vale solo se `valore_fonte` coincide ancora con la fonte."""
    applicate = 0
    for r in _leggi_mappatura(FILE_CORREZIONI_NOMI):
        campo = r.get("campo")
        if campo not in ("nome", "cognome"):
            raise ValueError(f"{FILE_CORREZIONI_NOMI}: campo non valido {campo!r}")
        esiste = con.execute("SELECT count(*) FROM persona WHERE id = ?", [r["persona_id"]]).fetchone()[0]
        if not esiste:
            continue  # persona dell'altro ramo, non ancora caricata
        # niente UPDATE ... RETURNING: in DuckDB fallisce sulle righe referenziate da FK
        coincide = con.execute(f"SELECT count(*) FROM persona WHERE id = ? AND {campo}_fonte = ?",
                               [r["persona_id"], r["valore_fonte"]]).fetchone()[0]
        if coincide:
            con.execute(f"UPDATE persona SET {campo} = ? WHERE id = ?", [r["valore_corretto"], r["persona_id"]])
            applicate += 1
        else:
            log.warning("%s: %s.%s non corretto, la fonte non vale più %r", FILE_CORREZIONI_NOMI,
                        r["persona_id"], campo, r["valore_fonte"])
    return applicate


# ---------- Caricamento ----------------------------------------------------

def _righe(con: duckdb.DuckDBPyConnection, sql: str, params: list | None = None) -> list[dict]:
    cur = con.execute(sql, params or [])
    nomi = [d[0] for d in cur.description]
    return [dict(zip(nomi, r)) for r in cur.fetchall()]


def _inserisci(con: duckdb.DuckDBPyConnection, tabella: str, righe: list[dict], upsert_su: str | None = None,
               aggiorna: list[str] | None = None) -> None:
    if not righe:
        return
    colonne = COLONNE[tabella]
    sql = f"INSERT INTO {tabella} ({', '.join(colonne)}) VALUES ({', '.join('?' * len(colonne))})"
    if upsert_su:
        # Mai aggiornare una colonna con FK (fonte_id): DuckDB la tratta come cancellazione +
        # inserimento e fallisce se la riga è già referenziata (es. persona con incarichi).
        aggiorna = [c for c in aggiorna if c != "fonte_id"]
        sql += f" ON CONFLICT ({upsert_su}) DO UPDATE SET " + ", ".join(f"{c} = excluded.{c}" for c in aggiorna)
    con.executemany(sql, [[r.get(c) for c in colonne] for r in righe])


def _verifica_obbligatori(tabella: str, righe: list[dict], campi: list[str]) -> list[dict]:
    """Scarta (con log) le righe a cui manca un campo NOT NULL: meglio una riga in meno che un valore inventato."""
    buone = [r for r in righe if all(r.get(c) is not None for c in campi)]
    for r in righe:
        if r not in buone:
            log.warning("%s: riga scartata, mancano %s: %s", tabella, [c for c in campi if r.get(c) is None], r)
    return buone


def carica_ramo(con: duckdb.DuckDBPyConnection, ramo: str, dati: dict[str, list[dict]]) -> dict[str, int]:
    """Carica l'anagrafica normalizzata di un ramo. Idempotente."""
    esistenti = _righe(con, "SELECT id, nome, cognome, data_nascita, uri_camera, uri_senato, fonte_id FROM persona")
    mappa = assegna_id_persone(dati["persone"], ramo, esistenti)
    fonte_esistente = {p["id"]: p["fonte_id"] for p in esistenti}
    col_uri = f"uri_{ramo}"
    altro_uri = "uri_senato" if ramo == "camera" else "uri_camera"

    # Una persona creata dall'altro ramo resta com'è: si aggiungono solo l'URI di questo ramo e i
    # campi che le mancano. Le altre si aggiornano (upsert), senza toccare l'URI dell'altro ramo.
    persone_nuove, persone_altro_ramo = [], []
    for p in dati["persone"]:
        riga = {**p, "id": mappa[p["uri"]]}
        if riga["id"] in fonte_esistente and fonte_esistente[riga["id"]] != FONTE[ramo]:
            persone_altro_ramo.append(riga)
        else:
            persone_nuove.append(riga)

    def con_persona(righe: list[dict]) -> list[dict]:
        return [{**r, "persona_id": mappa[r["persona_uri"]]} for r in righe]

    def con_gruppo(righe: list[dict]) -> list[dict]:
        return [{**r, "gruppo_id": dati["id_gruppo"][r["gruppo_uri"]]} for r in righe]

    mandati = _verifica_obbligatori("mandato", con_persona(dati["mandati"]), ["data_inizio"])
    adesioni_fonte = _verifica_obbligatori("adesione_gruppo", con_gruppo(con_persona(dati["adesioni"])), ["data_inizio"])
    integrazioni = integrazioni_adesioni(leggi_integrazioni(), ramo, set(mappa.values()),
                                         {g["id"] for g in dati["gruppi"]}, adesioni_fonte)
    adesioni = normalizza_cambi(fondi_adesioni(adesioni_fonte + integrazioni))
    incarichi = _verifica_obbligatori("incarico", con_persona(dati["incarichi"]), ["tipo", "organo"])
    gruppi = _verifica_obbligatori("gruppo", dati["gruppi"], ["nome_ufficiale"])

    # Prima si cancellano i figli del ramo, in una transazione a sé: DuckDB non permette di
    # aggiornare un padre nella stessa transazione in cui se ne cancellano i figli (D-18).
    gruppi_ramo = "SELECT id FROM gruppo WHERE ramo = ?"
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute(f"DELETE FROM adesione_gruppo WHERE gruppo_id IN ({gruppi_ramo})", [ramo])
        con.execute(f"DELETE FROM gruppo_denominazione WHERE gruppo_id IN ({gruppi_ramo})", [ramo])
        con.execute("DELETE FROM mandato WHERE ramo = ?", [ramo])
        con.execute("DELETE FROM incarico WHERE starts_with(id, ?)", [f"{ramo}_"])
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise

    con.execute("BEGIN TRANSACTION")
    try:
        _inserisci(con, "persona", persone_nuove, "id", [c for c in COLONNE["persona"][1:] if c != altro_uri])
        for p in persone_altro_ramo:
            con.execute(
                f"UPDATE persona SET {col_uri} = ?, foto_url = coalesce(foto_url, ?), "
                "luogo_nascita = coalesce(luogo_nascita, ?), genere = coalesce(genere, ?) WHERE id = ?",
                [p["uri"], p["foto_url"], p["luogo_nascita"], p["genere"], p["id"]],
            )
            log.info("persona in entrambi i rami: %s", p["id"])
        _inserisci(con, "gruppo", gruppi, "id", COLONNE["gruppo"][1:])
        _inserisci(con, "gruppo_denominazione", dati["denominazioni"])
        _inserisci(con, "mandato", mandati)
        _inserisci(con, "adesione_gruppo", adesioni)
        _inserisci(con, "incarico", incarichi)
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise

    conteggi = {
        "persone": len(dati["persone"]), "mandati": len(mandati), "gruppi": len(gruppi),
        "denominazioni": len(dati["denominazioni"]), "adesioni": len(adesioni), "incarichi": len(incarichi),
        "integrazioni": len(integrazioni),
    }
    log.info("%s: %s", ramo, ", ".join(f"{k}={v}" for k, v in conteggi.items()))
    applica_correzioni_nomi(con)
    return conteggi


def carica_governo(con: duckdb.DuckDBPyConnection, raw: list[dict]) -> dict[str, int]:
    """Ricarica gli incarichi di governo per tutte le persone presenti. Idempotente."""
    persone = _righe(con, "SELECT id, nome, cognome, data_nascita, uri_camera, uri_senato FROM persona")
    incarichi, scartati = normalizza_governo(raw, persone)
    incarichi = _verifica_obbligatori("incarico", incarichi, ["organo"])
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute("DELETE FROM incarico WHERE tipo = 'governo'")
        _inserisci(con, "incarico", incarichi)
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    log.info("governo: %d incarichi di parlamentari, %d righe di non parlamentari (o non ancora caricati) escluse",
             len(incarichi), len(scartati))
    return {"incarichi_governo": len(incarichi), "esclusi": len(scartati)}
