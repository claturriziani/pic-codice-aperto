"""Classificazione dei tipi di votazione (T2.2): regole dichiarative, in ordine, con nome e condizione.

- Camera: campi strutturati della fonte (`dc:type`, `ocd:richiestaFiducia`), più la formula ufficiale delle
  mozioni di sfiducia ("presentata a norma dell'articolo 115, comma 3, del Regolamento").
- Senato: `osr:tipoVotazione` per verifiche del numero legale e controprove, poi il testo di `rdfs:label`.
- Prima regola che si applica = tipo; la regola usata si salva in `classificazione_votazione.regola`.

Per D-39 (senza applicarla: `is_principale` non si tocca) si salvano anche l'oggetto su cui è posta la fiducia
e la categoria della votazione rispetto alla regola, con il tipo dell'atto collegato in T2.1 (`votazione_atto`,
collegamenti `fonte` e `numero_oggetto`, D-57).
"""

from __future__ import annotations

import csv
import html
import logging
import re
from dataclasses import dataclass
from typing import Callable

import duckdb

import config

log = logging.getLogger("classify_votazioni")


def normalizza(oggetto: str | None) -> str:
    """Oggetto in minuscolo, senza entità HTML (anche doppie) e con gli spazi compattati."""
    t = html.unescape(html.unescape(oggetto or "")).lower()
    return re.sub(r"\s+", " ", t).strip()


@dataclass(frozen=True)
class Regola:
    nome: str
    ramo: str                                   # 'camera' | 'senato'
    condizione: Callable[[dict], bool]          # riceve la votazione con `o` = oggetto normalizzato
    tipo: str | Callable[[dict], str]
    descrizione: str


def fiducie_da_resoconto() -> set[str]:
    """Id delle votazioni che il resoconto stenografico ufficiale dichiara questione di fiducia
    (`data/mappature/fiducie_da_resoconto.csv`, mappatura editoriale verificata dalla redazione)."""
    path = config.FIDUCIE_DA_RESOCONTO_CSV
    if not path.exists():
        return set()
    with open(path, encoding="utf-8", newline="") as f:
        return {r["votazione_id"] for r in csv.DictReader(f) if r.get("votazione_id")}


def _re(pattern: str) -> Callable[[dict], bool]:
    rx = re.compile(pattern)
    return lambda v: bool(rx.search(v["o"]))


SFIDUCIA_COMMA3 = "articolo 115, comma 3, del regolamento"


def tipo_da_oggetto_camera(o: str) -> str:
    """D-59: tipo delle votazioni con dc:type 'Finale atto Camera' e flag finale 0, dall'oggetto ufficiale
    (es. "Votazione Doc. XXI – Emendamento 3.4 …", "Votazione Doc. XXI – Articolo 5")."""
    if re.search(r"emendament|articolo aggiuntivo|articoli aggiuntivi", o):
        return "emendamento"
    if re.search(r"–\s*articolo\b", o):
        return "articolo"
    if "ordine del gio" in o:
        return "odg"
    return "altro"


# prefisso facoltativo del Senato "DDL n. 1234-bis." / "Disegno di legge n. 1184-bis-B."
_DDL = r"^(?:(?:ddl|disegn[oi] di legge)\.?\s*(?:n\.?\s*)?[\w-]+\.?\s*)?"

