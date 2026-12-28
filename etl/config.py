"""Configurazione centrale dell'ETL.

Endpoint e throttling si leggono da .env (con default sicuri); le soglie
metodologiche sono quelle di docs/04_METODOLOGIA.md e non vanno hardcoded altrove.
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    return float(value) if value not in (None, "") else default


# ---------- Nome del progetto (D-91) ---------------------------------------
# Unico punto da cui i testi del dataset aperto leggono il nome. Il sito ha la costante equivalente in
# web/src/lib/site.ts (PROGETTO). Nomi tecnici invariati: cartella locale, file del database, pacchetto Python.

PROGETTO_NOME = "Parlamento in chiaro"
PROGETTO_SIGLA = "PIC"
PROGETTO_URL = "https://www.parlamentoinchiaro.it"

# ---------- Percorsi -------------------------------------------------------

DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
MAPPATURE_DIR = DATA_DIR / "mappature"
DB_PATH = Path(os.getenv("CMR_DB_PATH", DATA_DIR / "chimirappresenta.duckdb"))
SCHEMA_PATH = ROOT / "db" / "schema.sql"

# ---------- Fonti SPARQL ---------------------------------------------------

SPARQL_ENDPOINTS = {
    "camera": os.getenv("CAMERA_SPARQL_URL", "https://dati.camera.it/sparql"),
    "senato": os.getenv("SENATO_SPARQL_URL", "https://dati.senato.it/sparql"),
}

# Secondi minimi tra due richieste alla stessa fonte (CLAUDE.md: Senato >= 2 s, Camera >= 1 s; Senato a 5 s dopo il ban WAF del 2026-10-18).
SPARQL_DELAY = {
    "camera": max(_env_float("CAMERA_SPARQL_DELAY", 1.0), 1.0),
    "senato": max(_env_float("SENATO_SPARQL_DELAY", 5.0), 5.0),
}

SPARQL_TIMEOUT = _env_float("SPARQL_TIMEOUT", 120.0)  # secondi per singola richiesta
SPARQL_MAX_RETRIES = int(os.getenv("SPARQL_MAX_RETRIES", "5"))
# Ban temporaneo del WAF del Senato (D-25): pausa lunga e ripresa, al massimo N volte.
WAF_PAUSA = _env_float("WAF_PAUSA", 600.0)  # secondi
WAF_MAX_PAUSE = int(os.getenv("WAF_MAX_PAUSE", "3"))
SPARQL_PAGE_SIZE = 5000
# Entrambi gli endpoint troncano in silenzio a 10000 righe: una risposta che arriva al
# tetto è un errore. Le pagine restano sotto il tetto, così una pagina piena non è ambigua.
SPARQL_SERVER_MAX_ROWS = 10000
SPARQL_MAX_PAGE_SIZE = SPARQL_SERVER_MAX_ROWS - 1

# Voti individuali: una query per giorno (o per seduta), mai per periodi lunghi.
VOTI_MAX_GIORNI_PER_QUERY = 1
# Voti individuali per seduta e blocchi di numeri di votazione (D-24): ~400 righe per votazione
# alla Camera, ~200 al Senato, quindi blocchi da ~8.000 righe, sotto il tetto di 10.000.
# D-179: al Senato 10 votazioni per blocco (circa 2.000 righe). Il 27 e 28/12/2026 i blocchi da 40 ricevevano 502 a ogni
# tentativo, quelli fino a 2.196 righe HTTP 200.
VOTI_BLOCCO = {"camera": 20, "senato": 10}
# D-179: attesa prima di dividere un blocco del Senato in errore 5xx: il 28/12/2026, subito dopo il 502, anche `ASK {}`
# riceveva HTTP 500, mentre 20 minuti dopo le altre query rispondevano.
VOTI_ATTESA_DIVISIONE = _env_float("VOTI_ATTESA_DIVISIONE", 60.0)  # secondi

USER_AGENT = "chimirappresenta-etl/0.1 (progetto non profit; dati aperti Camera e Senato)"

# ---------- Perimetro ------------------------------------------------------

LEGISLATURA = 19
DATA_INIZIO_LEGISLATURA = date(2022, 10, 13)
FUSO_ORARIO = "Europe/Rome"

# Seggi elettivi per ramo (Costituzione, artt. 56 e 57, dopo la riforma del 2020). I seggi
# vacanti si calcolano come differenza con i mandati elettivi in carica (doc 11, Emiciclo).
SEGGI_ELETTIVI = {"camera": 400, "senato": 200}
# Composizione «Gruppi dopo le elezioni 2022» (D-92 (b), D11 di docs/15): prima data con adesioni ai gruppi nelle fonti
# (Camera e Senato); al 13/10/2022, inizio della legislatura, nessuna adesione (DATA_NOTES, 07/11/2026)
# U2 (decisione della redazione del 07/11/2026, supera la data del 18/10/2022 di D-95): prima data in cui esistono tutti i
# gruppi costituiti a inizio legislatura; al 18/10/2022 Noi Moderati e AVS della Camera non sono ancora costituiti e i
# loro deputati risultano nel Misto (DATA_NOTES, 07/11/2026)
DATA_COMPOSIZIONE_2022 = date(2022, 10, 27)

# Atti della Camera (T2.1): si leggono SOLO dalla cache dello step `atti-cache`. Le finestre mensili
# della cache finiscono all'ultimo giorno dello scaricamento (25/10/2026, DATA_NOTES). Dalla procedura notturna
# (PIPE, D-131) l'ultimo giorno scaricato è scritto in ATTI_CAMERA_FINO_FILE da `atti-cache` e prevale sul valore fisso.
ATTI_CAMERA_CACHE_FINO = date(2026, 10, 25)
ATTI_CAMERA_FINO_FILE = RAW_DIR / "camera" / "atti_cache_fino.txt"


def atti_camera_cache_fino() -> date:
    """Ultimo giorno coperto dalla cache degli atti della Camera (file di stato, altrimenti il valore fisso)."""
    if ATTI_CAMERA_FINO_FILE.exists():
        return date.fromisoformat(ATTI_CAMERA_FINO_FILE.read_text(encoding="utf-8").strip())
    return ATTI_CAMERA_CACHE_FINO


# ---------- Procedura notturna (PIPE, T2.8, D-29, D-131) --------------------
# Finestra delle votazioni rilette ogni notte (ritardi di pubblicazione della fonte).
NOTTE_GIORNI_VOTAZIONI = int(os.getenv("NOTTE_GIORNI_VOTAZIONI", "14"))
# Atti e firme: una volta a settimana (domenica, weekday 6), dal primo giorno del mese che contiene la data di N giorni fa.
NOTTE_GIORNO_SETTIMANALE = 6
NOTTE_GIORNI_ATTI = 60
# D-29: dopo il primo tentativo, altri 2 a distanza di 20 minuti; poi il ramo resta con i dati precedenti.
NOTTE_TENTATIVI_EXTRA = int(os.getenv("NOTTE_TENTATIVI_EXTRA", "2"))
NOTTE_ATTESA_TENTATIVO = _env_float("NOTTE_ATTESA_TENTATIVO", 1200.0)  # secondi
# D-178: una query dell'anagrafica che non può essere vuota e torna vuota si riprova subito, prima di contare il tentativo
# di D-29 come fallito: fino a ANAGRAFICA_RIPROVE_VUOTA volte, a distanza di ANAGRAFICA_ATTESA_VUOTA secondi.
ANAGRAFICA_RIPROVE_VUOTA = int(os.getenv("ANAGRAFICA_RIPROVE_VUOTA", "2"))
ANAGRAFICA_ATTESA_VUOTA = _env_float("ANAGRAFICA_ATTESA_VUOTA", 60.0)  # secondi
# D-29: dopo 3 notti consecutive senza aggiornamento di un ramo il run fallisce (arriva l'email).
NOTTE_MAX_NOTTI_SENZA_AGGIORNAMENTO = 3
# D-179: sospensioni annunciate dalla fonte: (giorno in cui è stata letta l'avvertenza, ultimo giorno indicato), estremi
# compresi. In quei giorni il ramo si prova come sempre (tentativi di D-29) ma le sue notti ferme non fanno fallire il
# run: l'altro ramo si pubblica con codice 0. Se la fonte riapre prima, il ramo si aggiorna da solo; dal giorno dopo
# l'ultimo indicato torna la soglia di D-29.
# Camera, testo della fonte del 27/12/2026: «Endpoint SPARQL sospeso per manutenzione. Il servizio sara' riaperto entro
# il 25 gennaio 2027.»
SOSPENSIONI_FONTE = {"camera": (date(2026, 12, 27), date(2027, 1, 25))}


def fonte_sospesa(ramo: str, oggi: date) -> bool:
    periodo = SOSPENSIONI_FONTE.get(ramo)
    return periodo is not None and periodo[0] <= oggi <= periodo[1]


# Stato della procedura (notti senza aggiornamento, rotazione del Senato): viaggia con il database nella cache di Actions.
# Scelte editoriali in attesa (issue GitHub): votazioni dal giorno dopo l'ultimo dato su cui la redazione ha fatto
# le scelte (ultimo dato all'11/11/2026: Camera 14/10, Senato 15/10).
SCELTE_EDITORIALI_DAL = date(2026, 10, 15)
NOTTE_STATO_FILE = Path(os.getenv("NOTTE_STATO_FILE", DATA_DIR / "stato" / "notte.json"))

# Mappe esplicite degli atti (T2.1): un valore che non è qui è un errore, mai un default.
# Natura dell'atto -> atto.tipo. Senato osr:natura (vale anche per le fasi della Camera che il Senato pubblica).
NATURE_SENATO = {
    "ordinaria": "ddl",
    "di conversione di decreto-legge": "dl_conversione",
    "costituzionale": "ddl_costituzionale",
    "di approvazione di bilancio": "ddl_bilancio",
}
# Camera ocd:rif_natura: non distingue conversioni e bilancio; per gli atti con una fase nel Senato vale NATURE_SENATO.
NATURE_CAMERA = {
    "http://dati.camera.it/ocd/natura.rdf/proposta_legge_ordinaria": "ddl",
    "http://dati.camera.it/ocd/natura.rdf/disegno_legge_ordinario": "ddl",
    "http://dati.camera.it/ocd/natura.rdf/proposta_legge_costituzionale": "ddl_costituzionale",
    "http://dati.camera.it/ocd/natura.rdf/disegno_legge_costituzionale": "ddl_costituzionale",
}
# Iniziativa -> atto.iniziativa. "Mista (…)" non è uno dei valori ammessi: NULL, valore pubblicato in iniziativa_fonte.
INIZIATIVE_CAMERA = {"Parlamentare": "parlamentare", "Governo": "governo", "Regioni": "regionale",
                     "CNEL": "cnel", "Popolare": "popolare"}
INIZIATIVE_SENATO = {"Parlamentare": "parlamentare", "Governativa": "governo", "Regionale": "regionale",
                     "CNEL": "cnel", "Popolare": "popolare"}
# Copertura minima delle votazioni finali collegate a un atto (prompt S2-01, CdA)
SOGLIA_FINALI_CON_ATTO = 0.90

# ---------- Soglie metodologiche (docs/04_METODOLOGIA.md) ------------------

# Posizione di un gruppo "diviso": nessuna scelta supera il 50% dei presenti
# e le prime due scelte distano meno di 10 punti percentuali.
SOGLIA_MAGGIORANZA_GRUPPO = 0.50
SOGLIA_DIVARIO_DIVISO = 0.10
# Posizione "assente": presenti meno del 20% dei membri senza missioni; con la stessa soglia e nessun
# voto F/C/A la posizione è "non_votante" (D-55).
SOGLIA_PRESENZA_GRUPPO = 0.20
# Heatmap tema × coalizione (D-85): una cella con meno di queste votazioni mostra «Pochi dati» invece della percentuale.
# È un numero di votazioni (intero), non una quota.
SOGLIA_POCHI_DATI = 5

# ---------- Controlli di qualità (D-23) ------------------------------------

# Oltre questa quota di votazioni nominali di un ramo con anomalia di fonte
# (strettamente maggiore), il controllo dei totali diventa bloccante.
SOGLIA_ANOMALIE_FONTE = 0.005

# ---------- Normalizzazione delle votazioni (T1.7/T1.8) --------------------
# Mappe esplicite: un valore che non è qui è un errore (l'ETL si ferma), mai un default.

# Camera: (dc:type del voto, dc:description del voto) -> espressione. "Presidente di turno"
# prevale su qualsiasi dc:type (in vs19_722_034 il presidente risulta anche Favorevole).
ESPRESSIONI_CAMERA = {
    ("Favorevole", None): "favorevole",
    ("Contrario", None): "contrario",
    ("Astensione", None): "astenuto",
    ("Non ha votato", "In missione"): "missione",
    ("Non ha votato", "Non ha partecipato"): "assente",
    ("Non ha votato", None): "non_votante",
    ("Ha votato", None): "voto_segreto",  # votazioni segrete: presenza sì, direzione no (D-41)
}
NOTA_PRESIDENTE_CAMERA = "Presidente di turno"
# espressioni grezze della Camera che contano nei totali ufficiali (conteggio_fonte, D-23)
CONTEGGIO_FONTE_CAMERA = {"Favorevole": "favorevoli", "Contrario": "contrari", "Astensione": "astenuti"}

# Camera: dc:type della votazione -> votazione.tipo (con ocd:richiestaFiducia = 1 il tipo è 'fiducia')
TIPI_CAMERA = {
    "Emendamento": "emendamento",
    "Ordine del Giorno": "odg",
    "Articolo": "articolo",
    "Altre": "altro",
    "Mozione": "mozione",
    "Risoluzione": "risoluzione",
    "Finale atto Camera": "finale",
    "Pregiudiziali": "pregiudiziale",
    "Sospensiva": "procedurale",
    "Chiusura della discussione": "procedurale",
    "Note di variazione": "altro",
    "Dimissioni": "altro",
}

# Senato: predicato dell'espressione individuale -> espressione. L'assenza non è esplicita:
# in carica alla data e senza espressione = 'assente'; osr:presidente della votazione = 'presidente'.
ESPRESSIONI_SENATO = {
    "http://dati.senato.it/osr/favorevole": "favorevole",
    "http://dati.senato.it/osr/contrario": "contrario",
    "http://dati.senato.it/osr/astenuto": "astenuto",
    "http://dati.senato.it/osr/presenteNonVotante": "non_votante",
    "http://dati.senato.it/osr/richiedenteNonVotante": "non_votante",
    "http://dati.senato.it/osr/inCongedoMissione": "missione",
}
CONTEGGIO_FONTE_SENATO = {
    "http://dati.senato.it/osr/favorevole": "favorevoli",
    "http://dati.senato.it/osr/contrario": "contrari",
    "http://dati.senato.it/osr/astenuto": "astenuti",
}
# Senato: osr:tipoVotazione -> (modalita, tipo). Il tipo "politico" (finale, fiducia, emendamento...)
# si ricava solo dal testo di rdfs:label: resta 'altro' fino a T2.2.
TIPI_VOTAZIONE_SENATO = {
    "elettronica": ("nominale", "altro"),
    "nominale con appello": ("appello", "altro"),
    "segreta": ("segreta", "altro"),
    "verifica numero legale": ("nominale", "verifica_numero_legale"),
    "controprova": ("nominale", "controprova"),
}
# Tipi di votazione senza voti individuali caricati: la verifica del numero legale registra solo
# chi è presente (osr:votante), senza favorevoli/contrari; con la regola "senza espressione =
# assente" i presenti risulterebbero assenti. Si caricano i totali; sono comunque fuori dalle metriche.
TIPI_SENZA_VOTI = {"verifica_numero_legale"}
ESITI = {"1": "approvata", "0": "respinta", "approvato": "approvata", "respinto": "respinta"}

# Controllo membri_votazione: scarto (voti − membri in carica) oltre il quale si segnala la singola
# votazione; gli scarti piccoli si leggono nelle righe per persona.
SOGLIA_SCARTO_MEMBRI = 5

# ---------- Openpolis (solo verifica e D-27, mai negli export) --------------
OPENPOLIS_API = "https://service.opdm.openpolis.io/api-openparlamento/v1/19"
OPENPOLIS_DELAY = 1.0  # secondi tra le richieste
ESPRESSIONI_OPENPOLIS = {
    "AYE": "favorevole", "NO": "contrario", "ABST": "astenuto",
    "ABSE": "assente", "MIS": "missione", "PRES": "presidente",
}
# Confronto delle missioni per persona con Openpolis (D-05, solo warning): scarto ammesso.
OPENPOLIS_TOLLERANZA_MISSIONI = 0.01  # relativo
OPENPOLIS_TOLLERANZA_MISSIONI_ASSOLUTA = 2
# Confronto dei totali per votazione con Openpolis (D-05): campione casuale riproducibile nel
# caricamento storico (una richiesta per votazione); nel notturno si confrontano le votazioni nuove.
OPENPOLIS_CAMPIONE_TOTALI = 200
OPENPOLIS_SEED = 19
# Confronto delle metriche con Openpolis (doc 04, "Verifica esterna"): scarti in punti percentuali. Sopra la soglia di
# analisi lo scarto si analizza a mano (sviluppo, `--step metriche-qa`); sopra quella di warning lo segnala il controllo
# automatico a ogni aggiornamento (presenze di tutti i senatori, `openpolis_presenze_senato`). Confronto strettamente maggiore.
OPENPOLIS_SOGLIA_ANALISI = 2.0
OPENPOLIS_SOGLIA_WARNING = 3.0
# Campione del confronto manuale delle metriche (T2.5): parlamentari per ramo e gruppi in totale.
OPENPOLIS_CAMPIONE_PERSONE_PER_RAMO = 5
OPENPOLIS_CAMPIONE_GRUPPI = 5

# D-27 (e D-44): voti finali e fiducie assenti dalla fonte ufficiale della Camera, voti da Openpolis.
# id_openpolis -> (id nostro, totali del resoconto ufficiale F/C/A o None, URL del resoconto o None).
# Con il resoconto, i totali Openpolis devono coincidere con quelli del resoconto e `fonte_uri` è il resoconto.
D27_VOTAZIONI = {
    "vs19_376_006": ("camera_2024_0376_006", None, None),
    "vs19_376_017": ("camera_2024_0376_017", None, None),
    "manual_19_396_1": ("camera_2024_0396_fiducia_c2164", (196, 103, 4), None),
    # D-44: resoconto stenografico della seduta 29, "Hanno risposto sì 206, Hanno risposto no 145", astenuti 3
    "manual_19_29_1": ("camera_2022_0029_fiducia_c705", (206, 145, 3),
                       "https://www.camera.it/leg19/410?idSeduta=0029&tipo=stenografico"),
}
# D-61 (approvata il 27/10/2026): votazioni del Senato assenti dallo SPARQL, voti da Openpolis dopo la verifica della redazione
# sul resoconto stenografico ufficiale. id_openpolis -> dict con id nostro, tipo, numero nella seduta,
# totali del resoconto (favorevoli, contrari, astenuti), presenti/votanti/maggioranza proclamati e URL del resoconto.
D61_VOTAZIONI = {
    "manual_19_90_1": {
        "id": "senato_2023_0090_fiducia_s803", "tipo": "fiducia",
        "numero": 1, "totali": (97, 67, 1),
        "presenti": 166, "votanti": 165, "maggioranza": 83,
        "seduta_uri": "http://dati.senato.it/sedutaassemblea/23997",
        "resoconto": "https://www.senato.it/show-doc?id=1383574&leg=19&part=doc_dc-ressten_rs&tipodoc=Resaula",
    },
}
# D-27/D-61 (correzione del 27/10/2026): l'`oggetto` delle votazioni con voti Openpolis non viene da Openpolis ma è
# "<tipo della votazione> – <titolo ufficiale dell'atto>" (tabella `atto`). id nostro -> (id dell'atto, numero dell'atto
# per il caso in cui l'atto non sia caricato: allora l'oggetto è solo tipo e numero).
ATTO_VOTAZIONI_OPENPOLIS = {
    "camera_2024_0376_006": ("camera_ac_2099", "A.C. 2099"),
    "camera_2024_0376_017": ("camera_ac_2030", "A.C. 2030"),
    "camera_2024_0396_fiducia_c2164": ("camera_ac_2164", "A.C. 2164"),
    "camera_2022_0029_fiducia_c705": ("camera_ac_705", "A.C. 705"),
    "senato_2023_0090_fiducia_s803": ("senato_ddl_57317", "A.S. 803"),
}
ETICHETTA_TIPO_OPENPOLIS = {"fiducia": "Votazione questione di fiducia", "finale": "Votazione finale"}
# D-28, Senato (registrata il 26/10/2026 su decisione della redazione): votazioni che risultano svolte ma assenti dallo
# SPARQL del Senato. Solo campi ufficiali o nostri: nessun tipo né titolo da Openpolis. Id nostro = quello di D-61.
VOTAZIONI_MANCANTI_SENATO = [
    {"votazione_id": "senato_2023_0090_fiducia_s803", "ramo": "senato", "data": date(2023, 7, 20), "seduta": 90,
     "tipo": None,
     "descrizione": "Seduta 90 pubblicata dallo SPARQL del Senato (sedutaassemblea/23997) senza nessuna votazione; "
                    "riscontro Openpolis manual_19_90_1",
     "id_riscontro": "manual_19_90_1", "rilevata_da": "openpolis", "rilevata_il": date(2026, 10, 26)},
]
# Mappatura editoriale: fiducie del Senato che il resoconto stenografico ufficiale dichiara tali (regola `fiducia_da_resoconto`)
FIDUCIE_DA_RESOCONTO_CSV = MAPPATURE_DIR / "fiducie_da_resoconto.csv"
# Id Openpolis che non sono votazioni mancanti: manual_19_337_1 è la fiducia del 2024-07-29, che
# nello SPARQL è vs19_335_063 con i voti (D-27, "Non rientrano").
OPENPOLIS_ID_DUPLICATI = {"manual_19_337_1": "vs19_335_063"}

# ---------- Temi (T2.3, D-63) ---------------------------------------------
# Classificazione senza LLM: il tema viene solo da commissione di assegnazione, descrittori TESEO e numero ufficiale
# dell'atto, o da override_temi.csv. La mappatura commissione -> temi candidati si legge da commissioni_temi.csv
# (approvata dalla redazione); finché non c'è, dalla bozza.
TEMI_CSV = MAPPATURE_DIR / "temi.csv"
COMMISSIONI_TEMI_CSV = MAPPATURE_DIR / "commissioni_temi.csv"
COMMISSIONI_TEMI_BOZZA_CSV = MAPPATURE_DIR / "commissioni_temi.bozza.csv"
OVERRIDE_TEMI_CSV = MAPPATURE_DIR / "override_temi.csv"
# Nomi brevi leggibili dei nomi storici dei gruppi (D-104, approvati dalla redazione l'08/11/2026, D-106)
GRUPPI_NOMI_BREVI_STORICI_CSV = MAPPATURE_DIR / "gruppi_nomi_brevi_2022.csv"
REVISIONE_TEMI_CSV = PROCESSED_DIR / "qa" / "revisione_temi.csv"
# D-76 (redazione, 03/11/2026): fusione dei temi, da 12 a 10. Tema rimosso -> tema che lo assorbe. Gli id rimossi non
# esistono più in temi.csv; restano solo come traccia nelle colonne *_fuso_da di override_temi.csv e provvedimento_tema.
FUSIONE_TEMI = {"immigrazione-cittadinanza": "istituzioni-riforme", "diritti-famiglia": "giustizia-sicurezza"}
# Tipi di votazione senza tema (doc 03: votazioni procedurali, escluse dalle viste tematiche)
TEMI_TIPI_SENZA_TEMA = ("procedurale", "verifica_numero_legale", "controprova")
# Parole chiave (punteggio dei candidati): una parola di un termine di include/esclude si confronta con le parole del
# titolo e dei descrittori; fino a TEMI_PAROLA_ESATTA_MAX lettere serve l'uguaglianza, oltre basta il prefisso di
# min(lunghezza - 1, TEMI_PREFISSO_MAX) lettere (es. "farmaci" -> "farmac", trova "farmaceutica").
TEMI_PAROLA_ESATTA_MAX = 4
TEMI_PREFISSO_MAX = 6
TEMI_PAROLE_VUOTE = frozenset("di del della dei delle degli e ed il lo la le gli i per sul sulla sui con non tra fra "
                              "in a da al alla ai agli un una uno".split())

# ---------- Votazioni principali (T2.6, D-39) -----------------------------
VOTAZIONI_PRINCIPALI_CSV = PROCESSED_DIR / "qa" / "votazioni_principali.csv"
# Riepilogo di S2-05: temi con meno di questi provvedimenti principali (solo segnalazione, nessun effetto sul calcolo)
PRINCIPALI_SOGLIA_PROVVEDIMENTI_TEMA = 8
# Categorie candidate per D-39 (richiesta della redazione dell'01/11/2026): solo conteggi, nessun voto di gruppo
CATEGORIE_D39_CSV = PROCESSED_DIR / "qa" / "categorie_d39_candidate.csv"
CATEGORIE_D39_SEDUTE_CSV = PROCESSED_DIR / "qa" / "categorie_d39_candidate_sedute.csv"
# Totali verificati dalla redazione sul resoconto stenografico ufficiale (D-27, D-44, D-61) per le 5 votazioni con voti
# Openpolis: controllo `totali_resoconto` (bloccante): totali caricati = resoconto, sì/no/astenuti = voti individuali e,
# solo alla Camera, presenti = sì + no + astenuti e votanti = sì + no. Maggioranza confrontata solo dove è registrata.
_R376 = "https://documenti.camera.it/leg19/resoconti/assemblea/html/sed0376/stenografico.htm#votazione."
TOTALI_RESOCONTO = {
    "camera_2024_0376_006": {"ramo": "camera", "presenti": 266, "votanti": 266, "favorevoli": 266, "contrari": 0,
                             "astenuti": 0, "fonte_uri": _R376 + "006"},
    "camera_2024_0376_017": {"ramo": "camera", "presenti": 260, "votanti": 260, "favorevoli": 260, "contrari": 0,
                             "astenuti": 0, "fonte_uri": _R376 + "017"},
    "camera_2022_0029_fiducia_c705": {
        "ramo": "camera", "presenti": 354, "votanti": 351, "favorevoli": 206, "contrari": 145, "astenuti": 3,
        "maggioranza": 176, "fonte_uri": "https://www.camera.it/leg19/410?idSeduta=0029&tipo=stenografico"},
    "camera_2024_0396_fiducia_c2164": {
        "ramo": "camera", "presenti": 303, "votanti": 299, "favorevoli": 196, "contrari": 103, "astenuti": 4,
        "maggioranza": 150,
        "fonte_uri": "https://documenti.camera.it/leg19/resoconti/assemblea/html/sed0396/stenografico.pdf"},
    "senato_2023_0090_fiducia_s803": {
        "ramo": "senato", "presenti": 166, "votanti": 165, "favorevoli": 97, "contrari": 67, "astenuti": 1,
        "maggioranza": 83,
        "fonte_uri": "https://www.senato.it/show-doc?id=1383574&leg=19&part=doc_dc-ressten_rs&tipodoc=Resaula"},
}

# ---------- Testo breve delle votazioni (U1, D-92 (c), D-46) -----------------
# Formule procedurali che si tolgono dall'inizio dell'oggetto ufficiale della votazione (etl/testo_breve.py): si
# applicano in quest'ordine, ciascuna al più una volta e solo all'inizio del testo; nessuna parola si aggiunge, si
# cambia o si sposta. Le intestazioni della Camera («Votazione <elemento> <numero> [DDL n. …] – ») si tolgono solo se
# il testo che segue ripete lo stesso elemento con lo stesso numero (il riferimento all'atto resta nel titolo del
# provvedimento, `titolo_breve`). Se il risultato è vuoto o ha meno di TESTO_BREVE_MIN_PAROLE parole, vale l'oggetto
# ufficiale intero. Al Senato nessuna formula ricorre (analisi del 07/11/2026, DATA_NOTES).
_ATTO = r"(?:(?:DDL|PDL) n\. [\w-]+ )?"
TESTO_BREVE_FORMULE: list[dict[str, str]] = [
    {"nome": "etichetta_ripetuta", "regex": r"^Votazione \| ",
     "descrizione": "«Votazione | » ripetuto prima dell'intestazione"},
    {"nome": "intestazione_senza_elemento", "regex": r"^Votazione – ",
     "descrizione": "«Votazione – » senza altro prima del trattino"},
    {"nome": "intestazione_emendamento",
     "regex": r"^Votazione Emendamento (?P<n>[^\s,]+),? " + _ATTO
              + r"– (?=(?:Emendamento|Subemendamento|Articolo aggiuntivo|EM) (?P=n)(?![\w.]))",
     "descrizione": "«Votazione Emendamento <n> [DDL|PDL n. …] – » seguito dallo stesso emendamento"},
    {"nome": "intestazione_ordine_del_giorno",
     "regex": r"^Votazione Ordine del giorno (?P<n>[^\s,]+),? " + _ATTO
              + r"– (?=(?:Ordine del giorno n\. |ODG )(?P=n)(?![\w./]))",
     "descrizione": "«Votazione Ordine del giorno <n> [DDL|PDL n. …] – » seguito dallo stesso ordine del giorno"},
    {"nome": "intestazione_articolo",
     "regex": r"^Votazione Articolo (?P<n>[^\s,]+),? " + _ATTO + r"– (?=(?:Articolo|ART) (?P=n)(?![\w.]))",
     "descrizione": "«Votazione Articolo <n> [DDL|PDL n. …] – » seguito dallo stesso articolo"},
    {"nome": "intestazione_mozione",
     "regex": r"^Votazione Mozione (?P<a>\d+)_(?P<b>\d+) – (?=Mozione n\. (?P=a)-(?P=b)(?!\d))",
     "descrizione": "«Votazione Mozione <a>_<b> – » seguito da «Mozione n. <a>-<b>»"},
    {"nome": "intestazione_risoluzione",
     "regex": r"^Votazione Risoluzione (?P<a>\d+)_(?P<b>\d+) – (?=Risoluzione n\. (?P=a)-(?P=b)(?!\d))",
     "descrizione": "«Votazione Risoluzione <a>_<b> – » seguito da «Risoluzione n. <a>-<b>»"},
]
TESTO_BREVE_MIN_PAROLE = 3
# Formule «intere» (U2b, decisione della redazione del 07/11/2026): l'oggetto intero corrisponde alla formula e il testo breve è
# solo il gruppo `tieni`, che sta all'inizio dell'oggetto. Si toglie soltanto la coda che ripete l'intestazione del
# provvedimento e la stessa parola della formula («Votazione finale – DDL 3118 - VOTO FINALE» → «Votazione finale»): il
# numero dell'atto resta nel titolo del provvedimento (`titolo_breve`). Il limite TESTO_BREVE_MIN_PAROLE non vale qui,
# perché il risultato è sempre la formula stessa. Si provano prima delle formule a inizio testo. Varianti della fonte
# riconosciute dal 21/11/2026 (ricontrollo completo della Camera): «DDL COST», «PDL COST», «DOC II, N», «E ABB-A/R».
TESTO_BREVE_FORMULE_INTERE: list[dict[str, str]] = [
    {"nome": "voto_finale_ripetuto",
     "regex": r"^(?P<tieni>Votazione finale) – (?:TU )?(?:DDL|PDL|DOC [IVX]+,? N)(?: COST)? [\w-]+(?: E ABB(?:-[A-Z](?:/[A-Z])?)?)? - VOTO FINALE$",
     "descrizione": "«Votazione finale – <DDL|PDL|DOC> <numero> - VOTO FINALE»: resta «Votazione finale»"},
]

# Regola tipografica del titolo breve (etl/tipografia.py, U2, approvata dalla redazione il 07/11/2026): sigle che restano in
# maiuscolo nel titolo_breve. Elenco esplicito, ricavato da tutte le parole in maiuscolo dei titoli dell'export del
# 07/11/2026 (DATA_NOTES); una sigla nuova si aggiunge qui.
TITOLI_SIGLE_MAIUSCOLE: frozenset[str] = frozenset({
    "AIFA", "ARERA", "CMR", "COV", "COVID", "GCAP", "ILVA", "IRPEF", "NATO", "OIL", "PNC", "PNRR", "PZ", "SARS", "SMOM",
})
# Nomi con «d'» minuscola (U2b, decisione della redazione del 07/11/2026): nel titolo breve, dopo la regola tipografica, queste
# sequenze si scrivono così (per esempio «FRATELLI D'ITALIA» → «Fratelli d'Italia»). Elenco esplicito dei nomi trovati nei
# titoli dell'export del 07/11/2026; i cognomi come «D'Elia» non sono nell'elenco e restano con la «D» maiuscola.
TITOLI_NOMI_CON_D_MINUSCOLA: tuple[str, ...] = (
    "Fratelli d'Italia", "Civici d'Italia",
)
# Parole che, scritte tutte in maiuscolo nella fonte, nel titolo breve vanno in minuscolo («MOZIONE DI SFIDUCIA» →
# «Mozione di sfiducia», decisione della redazione del 07/11/2026): articoli, preposizioni, congiunzioni e i nomi comuni
# trovati nei titoli in maiuscolo dell'export del 07/11/2026. La prima parola del titolo e la prima dopo « - » restano
# con l'iniziale maiuscola; nomi propri, cognomi e nomi di gruppi non sono nell'elenco e restano con l'iniziale maiuscola.
TITOLI_PAROLE_MINUSCOLE: frozenset[str] = frozenset({
    "a", "ad", "al", "allo", "alla", "ai", "agli", "alle", "con", "da", "dal", "dallo", "dalla", "dai", "dagli", "dalle",
    "di", "del", "dello", "della", "dei", "degli", "delle", "e", "ed", "fra", "gli", "i", "il", "in", "la", "le", "lo",
    "nel", "nello", "nella", "nei", "negli", "nelle", "o", "per", "su", "sul", "sullo", "sulla", "sui", "sugli", "sulle",
    "tra", "un", "una", "uno",
    "costituzionale", "data", "disegno", "fiducia", "iniziativa", "legge", "mozione", "presentata", "proposta",
    "senatori", "sfiducia",
})

# ---------- Export (T2.7, prompt S2-06) ------------------------------------
SITE_DIR = PROCESSED_DIR / "site"
OPEN_DIR = PROCESSED_DIR / "open"
SENSIBILITA_SOGLIE_CSV = PROCESSED_DIR / "qa" / "sensibilita_soglie.csv"
# nessun JSON di pagina sopra questo limite (byte); i blocchi dell'archivio e delle mozioni si chiudono a BLOCCO_BYTE
EXPORT_MAX_BYTE = 300_000
EXPORT_BLOCCO_BYTE = 240_000
# ultime votazioni principali in home
EXPORT_ULTIME_PRINCIPALI = 4  # D-156 (supera in parte D-92 (b)): le 4 votazioni principali più recenti (prima 5, prima ancora 10)
# Testi pubblici fissi (approvati: doc 04, D-57 c, D-70). Nessun altro testo entra nei JSON se non da fonte ufficiale o
# dalle mappature approvate (note_anomalie.csv, schede_editoriali.csv con stato 'pubblicata').
TESTO_NUMERO_OGGETTO = ("La fonte non riporta il riferimento all'atto; il collegamento è ricavato dal numero dell'atto "
                        "scritto nell'oggetto ufficiale della votazione.")
TESTO_DECISIONE_DOCUMENTATA = ("La fonte non pubblica la votazione e quindi nessun riferimento all'atto: il collegamento "
                               "all'atto è quello registrato dalla redazione nel registro delle decisioni "
                               "(D-27, D-44, D-61).")
TESTO_VOTO_SEGRETO = "Voto segreto: i voti individuali non sono pubblici"
# Condizioni d'uso delle foto ufficiali (D-92 (e), U1, verifica del 07/11/2026; DATA_NOTES): host di foto_url ->
# stato (consentita | non_chiara | non_consentita) e pagina ufficiale verificata. Le pagine di licenza dei portali dei
# dati aperti parlano dei dati e non nominano le foto, servite da altri host: stato «non_chiara». Un host non elencato
# = verifica non fatta (foto_licenza null).
FOTO_LICENZA_VERIFICATA_IL = date(2026, 11, 7)
FOTO_LICENZA = {
    "documenti.camera.it": {"stato": "non_chiara", "fonte_uri": "https://dati.camera.it/"},
    "www.senato.it": {"stato": "non_chiara", "fonte_uri": "https://dati.senato.it/sito/19?testo_generico=24"},
}
# Etichette dei KPI della home nei JSON: chiave del campo -> testo mostrato.
# la redazione, 01/11/2026; cambiate il 04/11/2026 (T3.2b, D-80): votazioni svolte, leggi approvate e pubblicate, decreti legge convertiti.
ETICHETTE_KPI = {"n_votazioni_aula": "votazioni svolte", "n_leggi": "leggi approvate e pubblicate",
                 "n_leggi_conversione": "decreti legge convertiti", "n_fiducie": "votazioni su questioni di fiducia",
                 "presenza_mediana": "presenza mediana"}

# S5-01 (T5.1, prepara T5.2): campione per il controllo manuale dei totali (etl/controllo_manuale.py) e campione dei link
# alla fonte (etl/verifica_link.py). Semi fissi: il campione è riproducibile sullo stesso DB.
CONTROLLO_MANUALE_CSV = PROCESSED_DIR / "qa" / "controllo_manuale_30.csv"
CONTROLLO_MANUALE_SEME = 51
VERIFICA_LINK_CSV = PROCESSED_DIR / "qa" / "verifica_link.csv"
VERIFICA_LINK_N = 100
VERIFICA_LINK_SEME = 51

# Controllo membri_votazione (T5.1, D-168 proposta): votazioni con uno scarto tra voti individuali e membri in carica
# descritto in docs/DATA_NOTES.md. Lo scarto resta un warning; ogni altro scarto è bloccante.
MEMBRI_SCARTI_DOCUMENTATI = {
    "camera_2024_0385_004": "DATA_NOTES 2026-10-20, seduta 385 (21/11/2024): 299 voti individuali su 400",
}
