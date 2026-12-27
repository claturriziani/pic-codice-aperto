-- =====================================================================
-- Parlamento in chiaro — schema dati (DuckDB, compatibile Postgres con
-- piccoli adattamenti). Legislatura di riferimento: XIX.
-- Convenzioni:
--   * id testuali stabili (slug o id della fonte con prefisso ramo)
--   * ogni tabella "da fonte" ha fonte_id + fonte_uri
--   * date ISO; data_fine NULL = ancora in corso
--   * nessun valore inventato: NULL se il dato manca
-- =====================================================================

-- ---------- Riferimenti ----------------------------------------------

CREATE TABLE IF NOT EXISTS fonte (
    id            TEXT PRIMARY KEY,          -- 'camera_sparql', 'senato_sparql', 'openpolis', 'manuale'
    nome          TEXT NOT NULL,
    url           TEXT,
    licenza       TEXT,
    attribuzione  TEXT
);

CREATE TABLE IF NOT EXISTS governo (
    id            TEXT PRIMARY KEY,          -- 'meloni'
    nome          TEXT NOT NULL,
    data_inizio   DATE NOT NULL,
    data_fine     DATE
);

-- ---------- Soggetti politici ----------------------------------------

CREATE TABLE IF NOT EXISTS coalizione (
    id            TEXT PRIMARY KEY,          -- 'cdx_2022', 'csx_2022', 'm5s_2022', 'terzo_polo_2022', 'maggioranza', 'opposizione'
    nome          TEXT NOT NULL,
    tipo          TEXT NOT NULL CHECK (tipo IN ('elettorale_2022', 'governo')),
    colore_hex    TEXT,
    ordine        INTEGER
);

CREATE TABLE IF NOT EXISTS partito (
    id                   TEXT PRIMARY KEY,   -- slug: 'fdi', 'pd', 'lega', ...
    nome                 TEXT NOT NULL,
    sigla                TEXT,
    colore_hex           TEXT,
    coalizione_2022_id   TEXT REFERENCES coalizione(id),
    note                 TEXT
);

-- nome breve dei partiti per le intestazioni strette del sito (D-87), dalla colonna nome_breve di partiti.csv.
-- Tabella a parte: DuckDB non permette di aggiornare righe di `partito` referenziate da altre tabelle.
CREATE TABLE IF NOT EXISTS partito_nome_breve (
    id           TEXT PRIMARY KEY,   -- partito.id
    nome_breve   TEXT                -- NULL = si usa il nome
);

-- appartenenza alla maggioranza/opposizione nel tempo
CREATE TABLE IF NOT EXISTS partito_governo (
    partito_id    TEXT NOT NULL REFERENCES partito(id),
    governo_id    TEXT NOT NULL REFERENCES governo(id),
    ruolo         TEXT NOT NULL CHECK (ruolo IN ('maggioranza', 'opposizione', 'appoggio_esterno')),
    data_inizio   DATE NOT NULL,
    data_fine     DATE,
    -- fonte ufficiale della posizione: voto di fiducia o incarichi di governo (D-34, D-40 c)
    fonte_uri     TEXT,
    PRIMARY KEY (partito_id, governo_id, data_inizio)
);
-- database creati prima di T1.10
ALTER TABLE partito_governo ADD COLUMN IF NOT EXISTS fonte_uri TEXT;

-- ---------- Persone e mandati ----------------------------------------

CREATE TABLE IF NOT EXISTS persona (
    id               TEXT PRIMARY KEY,       -- slug stabile: 'nome-cognome' (+ suffisso se omonimi)
    nome             TEXT NOT NULL,
    cognome          TEXT NOT NULL,
    -- nome e cognome come pubblicati dalla fonte (es. "BONAFE'"); nome/cognome sono la forma
    -- per la visualizzazione (maiuscolo/minuscolo, correzioni approvate in correzioni_nomi.csv)
    nome_fonte       TEXT,
    cognome_fonte    TEXT,
    genere           TEXT,                   -- come pubblicato dalla fonte istituzionale
    data_nascita     DATE,
    luogo_nascita    TEXT,
    foto_url         TEXT,
    uri_camera       TEXT,
    uri_senato       TEXT,
    id_openpolis     TEXT,
    fonte_id         TEXT REFERENCES fonte(id),
    fonte_uri        TEXT
);

CREATE TABLE IF NOT EXISTS mandato (
    id               TEXT PRIMARY KEY,
    persona_id       TEXT NOT NULL REFERENCES persona(id),
    ramo             TEXT NOT NULL CHECK (ramo IN ('camera', 'senato')),
    tipo             TEXT CHECK (tipo IN ('elettivo', 'a_vita', 'di_diritto')),
    data_inizio      DATE NOT NULL,
    data_fine        DATE,
    motivo_fine      TEXT,                   -- dimissioni, decesso, opzione, ...
    circoscrizione   TEXT,
    collegio         TEXT,
    sistema          TEXT CHECK (sistema IN ('uninominale', 'plurinominale', 'estero') OR sistema IS NULL),
    lista_elezione   TEXT,
    fonte_id         TEXT REFERENCES fonte(id),
    fonte_uri        TEXT
);

CREATE TABLE IF NOT EXISTS gruppo (
    id               TEXT PRIMARY KEY,       -- 'camera_fdi', 'senato_misto', ...
    ramo             TEXT NOT NULL CHECK (ramo IN ('camera', 'senato')),
    nome_ufficiale   TEXT NOT NULL,
    sigla            TEXT,
    data_inizio      DATE,
    data_fine        DATE,
    fonte_id         TEXT REFERENCES fonte(id),
    fonte_uri        TEXT
);

-- nome breve dei gruppi per le intestazioni strette del sito (D-87), da data/mappature/gruppi_nomi_brevi.csv
CREATE TABLE IF NOT EXISTS gruppo_nome_breve (
    gruppo_id    TEXT PRIMARY KEY,
    nome_breve   TEXT NOT NULL,
    stato        TEXT              -- 'proposta, da approvare dalla redazione' | 'approvata' | 'non usata: sigla ufficiale' (D-87, 05/11/2026)
);