REGOLE: list[Regola] = [
    # ---------- Camera ----------
    Regola("camera_openpolis_d27", "camera", lambda v: v["fonte_id"] == "openpolis",
           lambda v: v["tipo_attuale"],
           "votazioni con voti Openpolis (D-27, D-44): tipo assegnato al caricamento, invariato"),
    Regola("camera_tipi_multipli", "camera", lambda v: " | " in (v["tipo_fonte"] or ""), "altro",
           "più dc:type sulla stessa votazione (seduta 385 e 388): 'altro', valori in tipo_fonte (D-43)"),
    Regola("camera_sfiducia_art115", "camera",
           lambda v: v["tipo_fonte"] == "Mozione" and bool(v["fiducia_fonte"])
           and (SFIDUCIA_COMMA3 in v["o"] or bool(re.search(r"\bsfiducia\b", v["o"]))), "sfiducia",
           "mozione con ocd:richiestaFiducia: di sfiducia al Governo ('sfiducia' nell'oggetto, art. 115, comma 1, "
           "Reg. Camera) o per le dimissioni di un Ministro ('presentata a norma dell'articolo 115, comma 3, del "
           "Regolamento'), D-60"),
    Regola("camera_fiducia_flag", "camera", lambda v: bool(v["fiducia_fonte"]), "fiducia",
           "ocd:richiestaFiducia = 1"),
    Regola("camera_finale_senza_flag", "camera",
           lambda v: v["tipo_fonte"] == "Finale atto Camera" and v["finale_fonte"] is False,
           lambda v: tipo_da_oggetto_camera(v["o"]),
           "dc:type 'Finale atto Camera' con ocd:votazioneFinale = 0: tipo dall'oggetto ufficiale (emendamento, "
           "articolo, ordine del giorno, altrimenti 'altro'), D-59"),
    Regola("camera_dc_type", "camera", lambda v: v["tipo_fonte"] in config.TIPI_CAMERA,
           lambda v: config.TIPI_CAMERA[v["tipo_fonte"]], "dc:type della votazione (config.TIPI_CAMERA)"),
    # ---------- Senato ----------
    Regola("fiducia_da_resoconto", "senato", lambda v: v["id"] in fiducie_da_resoconto(), "fiducia",
           "il resoconto stenografico ufficiale riporta la questione di fiducia (data/mappature/fiducie_da_resoconto.csv); "
           "nessuna inferenza dalla forma dell'oggetto"),
    Regola("senato_openpolis_d61", "senato", lambda v: v["fonte_id"] == "openpolis",
           lambda v: v["tipo_attuale"],
           "votazioni con voti Openpolis (D-61): tipo assegnato al caricamento, invariato"),
    Regola("senato_tipo_votazione", "senato",
           lambda v: config.TIPI_VOTAZIONE_SENATO.get(v["tipo_fonte"], ("", "altro"))[1] != "altro",
           lambda v: config.TIPI_VOTAZIONE_SENATO[v["tipo_fonte"]][1],
           "osr:tipoVotazione 'verifica numero legale' o 'controprova' (D-43)"),
    Regola("senato_annullata", "senato", _re(r"\bannullat"), "altro", "votazione annullata"),
    Regola("senato_sfiducia", "senato", _re(r"\bsfiducia\b"), "sfiducia", "'sfiducia' nell'oggetto"),
    Regola("senato_fiducia", "senato", _re(r"\bfiducia\b"), "fiducia", "'fiducia' nell'oggetto"),
    Regola("senato_finale", "senato", _re(r"votazione finale"), "finale",
           "'votazione finale' nell'oggetto (anche 'Mozione …. Votazione finale', come il dc:type della Camera)"),
    Regola("senato_odg_su_mozione", "senato", _re(r"^mozion.*\bodg\s*g\d"), "odg",
           "ordine del giorno su una mozione ('Mozione n. …. ODG G1, …')"),
    Regola("senato_mozione", "senato", _re(r"^mozion"), "mozione", "oggetto che inizia con 'Mozione'"),
    Regola("senato_pregiudiziale", "senato", _re(r"pr?egiudizial"), "pregiudiziale", "questione pregiudiziale"),
    Regola("senato_procedurale", "senato",
           _re(r"sospensiv|non passare (?:all.|ad )\s*esame|chiusura della discussione|rinvio in commissione"
               r"|non all.ordine del giorno"),
           "procedurale", "questione sospensiva, non passaggio agli articoli, chiusura della discussione, rinvio, "
           "discussione di argomenti non all'ordine del giorno (art. 56, comma 4, Reg. Senato)"),
    Regola("senato_emendamento", "senato", _re(_DDL + r"(?:emm?\.?\s*\d|em\.|subem)"), "emendamento",
           "oggetto che inizia con 'Em.'/'Emm.' (anche dopo 'DDL n. …')"),
    Regola("senato_articolo", "senato", _re(_DDL + r"(?:mantenimento\s+)?(?:articolo|art\.)\s*\d"), "articolo",
           "oggetto che inizia con 'Articolo N' o 'Mantenimento articolo N' (anche dopo 'DDL n. …')"),
    Regola("senato_odg", "senato", _re(_DDL + r"(?:odg\b|ordine del giorno)"), "odg",
           "oggetto che inizia con 'ODG' o 'Ordine del giorno'"),
    Regola("senato_risoluzione", "senato", _re(r"risoluz|risol\.|prop\.?\s*ris"), "risoluzione",
           "proposte di risoluzione (comunicazioni del Governo, relazioni)"),
    Regola("senato_coordinamento", "senato", _re(r"coord(?:inamento)?\.?\s*\d|proposta di co(?:o)?rdinamento"), "altro",
           "proposta di coordinamento"),
    Regola("senato_giunta_e_atti_interni", "senato",
           _re(r"giunta|stralcio|elezione|dimissioni|bilancio interno|rendiconto|costituzione in giudizio|"
               r"nota di variazion"),
           "altro", "proposte e relazioni della Giunta, stralci, elezioni, dimissioni, bilancio e rendiconto del Senato, "
           "costituzione in giudizio, note di variazione"),
]
REGOLA_DEFAULT = "nessuna_regola"


def classifica(v: dict) -> tuple[str, str]:
    """(tipo, nome della regola). Nessuna regola = ('altro', 'nessuna_regola')."""
    v = {**v, "o": normalizza(v.get("oggetto")), "id": v.get("id")}
    for r in REGOLE:
        if r.ramo == v["ramo"] and r.condizione(v):
            return (r.tipo(v) if callable(r.tipo) else r.tipo), r.nome
    return "altro", REGOLA_DEFAULT