-- denominazioni di un gruppo nel tempo (il Senato le storicizza; la Camera pubblica solo
-- quella attuale). gruppo.nome_ufficiale = denominazione più recente nella XIX.
CREATE TABLE IF NOT EXISTS gruppo_denominazione (
    gruppo_id        TEXT NOT NULL REFERENCES gruppo(id),
    nome             TEXT NOT NULL,
    sigla            TEXT,
    data_inizio      DATE NOT NULL,
    data_fine        DATE,
    fonte_id         TEXT REFERENCES fonte(id),
    fonte_uri        TEXT,
    PRIMARY KEY (gruppo_id, data_inizio)
);

CREATE TABLE IF NOT EXISTS adesione_gruppo (
    persona_id       TEXT NOT NULL REFERENCES persona(id),
    gruppo_id        TEXT NOT NULL REFERENCES gruppo(id),
    componente       TEXT,                   -- componente politica del Misto, se presente
    data_inizio      DATE NOT NULL,
    data_fine        DATE,
    fonte_id         TEXT REFERENCES fonte(id),
    fonte_uri        TEXT,
    PRIMARY KEY (persona_id, gruppo_id, data_inizio)
);

-- periodi in cui la fonte ufficiale non registra alcun gruppo per un parlamentare in carica,
-- verificati e documentati (data/mappature/periodi_senza_gruppo.csv, D-35). Sono le sole
-- eccezioni ammesse dal controllo voti_senza_gruppo. Nessuna FK: si carica in init_db.
-- data_fine NULL = periodo aperto: dopo l'ultima adesione la fonte non registra un gruppo (D-155).
CREATE TABLE IF NOT EXISTS periodo_senza_gruppo (
    persona_id       TEXT NOT NULL,
    ramo             TEXT NOT NULL CHECK (ramo IN ('camera', 'senato')),
    data_inizio      DATE NOT NULL,
    data_fine        DATE,
    fonte_uri        TEXT NOT NULL,
    note             TEXT,
    PRIMARY KEY (persona_id, ramo, data_inizio)
);

-- mappatura EDITORIALE gruppo (+ componente) -> partito, con validità temporale (D-40, D-49).
-- Tabelle editoriali senza FK verso l'anagrafica: si ricaricano da data/mappature/*.csv in init_db,
-- prima che gruppi e persone esistano (come periodo_senza_gruppo). Create con questa forma in T1.10:
-- le versioni precedenti (vuote, con FK e partito_id NOT NULL) si eliminano una volta sola.
-- stato_partito esplicito, mai un NULL silenzioso: 'misto_nessuna_componente' = Misto senza
-- componente politica, non è un partito (D-49): conta nei profili personali e nella posizione del
-- gruppo Misto, non nelle posizioni di partito e coalizione.
CREATE TABLE IF NOT EXISTS mappa_gruppo_partito (
    gruppo_id        TEXT NOT NULL,
    componente       TEXT,                   -- NULL = adesioni senza componente (fuori dal Misto: tutto il gruppo)
    partito_id       TEXT REFERENCES partito(id),
    stato_partito    TEXT NOT NULL CHECK (stato_partito IN ('partito', 'misto_nessuna_componente')),
    data_inizio      DATE NOT NULL,
    data_fine        DATE,
    fonte_uri        TEXT NOT NULL,
    note             TEXT,
    CHECK ((partito_id IS NULL) = (stato_partito = 'misto_nessuna_componente'))
);

-- mappatura per persona: Misto del Senato, che nella fonte SPARQL non ha componenti (dalle schede
-- di attività del Senato). Prevale sulla mappatura di gruppo nelle date indicate.
CREATE TABLE IF NOT EXISTS mappa_persona_partito (
    persona_id       TEXT NOT NULL,
    partito_id       TEXT REFERENCES partito(id),
    stato_partito    TEXT NOT NULL CHECK (stato_partito IN ('partito', 'misto_nessuna_componente')),
    data_inizio      DATE NOT NULL,
    data_fine        DATE,
    fonte_uri        TEXT NOT NULL,
    note             TEXT,
    CHECK ((partito_id IS NULL) = (stato_partito = 'misto_nessuna_componente'))
);

CREATE TABLE IF NOT EXISTS incarico (
    id               TEXT PRIMARY KEY,
    persona_id       TEXT NOT NULL REFERENCES persona(id),
    tipo             TEXT NOT NULL CHECK (tipo IN ('commissione', 'ufficio_presidenza', 'presidenza_gruppo', 'governo', 'giunta', 'altro')),
    organo           TEXT NOT NULL,          -- es. 'V Commissione Bilancio', 'Ministero dell''Economia'
    ruolo            TEXT,                   -- presidente, vicepresidente, componente, ministro, sottosegretario...
    data_inizio      DATE,
    data_fine        DATE,
    fonte_id         TEXT REFERENCES fonte(id),
    fonte_uri        TEXT
);

-- ---------- Atti -----------------------------------------------------

CREATE TABLE IF NOT EXISTS atto (
    id                   TEXT PRIMARY KEY,   -- 'camera_ac_1234', 'senato_ddl_567'
    ramo                 TEXT NOT NULL CHECK (ramo IN ('camera', 'senato')),
    tipo                 TEXT NOT NULL,      -- 'ddl', 'dl_conversione', 'ddl_costituzionale', 'ddl_bilancio' (T2.1: solo progetti di legge)
    numero               TEXT,
    titolo               TEXT NOT NULL,      -- titolo ufficiale
    titolo_breve         TEXT,               -- titolo editoriale chiaro (scheda)
    data_presentazione   DATE,
    iniziativa           TEXT CHECK (iniziativa IN ('governo', 'parlamentare', 'popolare', 'regionale', 'cnel') OR iniziativa IS NULL),
    stato                TEXT,
    atto_collegato_id    TEXT,               -- stesso provvedimento nell'altro ramo (navetta)
    legge_numero         TEXT,               -- se diventato legge
    url_normattiva       TEXT,
    descrittori          TEXT,               -- descrittori/classificazione della fonte, grezzi (es. TESEO)
    fonte_id             TEXT REFERENCES fonte(id),
    fonte_uri            TEXT,
    -- T2.1: valori come pubblicati e collegamento tra le letture
    natura_fonte         TEXT,               -- Camera ocd:rif_natura, Senato osr:natura
    iniziativa_fonte     TEXT,               -- Camera ocd:iniziativa, Senato osr:tipoIniziativa (es. "Mista (Governo, Parlamentare)")
    legge_data           DATE,               -- osr:dataLegge (Senato, anche per le letture della Camera)
    id_ddl_senato        TEXT,               -- osr:idDdl: il Senato raggruppa con lo stesso id tutte le letture (fasi S. e C.) di un provvedimento
    nota_collegamento    TEXT,               -- come è stato trovato atto_collegato_id quando non è un abbinamento esatto (collegamento incerto)
    tipo_fonte_uri       TEXT                -- da dove viene `tipo` (D-56, punto 3): per la Camera la fase del Senato (osr:natura) se c'è, altrimenti l'atto Camera (ocd:rif_natura)
);

-- Commissioni a cui la fonte assegna l'atto (T2.1; Senato osr:assegnazione). tipo 'primaria' = di merito.
CREATE TABLE IF NOT EXISTS atto_commissione (
    atto_id            TEXT NOT NULL REFERENCES atto(id),
    commissione_uri    TEXT NOT NULL,
    commissione_nome   TEXT,                 -- rdfs:label dell'assegnazione (Senato) o dell'organo (Camera), come pubblicato
    tipo               TEXT,                 -- Senato osr:tipoCommissione: 'primaria' | 'consultiva'; Camera 'non_indicato' (D-134)
    sede               TEXT,                 -- osr:sede (solo primaria): 'referente', 'redigente', 'deliberante'…
    data_assegnazione  DATE,
    fonte_id           TEXT REFERENCES fonte(id),
    fonte_uri          TEXT,
    PRIMARY KEY (atto_id, commissione_uri, tipo)
);

-- Collegamento votazione -> atto (T2.1): una riga per ogni atto citato dalla fonte sulla votazione
-- (Camera ocd:rif_attoCamera e ocd:rif_aic, Senato osr:oggetto -> osr:relativoA). Sostituisce
-- votazione.atto_id, che resta NULL e non è usata: DuckDB non permette di aggiornare una colonna con chiave esterna
-- di `votazione`, che è referenziata da `voto` (D-56, approvata il 26/10/2026). Senza FK, perché lo step votazioni
-- cancella e reinserisce le votazioni; il controllo `votazione_atto_orfani` verifica la coerenza.
CREATE TABLE IF NOT EXISTS votazione_atto (
    votazione_id     TEXT NOT NULL,
    atto_uri         TEXT NOT NULL,          -- URI dell'atto come pubblicato sulla votazione
    atto_id          TEXT,                   -- atto caricato; NULL se non collegabile (motivo)
    motivo_non_collegato TEXT,               -- 'atto_indirizzo_controllo', 'documento_senato', 'atto_non_caricato', 'numero_oggetto_*' (controllo di coerenza D-57)
    metodo           TEXT NOT NULL,          -- 'fonte' (riferimento ufficiale) | 'numero_oggetto' (incerto: numero dell'atto scritto nell'oggetto, solo senza riferimenti nella fonte; formati D-57 e D-69) | 'decisione_documentata' (voti Openpolis, atto di config.ATTO_VOTAZIONI_OPENPOLIS, D-27/D-44/D-61); mai somiglianza del testo
    nota             TEXT,
    PRIMARY KEY (votazione_id, atto_uri)
);