def oggetto_fiducia(v: dict, tipo: str) -> str | None:
    """Su cosa è posta la fiducia, dove la fonte lo dice: 'articolo_unico', 'articolo', 'emendamento',
    'governo' (fiducia iniziale al governo); NULL se la fonte non lo indica."""
    if tipo != "fiducia":
        return None
    if v.get("id") in fiducie_da_resoconto():
        return "emendamento"  # data/mappature/fiducie_da_resoconto.csv: il resoconto la riferisce all'emendamento
    o = normalizza(v.get("oggetto"))
    if "articolo unico" in o:
        return "articolo_unico"
    if v["ramo"] == "camera" and v.get("tipo_fonte") == "Emendamento" or re.search(r"\bem\.\s*\d", o):
        return "emendamento"
    if v["ramo"] == "camera" and v.get("tipo_fonte") == "Articolo" or re.search(r"\bart(?:icolo|\.)?\s*\d", o):
        return "articolo"
    if "mozione di fiducia" in o or "governo meloni" in o:
        return "governo"
    return None


# titolo ufficiale che inizia con "Ratifica ed esecuzione"; alla Camera il titolo può avere davanti il numero del
# Senato e le virgolette (es. 'S. 453. - "Ratifica ed esecuzione …"')
def sottotipo_sfiducia(v: dict, tipo: str) -> str | None:
    """D-60: 'sfiducia_governo' (Reg. Camera art. 115, comma 1) o 'dimissioni_ministro' (art. 115, comma 3), dal
    testo ufficiale dell'oggetto; NULL se l'oggetto non lo dice."""
    if tipo != "sfiducia":
        return None
    o = normalizza(v.get("oggetto"))
    if SFIDUCIA_COMMA3 in o or re.search(r"nei confronti del(?:la)? ministr|dimissioni d\w* ministr", o):
        return "dimissioni_ministro"
    if "articolo 115, comma 1" in o or re.search(r"sfiducia (?:al|nei confronti del) governo", o):
        return "sfiducia_governo"
    return None


RATIFICA = re.compile(r'^(?:[^"]*")?\s*ratifica ed esecuzione', re.I)


def categoria_d39(tipo: str, atto: dict | None) -> str | None:
    """Categoria rispetto alla regola D-39 (solo descrittiva, D-39 non si applica qui)."""
    if tipo in ("fiducia", "sfiducia"):
        return tipo
    if tipo != "finale":
        return None
    if not atto:
        return "finale_senza_atto"
    if atto["tipo"] == "dl_conversione":
        return "finale_conversione"
    if atto["tipo"] == "ddl_costituzionale":
        return "finale_costituzionale"
    if RATIFICA.search(atto["titolo"] or ""):
        return "finale_ratifica"
    return "finale_legge"


def esegui(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Classifica tutte le votazioni, ricrea `classificazione_votazione` e aggiorna `votazione.tipo`."""
    righe = con.execute(
        "SELECT id, ramo, oggetto, tipo_fonte, finale_fonte, fiducia_fonte, modalita, fonte_id, tipo FROM votazione"
    ).fetchall()
    # atto collegato (T2.1): uno per votazione; con più atti collegati si prende quello con id minore e si annota
    atti = {}
    for vid, atto_id, tipo, titolo, metodo, n in con.execute(
        """SELECT l.votazione_id, a.id, a.tipo, a.titolo, l.metodo, count(*) OVER (PARTITION BY l.votazione_id)
           FROM votazione_atto l JOIN atto a ON a.id = l.atto_id ORDER BY l.votazione_id, a.id""").fetchall():
        atti.setdefault(vid, {"id": atto_id, "tipo": tipo, "titolo": titolo, "metodo": metodo, "n_atti": n})
    out = []
    for vid, ramo, oggetto, tipo_fonte, finale_fonte, fiducia_fonte, modalita, fonte_id, tipo_attuale in righe:
        v = {"id": vid, "ramo": ramo, "oggetto": oggetto, "tipo_fonte": tipo_fonte, "finale_fonte": finale_fonte,
             "fiducia_fonte": fiducia_fonte, "modalita": modalita, "fonte_id": fonte_id, "tipo_attuale": tipo_attuale}
        tipo, regola = classifica(v)
        atto = atti.get(vid)
        out.append((vid, tipo, regola, oggetto_fiducia(v, tipo), categoria_d39(tipo, atto),
                    atto and atto["id"], atto and atto["tipo"], atto and atto["metodo"], atto and atto["n_atti"],
                    sottotipo_sfiducia(v, tipo)))
    con.execute("DELETE FROM classificazione_votazione")
    con.executemany("INSERT INTO classificazione_votazione VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", out)
    # tipo non è una colonna indicizzata: l'UPDATE è permesso anche se `voto` referenzia `votazione`
    con.execute("""UPDATE votazione v SET tipo = c.tipo FROM classificazione_votazione c
                   WHERE c.votazione_id = v.id AND v.tipo <> c.tipo""")
    conteggi = dict(con.execute("SELECT regola, count(*) FROM classificazione_votazione GROUP BY 1").fetchall())
    log.info("classificazione: %d votazioni; per regola: %s", len(out), conteggi)
    return conteggi