-- Collegamento votazione -> documento parlamentare (D-70): Senato dal riferimento ufficiale a un osr:Documento (metodo
-- 'fonte', con numero romano, numero, tipo e titolo pubblicati), Camera dal numero del documento scritto nell'oggetto
-- ufficiale (metodo 'numero_oggetto', come D-57; nessun titolo). Derivata, ricreata dallo step `atti`. Senza FK.
CREATE TABLE IF NOT EXISTS votazione_documento (
    votazione_id     TEXT NOT NULL,
    documento_id     TEXT NOT NULL,          -- 'senato_doc_II_1', 'camera_doc_XXII_7', 'camera_doc_IV-ter_11'
    numero_romano    TEXT NOT NULL,          -- 'II', 'IV-ter', 'XXII' (osr:numeroRomano o oggetto)
    numero           TEXT NOT NULL,
    tipo_documento   TEXT,                   -- Senato osr:tipoDoc
    titolo           TEXT,                   -- Senato osr:titolo; NULL alla Camera (il testo ufficiale è l'oggetto della votazione)
    metodo           TEXT NOT NULL CHECK (metodo IN ('fonte', 'numero_oggetto')),
    fonte_uri        TEXT,                   -- URI dell'osr:Documento (Senato)
    PRIMARY KEY (votazione_id, documento_id)
);

CREATE TABLE IF NOT EXISTS firma_atto (
    atto_id          TEXT NOT NULL REFERENCES atto(id),
    persona_id       TEXT NOT NULL REFERENCES persona(id),
    tipo             TEXT NOT NULL CHECK (tipo IN ('primo_firmatario', 'cofirmatario')),
    data_firma       DATE,
    data_ritiro      DATE,                   -- Senato osr:dataRitiroFirma
    PRIMARY KEY (atto_id, persona_id)
);

-- ---------- Votazioni ------------------------------------------------

-- Classificazione dei tipi di votazione (T2.2): tabella derivata, ricreata a ogni run dello step `tipi`.
-- `votazione.tipo` è aggiornato con `tipo`; qui restano la regola usata e i dati per D-39 (non applicata).
CREATE TABLE IF NOT EXISTS classificazione_votazione (
    votazione_id     TEXT PRIMARY KEY,
    tipo             TEXT NOT NULL,
    regola           TEXT NOT NULL,          -- nome della regola di etl/classify_votazioni.py (o 'nessuna_regola')
    oggetto_fiducia  TEXT,                   -- 'articolo_unico' | 'articolo' | 'emendamento' | 'governo'; NULL se la fonte non lo indica
    categoria_d39    TEXT,                   -- 'finale_legge' | 'finale_conversione' | 'finale_ratifica' | 'finale_costituzionale' | 'finale_senza_atto' | 'fiducia' | 'sfiducia'
    atto_id          TEXT,                   -- atto collegato (votazione_atto); con più atti, l'id minore
    atto_tipo        TEXT,
    atto_metodo      TEXT,                   -- 'fonte' | 'numero_oggetto' (D-57)
    n_atti           INTEGER,
    sottotipo        TEXT                    -- sfiducia (D-60): 'sfiducia_governo' (Reg. Camera art. 115, c. 1) | 'dimissioni_ministro' (c. 3); NULL se l'oggetto non lo dice
);

-- Votazioni principali (T2.6, D-39): tabella derivata, ricreata a ogni run dello step `principali` (etl/principali.py).
-- Una riga per votazione principale; `votazione.is_principale` è TRUE esattamente per queste. Senza FK (come votazione_atto).
CREATE TABLE IF NOT EXISTS votazione_principale (
    votazione_id         TEXT PRIMARY KEY,
    categoria            TEXT NOT NULL,      -- classificazione_votazione.categoria_d39 (finale_* | fiducia | sfiducia)
    provvedimento_id     TEXT,               -- atto.id_ddl_senato (letture nei due rami, fiducia e voto finale), 'camera_mozione_1-00249', 'senato_mozione_62', 'fiducia_<votazione_id>' (D-69); NULL se il collegamento non è certo
    metodo_collegamento  TEXT,               -- metodi di votazione_atto ('fonte', 'numero_oggetto', 'decisione_documentata') | 'riferimento_mozione' (D-56 c) | 'votazione_fiducia_governo' (D-69)
    motivo_non_collegato TEXT,               -- con provvedimento NULL: 'atto_non_caricato' | 'nessun_riferimento_all_atto'
    problema_dati        TEXT                -- votazione assente dalla fonte ufficiale o totali incoerenti (D-23): serve una nota approvata
);

CREATE TABLE IF NOT EXISTS seduta (
    id               TEXT PRIMARY KEY,       -- 'camera_s0123'
    ramo             TEXT NOT NULL CHECK (ramo IN ('camera', 'senato')),
    numero           INTEGER,
    data             DATE NOT NULL,
    fonte_uri        TEXT
);

CREATE TABLE IF NOT EXISTS votazione (
    id               TEXT PRIMARY KEY,       -- 'camera_2024_0456_012'
    ramo             TEXT NOT NULL CHECK (ramo IN ('camera', 'senato')),
    seduta_id        TEXT REFERENCES seduta(id),
    data             DATE NOT NULL,
    numero           INTEGER,
    oggetto          TEXT NOT NULL,          -- descrizione originale della fonte
    atto_id          TEXT REFERENCES atto(id),  -- NON USATA (D-56, approvata): sempre NULL; il collegamento votazione -> atto è in votazione_atto
    atti_fonte       VARCHAR[],              -- URI degli atti collegati come li dà la fonte (Camera rif_attoCamera/rif_aic)
    -- verifica_numero_legale e controprova (Senato): caricate ma escluse dalle metriche (doc 04)
    tipo             TEXT NOT NULL CHECK (tipo IN ('finale', 'fiducia', 'sfiducia', 'articolo', 'emendamento', 'odg', 'mozione', 'risoluzione', 'pregiudiziale', 'procedurale', 'verifica_numero_legale', 'controprova', 'altro')),
    tipo_fonte       TEXT,                   -- tipo come pubblicato (Camera dc:type, Senato osr:tipoVotazione)
    finale_fonte     BOOLEAN,                -- Camera ocd:votazioneFinale; NULL dove la fonte non lo dà
    fiducia_fonte    BOOLEAN,                -- Camera ocd:richiestaFiducia; NULL dove la fonte non lo dà
    modalita         TEXT NOT NULL CHECK (modalita IN ('nominale', 'segreta', 'alzata_di_mano', 'appello')),
    esito            TEXT CHECK (esito IN ('approvata', 'respinta') OR esito IS NULL),
    presenti         INTEGER,
    votanti          INTEGER,
    favorevoli       INTEGER,
    contrari         INTEGER,
    astenuti         INTEGER,
    maggioranza      INTEGER,
    is_principale    BOOLEAN NOT NULL DEFAULT FALSE,  -- votazione principale, calcolata per regola (D-39)
    sezione          TEXT CHECK (sezione IN ('mozione', 'immunita') OR sezione IS NULL),  -- sezione a parte (D-70), calcolata dallo step `principali`; NULL per le principali
    fonte_id         TEXT REFERENCES fonte(id),
    fonte_uri        TEXT NOT NULL,
    note             TEXT                    -- annotazioni sulla fonte (es. namespace intra, voti da Openpolis D-27)
);

-- TABELLA GRANDE (milioni di righe): esportata anche in Parquet partizionato per ramo/anno
CREATE TABLE IF NOT EXISTS voto (
    votazione_id     TEXT NOT NULL REFERENCES votazione(id),
    persona_id       TEXT NOT NULL REFERENCES persona(id),
    -- voto_segreto: ha partecipato a una votazione segreta, direzione non pubblica (D-41, proposta)
    espressione      TEXT NOT NULL CHECK (espressione IN ('favorevole', 'contrario', 'astenuto', 'non_votante', 'assente', 'missione', 'presidente', 'voto_segreto')),
    gruppo_id        TEXT REFERENCES gruppo(id), -- gruppo AL MOMENTO del voto
    -- Camera: gruppo come scritto sul voto (rif_gruppoParlamentare), anche se non descritto
    -- nell'anagrafica dei gruppi (es. gr4153 "NM-M", D-42); NULL al Senato (il voto non lo riporta)
    gruppo_fonte_id  TEXT,
    -- chi presiedeva la seduta in quella votazione (Camera "Presidente di turno", Senato osr:presidente);
    -- alla Camera, se ha anche un voto espresso, `espressione` è quel voto (D-45)
    presidente_turno BOOLEAN,
    -- stato esplicito del gruppo al voto: 'nessun_gruppo_registrato' solo nei periodi senza
    -- adesione nella fonte ufficiale documentati in periodo_senza_gruppo (D-35)
    stato_gruppo     TEXT NOT NULL CHECK (stato_gruppo IN ('registrato', 'nessun_gruppo_registrato')),
    PRIMARY KEY (votazione_id, persona_id),
    CHECK ((gruppo_id IS NULL) = (stato_gruppo = 'nessun_gruppo_registrato'))
);

-- Voti pubblicati dalla fonte con un parlamentare che non è nell'anagrafica (es. Camera
-- `deputato.rdf/d0_19`, aprile 2024): non si attribuiscono a nessuno, si conservano come pubblicati
-- e li segnala il controllo `voto_non_attribuito` (bloccante, salvo identificativi non validi).
-- Presidenze di Assemblea che la fonte SPARQL non pubblica (Senato: la carica della XIX non c'è),
-- da una pagina ufficiale citata in fonte_uri (data/mappature/presidenze_assemblea.csv, D-50).
-- Nessuna FK: si carica in init_db, prima dell'anagrafica.
CREATE TABLE IF NOT EXISTS presidenza_assemblea_manuale (
    persona_id       TEXT NOT NULL,
    ramo             TEXT NOT NULL CHECK (ramo IN ('camera', 'senato')),
    data_inizio      DATE NOT NULL,
    data_fine        DATE,
    fonte_uri        TEXT NOT NULL,
    note             TEXT,
    PRIMARY KEY (persona_id, ramo, data_inizio)
);

-- Presidenti di Assemblea nel periodo della presidenza: Camera dagli incarichi ufficiali (Ufficio di
-- Presidenza, ruolo presidente, D-47); Senato dalla scheda ufficiale (D-50). Nei dati ufficiali il
-- Presidente non ha voti espressi: per questi periodi presenza e allineamento non si calcolano
-- (metodologia, "Presidenti di Camera e Senato") e al Senato non si ricava `assente`.
CREATE OR REPLACE VIEW presidenza_assemblea AS
SELECT i.persona_id, 'camera' AS ramo, i.data_inizio, i.data_fine, i.fonte_uri
FROM incarico i
WHERE starts_with(i.id, 'camera_') AND i.tipo = 'ufficio_presidenza' AND i.organo = 'UFFICIO DI PRESIDENZA'
  AND lower(i.ruolo) = 'presidente'
UNION ALL
SELECT persona_id, ramo, data_inizio, data_fine, fonte_uri FROM presidenza_assemblea_manuale;

CREATE TABLE IF NOT EXISTS voto_non_attribuito (
    votazione_id     TEXT NOT NULL REFERENCES votazione(id),
    uri_fonte        TEXT NOT NULL,          -- URI del parlamentare come pubblicato
    espressione_fonte TEXT,                  -- valore grezzo (es. dc:type "Favorevole")
    nota_fonte       TEXT,
    gruppo_fonte_id  TEXT
);

-- Conteggi calcolati dall'ETL sui voti individuali COSÌ COME PUBBLICATI dalla fonte,
-- prima della normalizzazione. Servono a distinguere un errore ETL da un'anomalia
-- già presente nei dati ufficiali (D-23). NULL se il dato non è stato calcolato.
CREATE TABLE IF NOT EXISTS conteggio_fonte (
    votazione_id     TEXT PRIMARY KEY REFERENCES votazione(id),
    favorevoli       INTEGER,
    contrari         INTEGER,
    astenuti         INTEGER,
    fonte_uri        TEXT
);

-- Votazioni che esistono (riscontro: dump, numerazione delle sedute, Openpolis come verifica,
-- D-05) ma sono ASSENTI dalla fonte ufficiale. Non sono anomalie di totale: alimentano il
-- controllo `votazioni_mancanti_fonte` (non bloccante, fuori dalla soglia di D-23) e
-- l'elenco nella metodologia (doc 04). Nessuna FK verso votazione: di norma la riga in
-- `votazione` non c'è. I dati di Openpolis qui sono solo descrittivi e non vanno negli export.
CREATE TABLE IF NOT EXISTS votazione_mancante_fonte (
    votazione_id     TEXT PRIMARY KEY,       -- id nel nostro formato, se derivabile dall'id di fonte
    ramo             TEXT NOT NULL CHECK (ramo IN ('camera', 'senato')),
    data             DATE NOT NULL,
    seduta           INTEGER,
    tipo             TEXT,                   -- tipo come da riscontro (es. 'emendamento', 'finale', 'fiducia')
    descrizione      TEXT,
    id_riscontro     TEXT,                   -- es. id Openpolis ('vs19_376_006', 'manual_19_396_1')
    rilevata_da      TEXT NOT NULL CHECK (rilevata_da IN ('openpolis', 'dump', 'numerazione')),
    rilevata_il      DATE NOT NULL
);

-- ---------- Temi e contenuti editoriali ------------------------------

CREATE TABLE IF NOT EXISTS tema (
    id               TEXT PRIMARY KEY,       -- slug da data/mappature/temi.csv
    nome             TEXT NOT NULL,
    descrizione      TEXT,
    ordine           INTEGER,
    parent_id        TEXT REFERENCES tema(id)
);

-- Tema per provvedimento (T2.3, D-63): tabella derivata, ricalcolata da zero dallo step `temi` (etl/classify_temi.py).
-- Unità = provvedimento (atto.id_ddl_senato): tutte le letture hanno lo stesso tema. Nessuna FK (come votazione_atto):
-- i test verificano che tema_id sia in `tema`. Le colonne *_regola conservano il risultato delle regole prima
-- dell'override, così lo step `applica-override` riapplica override_temi.csv senza ricalcolare.
CREATE TABLE IF NOT EXISTS provvedimento_tema (
    provvedimento_id     TEXT PRIMARY KEY,   -- atto.id_ddl_senato, o votazione_documento.documento_id per Doc. II e Doc. XXII (D-70)
    tema_id              TEXT,               -- NULL = nessun tema (motivo_nullo)
    tema_secondario_id   TEXT,               -- solo da override_temi.csv
    metodo               TEXT CHECK (metodo IN ('regola_commissione', 'teseo_parole_chiave', 'override', 'regola_categoria') OR metodo IS NULL),  -- regola_categoria: Doc. II -> istituzioni-riforme (D-70)
    stato                TEXT NOT NULL CHECK (stato IN ('assegnato', 'da_revisionare', 'non_assegnato')),
    confidenza           DOUBLE,             -- solo teseo_parole_chiave: quota del punteggio del primo candidato; NULL senza punteggi positivi
    candidati            TEXT,               -- 'tema:punteggio; …' in ordine
    motivo_nullo         TEXT,               -- 'nessuna_commissione_ne_teseo', 'nessuna_commissione', 'commissione_non_mappata'
    commissioni          TEXT,               -- commissioni primarie del Senato, come pubblicate, separate da ' | '
    descrittori          TEXT,               -- descrittori TESEO del Senato
    principale           BOOLEAN,            -- citato da almeno una votazione principale (D-39, etl/principali.py)
    mappatura_commissioni TEXT,              -- 'approvata' (commissioni_temi.csv) | 'bozza'
    nota_override        TEXT,               -- interna (colonna note di override_temi.csv), non esportata
    tema_fuso_da         TEXT,               -- D-76: tema assegnato prima della fusione dei temi (config.FUSIONE_TEMI); NULL se non cambiato
    tema_secondario_fuso_da TEXT,            -- D-76: idem per il tema secondario (anche se tolto perché uguale al primario)
    tema_regola_id       TEXT,
    metodo_regola        TEXT,
    stato_regola         TEXT,
    motivo_nullo_regola  TEXT
);

-- Tema per votazione (T2.3, D-63): una riga per ogni votazione, derivata (step `temi`). Senza FK verso `votazione`
-- (lo step votazioni cancella e reinserisce le votazioni, come per votazione_atto).
CREATE TABLE IF NOT EXISTS votazione_tema (
    votazione_id     TEXT PRIMARY KEY,
    tema_id          TEXT,                   -- NULL = nessun tema (motivo_nullo)
    metodo           TEXT CHECK (metodo IN ('ereditato', 'numero_odg') OR metodo IS NULL),
    provvedimento_id TEXT,                   -- provvedimento da cui viene il tema (più id separati da virgola se la votazione ne cita più d'uno)
    motivo_nullo     TEXT                    -- 'procedurale', 'nessun_segnale_ufficiale', 'provvedimento_in_revisione', 'provvedimento_senza_tema', 'provvedimenti_con_temi_diversi', 'formato_odg_non_riconosciuto' (D-64), 'numero_odg_*'
);

-- Schede per provvedimento (D-39; chiave cambiata da votazione_id a provvedimento_id in T2.6, D-40 aggiornamento del
-- 20/10/2026): una scheda per provvedimento, uguale per tutte le letture nei due rami. Nessuna FK: il provvedimento è
-- votazione_principale.provvedimento_id (atto.id_ddl_senato o id della mozione), non una tabella.
CREATE TABLE IF NOT EXISTS scheda_editoriale (
    provvedimento_id TEXT PRIMARY KEY,
    titolo_chiaro    TEXT NOT NULL,          -- es. "Conversione del decreto ... (voto finale)"
    cosa_prevede     TEXT NOT NULL,          -- 2-3 frasi neutre, fattuali
    contesto         TEXT,
    stato            TEXT NOT NULL CHECK (stato IN ('bozza', 'revisionata', 'pubblicata')),
    redattore        TEXT,
    revisore         TEXT,
    aggiornata_il    DATE
);

-- note editoriali sulle anomalie di fonte (data/mappature/note_anomalie.csv), su una
-- votazione (totali incoerenti, D-23) o su un mandato (es. collegio incongruente).
-- Nessuna FK: le note si caricano in init_db, prima dei dati da fonte.
CREATE TABLE IF NOT EXISTS nota_anomalia (
    tipo_oggetto     TEXT NOT NULL CHECK (tipo_oggetto IN ('votazione', 'mandato')),
    oggetto_id       TEXT NOT NULL,          -- votazione.id o mandato.id
    nota             TEXT NOT NULL,
    stato            TEXT NOT NULL CHECK (stato IN ('bozza', 'approvata')),
    approvata_da     TEXT,
    approvata_il     DATE,
    PRIMARY KEY (tipo_oggetto, oggetto_id)
);

-- ---------- Tabelle derivate (ricalcolate a ogni run) -----------------

-- Perimetro e regole in docs/04_METODOLOGIA.md e in etl/metrics.py (D-55): solo votazioni nominali e
-- per appello (non segrete, non verifiche del numero legale né controprove); esclusi i voti senza gruppo
-- (D-35) e chi presiede senza voto espresso (D-45, D-48). Posizione NULL solo con motivo esplicito.
CREATE TABLE IF NOT EXISTS posizione_gruppo (
    votazione_id     TEXT NOT NULL REFERENCES votazione(id),
    gruppo_id        TEXT NOT NULL REFERENCES gruppo(id),
    n_membri         INTEGER,                -- membri al voto, compresi assenti e in missione (la soglia "assente" usa n_membri − missione)
    favorevoli       INTEGER,
    contrari         INTEGER,
    astenuti         INTEGER,
    non_votanti      INTEGER,
    assenti          INTEGER,
    missione         INTEGER,
    -- non_votante: presenti almeno al 20% dei membri senza missioni, nessuno F/C/A (D-55)
    posizione        TEXT CHECK (posizione IN ('favorevole', 'contrario', 'astenuto', 'diviso', 'assente', 'non_votante')),
    agreement_index  DOUBLE,                 -- Hix-Noury-Roland, 0..1; NULL senza voti F/C/A
    motivo_non_calcolato TEXT CHECK (motivo_non_calcolato IN ('tutti_in_missione') OR motivo_non_calcolato IS NULL),
    PRIMARY KEY (votazione_id, gruppo_id),
    CHECK ((posizione IS NULL) = (motivo_non_calcolato IS NOT NULL))
);

-- Stesse regole di posizione_gruppo (D-55), sui voti con stato_partito = 'partito' della vista voto_partito:
-- fuori i voti senza gruppo (D-35) e quelli del Misto senza componente (D-49).
CREATE TABLE IF NOT EXISTS posizione_partito (
    votazione_id     TEXT NOT NULL REFERENCES votazione(id),
    partito_id       TEXT NOT NULL REFERENCES partito(id),
    n_membri         INTEGER,                -- membri al voto, compresi assenti e in missione
    favorevoli       INTEGER,
    contrari         INTEGER,
    astenuti         INTEGER,
    non_votanti      INTEGER,
    assenti          INTEGER,
    missione         INTEGER,
    posizione        TEXT CHECK (posizione IN ('favorevole', 'contrario', 'astenuto', 'diviso', 'assente', 'non_votante')),
    agreement_index  DOUBLE,                 -- NULL senza voti F/C/A
    motivo_non_calcolato TEXT CHECK (motivo_non_calcolato IN ('tutti_in_missione') OR motivo_non_calcolato IS NULL),
    PRIMARY KEY (votazione_id, partito_id),
    CHECK ((posizione IS NULL) = (motivo_non_calcolato IS NOT NULL))
);

-- Stesse regole e colonne di posizione_partito (D-55), per le due viste di coalizione (D-66, punto 7; esportata in S2-06):
-- elettorale 2022 (partito.coalizione_2022_id) e maggioranza/opposizione alla data (partito_governo). Derivata, senza FK
-- (come votazione_atto: lo step votazioni cancella e reinserisce le votazioni; coalizione si ricarica in init_db).
CREATE TABLE IF NOT EXISTS posizione_coalizione (
    votazione_id     TEXT NOT NULL,
    coalizione_id    TEXT NOT NULL,
    n_membri         INTEGER,
    favorevoli       INTEGER,
    contrari         INTEGER,
    astenuti         INTEGER,
    non_votanti      INTEGER,
    assenti          INTEGER,
    missione         INTEGER,
    posizione        TEXT CHECK (posizione IN ('favorevole', 'contrario', 'astenuto', 'diviso', 'assente', 'non_votante')),
    agreement_index  DOUBLE,
    motivo_non_calcolato TEXT CHECK (motivo_non_calcolato IN ('tutti_in_missione') OR motivo_non_calcolato IS NULL),
    PRIMARY KEY (votazione_id, coalizione_id),
    CHECK ((posizione IS NULL) = (motivo_non_calcolato IS NOT NULL))
);

-- Percentuali in punti (0-100). Fuori dai conteggi i voti nel periodo della presidenza di Assemblea
-- (D-47, D-50): se non resta alcun voto, conteggi e percentuali sono NULL e motivo_non_calcolato lo dice.
-- ramo 'parlamento' = tutte le votazioni dei due rami insieme (ogni votazione conta per sé, D-39).
CREATE TABLE IF NOT EXISTS statistiche_persona (
    persona_id               TEXT NOT NULL REFERENCES persona(id),
    ramo                     TEXT NOT NULL CHECK (ramo IN ('camera', 'senato', 'parlamento')),
    n_votazioni              INTEGER,        -- votazioni nominali, per appello e segrete durante il mandato
    n_presenze               INTEGER,        -- favorevole + contrario + astenuto + non_votante + presidente + voto_segreto
    n_assenze                INTEGER,
    n_missioni               INTEGER,
    pct_presenza             DOUBLE,         -- presenze / (votazioni − missioni)
    pct_presenza_missioni_assenze DOUBLE,    -- presenze / votazioni (presenza su tutte le votazioni, D-138 D)
    pct_missioni             DOUBLE,         -- missioni / votazioni (D-138 D); con la precedente e le assenze somma 100
    n_votazioni_allineamento INTEGER,        -- voti F/C/A con una posizione F/C/A del proprio gruppo
    n_voti_diversi_gruppo    INTEGER,
    pct_allineamento_gruppo  DOUBLE,
    motivo_non_calcolato     TEXT CHECK (motivo_non_calcolato IN ('presidenza_assemblea') OR motivo_non_calcolato IS NULL),
    n_atti_primo_firmatario  INTEGER,
    n_atti_cofirmatario      INTEGER,
    calcolato_il             TIMESTAMP,
    PRIMARY KEY (persona_id, ramo)
);

-- Profilo per tema (T2.5, D-65 a): solo il tema primario della votazione (votazione_tema.tema_id); le votazioni
-- senza tema non entrano. Quote in punti sulle votazioni con una posizione calcolata (persona: sulle espressioni
-- F/C/A, non votante e assente; missioni e "presidente" fuori); una riga solo se n_votazioni > 0.
-- I gruppi hanno righe solo nel proprio ramo; persone, partiti e coalizioni anche in 'parlamento' (due rami insieme).
-- Presenza per mese (T3.2-dati): stessi voti e stessa formula di statistiche_persona; la somma dei mesi è uguale ai
-- totali del ramo. Nessuna riga per i mesi senza votazioni contate per la persona.
CREATE TABLE IF NOT EXISTS presenza_mensile (
    persona_id       TEXT NOT NULL REFERENCES persona(id),
    ramo             TEXT NOT NULL CHECK (ramo IN ('camera', 'senato')),
    mese             TEXT NOT NULL,          -- AAAA-MM
    n_votazioni      INTEGER NOT NULL,
    n_presenze       INTEGER NOT NULL,
    n_assenze        INTEGER NOT NULL,
    n_missioni       INTEGER NOT NULL,
    pct_presenza     DOUBLE,                 -- presenze / (votazioni − missioni); NULL se tutte missioni
    PRIMARY KEY (persona_id, ramo, mese)
);

CREATE TABLE IF NOT EXISTS profilo_tema (
    soggetto_tipo    TEXT NOT NULL CHECK (soggetto_tipo IN ('persona', 'gruppo', 'partito', 'coalizione')),
    soggetto_id      TEXT NOT NULL,
    ramo             TEXT NOT NULL CHECK (ramo IN ('camera', 'senato', 'parlamento')),
    tema_id          TEXT NOT NULL REFERENCES tema(id),
    solo_principali  BOOLEAN NOT NULL,       -- TRUE = solo votazioni principali (D-39)
    n_votazioni      INTEGER,                -- denominatore delle quote
    pct_favorevole   DOUBLE,
    pct_contrario    DOUBLE,
    pct_astenuto     DOUBLE,
    pct_assente      DOUBLE,
    pct_non_votante  DOUBLE,                 -- "Presenti, non hanno votato", quota a sé (D-55, punto 7)
    pct_diviso       DOUBLE,                 -- solo gruppo, partito e coalizione; NULL per la persona
    n_votazioni_maggioranza INTEGER,         -- votazioni con posizione netta del soggetto e della maggioranza di governo
    pct_con_maggioranza_governo DOUBLE,      -- NULL se n_votazioni_maggioranza = 0
    PRIMARY KEY (soggetto_tipo, soggetto_id, ramo, tema_id, solo_principali)
);

-- Affinità (T2.5): solo posizioni nette (metrics.POSIZIONI_NETTE). Entrambi gli ordini della coppia e la coppia con sé
-- stesso; una riga solo se n_votazioni > 0. Gruppi: camera e senato; partiti anche 'parlamento'.
-- Nessuna chiave primaria: tema_id NULL (= tutti i temi) non è ammesso in una chiave; l'unicità la verificano i test.
CREATE TABLE IF NOT EXISTS affinita (
    soggetto_tipo    TEXT NOT NULL CHECK (soggetto_tipo IN ('gruppo', 'partito')),
    a_id             TEXT NOT NULL,
    b_id             TEXT NOT NULL,
    ramo             TEXT NOT NULL CHECK (ramo IN ('camera', 'senato', 'parlamento')),
    tema_id          TEXT,                   -- NULL = tutti i temi; altrimenti tema primario (D-65)
    n_votazioni      INTEGER NOT NULL,       -- votazioni in cui entrambi hanno una posizione netta
    pct_concordanza  DOUBLE
);

-- ---------- Operatività ----------------------------------------------

CREATE TABLE IF NOT EXISTS sync_log (
    id               TEXT PRIMARY KEY,
    fonte_id         TEXT,
    passo            TEXT,
    inizio           TIMESTAMP,
    fine             TIMESTAMP,
    righe            INTEGER,
    esito            TEXT CHECK (esito IN ('ok', 'warning', 'errore')),
    messaggio        TEXT
);

CREATE TABLE IF NOT EXISTS controllo_qualita (
    run_id           TEXT NOT NULL,
    controllo        TEXT NOT NULL,          -- es. 'totali_votazione', 'persona_senza_gruppo'
    oggetto_id       TEXT,
    gravita          TEXT CHECK (gravita IN ('bloccante', 'warning', 'info')),
    dettaglio        TEXT
);


-- Partito di ogni voto con gruppo (D-40 d, D-49): prima la mappatura per persona, poi quella del
-- gruppo e della componente del Misto alla data del voto. stato_partito NULL = voto non mappato,
-- lo segnala il controllo `voti_senza_partito` (bloccante).
CREATE OR REPLACE VIEW voto_partito AS
WITH base AS (
    SELECT v.votazione_id, v.persona_id, v.gruppo_id, z.data, a.componente
    FROM voto v
    JOIN votazione z ON z.id = v.votazione_id
    LEFT JOIN adesione_gruppo a
           ON a.persona_id = v.persona_id AND a.gruppo_id = v.gruppo_id
          AND z.data BETWEEN a.data_inizio AND coalesce(a.data_fine, DATE '9999-12-31')
    WHERE v.gruppo_id IS NOT NULL
    -- nel giorno di un cambio di componente vale l'adesione nuova (D-32)
    QUALIFY row_number() OVER (PARTITION BY v.votazione_id, v.persona_id ORDER BY a.data_inizio DESC) = 1
)
SELECT b.votazione_id, b.persona_id, b.gruppo_id, b.componente,
       coalesce(mp.stato_partito, mg.stato_partito) AS stato_partito,
       CASE WHEN mp.stato_partito IS NOT NULL THEN mp.partito_id ELSE mg.partito_id END AS partito_id,
       CASE WHEN mp.stato_partito IS NOT NULL THEN 'persona' WHEN mg.stato_partito IS NOT NULL THEN 'gruppo' END AS origine
FROM base b
LEFT JOIN mappa_persona_partito mp
       ON mp.persona_id = b.persona_id
      AND b.data BETWEEN mp.data_inizio AND coalesce(mp.data_fine, DATE '9999-12-31')
LEFT JOIN mappa_gruppo_partito mg
       ON mp.persona_id IS NULL AND mg.gruppo_id = b.gruppo_id
      AND mg.componente IS NOT DISTINCT FROM b.componente
      AND b.data BETWEEN mg.data_inizio AND coalesce(mg.data_fine, DATE '9999-12-31');
