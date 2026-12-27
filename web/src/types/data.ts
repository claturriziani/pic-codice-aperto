// Tipi dei JSON del sito (data/processed/site/), generati da etl/export_schema.py: non modificare a mano.
// Rigenerare con: uv run python etl/export_schema.py
// Un valore null ha accanto il campo `motivo` (mai 0 al posto di un dato mancante). Date: stringhe AAAA-MM-GG.
export const SCHEMA_VERSIONE = 1;

export type Ramo = "camera" | "senato";
export type RamoMetrica = "camera" | "senato" | "parlamento";
export type Posizione = "favorevole" | "contrario" | "astenuto" | "diviso" | "assente" | "non_votante";
export type Espressione = "favorevole" | "contrario" | "astenuto" | "non_votante" | "assente" | "missione" | "presidente" | "voto_segreto";
export type Motivo = "presidenza_assemblea" | "tutti_in_missione" | "nessun_gruppo_registrato" | "misto_nessuna_componente" | "dato_non_disponibile" | "voto_segreto" | "nessuna_posizione_calcolata" | "fonte_non_raggiungibile" | "primo_firmatario_non_indicato_dalla_fonte" | "numero_non_riconosciuto" | "atto_non_caricato" | "nessun_riferimento_all_atto" | "nessuna_votazione" | "solo_missioni";

/** Se uno dei campi elencati nel modello Python (`_campi_motivati`) è null, `motivo` dice perché. */
export interface ConMotivo {
  motivo: Motivo | null;
}

export interface Fonte {
  id: string;
  nome: string;
  url: string | null;
  licenza: string | null;
}

export interface UltimoDato {
  camera: string | null;
  senato: string | null;
}

export interface Busta {
  schema_versione: number;
  fonte: Fonte[];
  aggiornato_il: string;
  ultimo_dato: UltimoDato;
  run_controlli: string;
}

/** Votazioni escluse da una metrica e perché (per ramo). */
export interface VotazioniEscluse {
  ramo: RamoMetrica;
  motivo: "verifica_numero_legale" | "controprova" | "voto_segreto" | "senza_tema" | "assente_dalla_fonte";
  n_votazioni: number;
  escluse_da: string;
}

/** Riga di posizione_gruppo / posizione_partito / posizione_coalizione. */
export interface PosizioneSoggetto extends ConMotivo {
  soggetto_id: string;
  n_membri: number;
  favorevoli: number;
  contrari: number;
  astenuti: number;
  non_votanti: number;
  assenti: number;
  missione: number;
  posizione: Posizione | null;
  agreement_index: number | null;
}

/** Media dell'Agreement Index (doc 04, §Coesione) sulle votazioni con almeno un voto F/C/A. */
export interface Coesione extends ConMotivo {
  ramo: RamoMetrica;
  media_tutte: number | null;
  n_votazioni_tutte: number;
  media_principali: number | null;
  n_votazioni_principali: number;
}

/** Riga di profilo_tema (solo righe con n_votazioni > 0: una riga mancante è "Dato non disponibile"). */
export interface Profilo {
  soggetto_tipo: "persona" | "gruppo" | "partito" | "coalizione";
  soggetto_id: string;
  ramo: RamoMetrica;
  tema_id: string;
  solo_principali: boolean;
  n_votazioni: number;
  pct_favorevole: number;
  pct_contrario: number;
  pct_astenuto: number;
  pct_assente: number;
  pct_non_votante: number;
  pct_diviso: number | null;
  n_votazioni_maggioranza: number;
  pct_con_maggioranza_governo: number | null;
}

/** Coppia (a_id <= b_id: la matrice è simmetrica, doc 04); tema_id null = tutti i temi. */
export interface Affinita {
  soggetto_tipo: "gruppo" | "partito";
  a_id: string;
  b_id: string;
  ramo: RamoMetrica;
  tema_id: string | null;
  n_votazioni: number;
  pct_concordanza: number;
}

/** Riga di votazione_atto (D-56, D-57, D-69): il metodo c'è sempre; testo_pubblico per i metodi che lo richiedono. */
export interface Collegamento extends ConMotivo {
  atto_uri: string;
  atto_id: string | null;
  metodo: "fonte" | "numero_oggetto" | "decisione_documentata";
  motivo_non_collegato: string | null;
  testo_pubblico: string | null;
}

/** votazione_documento (D-70). */
export interface Documento {
  documento_id: string;
  numero_romano: string;
  numero: string;
  tipo_documento: string | null;
  titolo: string | null;
  metodo: "fonte" | "numero_oggetto";
  fonte_uri: string | null;
}

/** Votazione nei file dei temi (temi/<id>.json): i campi di VotazioneBreve senza il titolo, che per costruzione è il titolo del provvedimento del gruppo (`ProvvedimentoTema.provvedimento.titolo`); ripeterlo su ogni votazione porterebbe il file più grande oltre config.EXPORT_MAX_BYTE. */
export interface VotazioneTema {
  id: string;
  ramo: Ramo;
  data: string;
  seduta: number | null;
  numero: number | null;
  oggetto: string;
  tipo: string;
  modalita: "nominale" | "segreta" | "alzata_di_mano" | "appello";
  voto_segreto: boolean;
  esito: "approvata" | "respinta" | null;
  presenti: number | null;
  votanti: number | null;
  favorevoli: number | null;
  contrari: number | null;
  astenuti: number | null;
  is_principale: boolean;
  categoria: string | null;
  sezione: "mozione" | "immunita" | null;
  provvedimento_id: string | null;
  tema_id: string | null;
  fonte: string;
  fonte_uri: string;
  nota_anomalia: string | null;
  oggetto_breve: string;
}

export interface VotazioneBreve extends VotazioneTema {
  titolo_breve: string | null;
  titolo_breve_fonte_uri: string | null;
  motivo_titolo_breve: "provvedimento_senza_titolo" | "nessun_atto_collegato" | "piu_atti_collegati" | "atto_senza_titolo" | null;
}

export interface AttoProvvedimento {
  atto_id: string | null;
  atto_uri: string | null;
  ramo: Ramo | null;
  numero: string | null;
  titolo: string | null;
  tipo: string | null;
  data_presentazione: string | null;
  stato: string | null;
  legge_numero: string | null;
  legge_data: string | null;
  url_normattiva: string | null;
  fonte_uri: string | null;
  motivo_non_collegato: string | null;
}

export interface Scheda {
  titolo_chiaro: string;
  cosa_prevede: string;
  contesto: string | null;
  aggiornata_il: string | null;
}

export interface TappaPercorso {
  votazione_id: string;
  ramo: Ramo;
  data: string;
  tipo: string;
  categoria: string;
  esito: "approvata" | "respinta" | null;
  fonte: string;
}

export interface Provvedimento extends ConMotivo {
  id: string;
  tipo: "ddl" | "mozione" | "documento" | "fiducia_governo";
  titolo: string | null;
  titolo_fonte_uri: string | null;
  tema_id: string | null;
  tema_secondario_id: string | null;
  metodo_tema: string | null;
  motivo_senza_tema: string | null;
  atti: AttoProvvedimento[];
  documento: Documento | null;
  scheda: Scheda | null;
  percorso: TappaPercorso[];
}

/** Atto del provvedimento nelle liste (tema, indice): numero e link; titolo e stato sono nella pagina della votazione. */
export interface AttoBreve {
  atto_id: string | null;
  ramo: Ramo | null;
  numero: string | null;
  fonte_uri: string | null;
  motivo_non_collegato: string | null;
}

export interface ProvvedimentoBreve extends ConMotivo {
  id: string;
  tipo: "ddl" | "mozione" | "documento" | "fiducia_governo";
  titolo: string | null;
  titolo_fonte_uri: string | null;
  tema_id: string | null;
  tema_secondario_id: string | null;
  metodo_tema: string | null;
  motivo_senza_tema: string | null;
  atti: AttoBreve[];
  documento: Documento | null;
  scheda: Scheda | null;
}

export interface Voto {
  persona_id: string;
  espressione: Espressione;
  gruppo_id: string | null;
  stato_gruppo: "registrato" | "nessun_gruppo_registrato";
  partito_id: string | null;
  stato_partito: "partito" | "misto_nessuna_componente" | null;
  presidente_turno: boolean | null;
}

export interface Conteggi {
  ramo: RamoMetrica;
  n_votazioni: number;
  n_votazioni_principali: number;
  n_provvedimenti_principali: number;
  n_votazioni_mozioni: number;
  n_votazioni_immunita: number;
  n_voti: number;
  n_persone: number;
}

export interface VotazioneOpenpolis {
  votazione_id: string;
  ramo: Ramo;
  data: string;
  n_voti: number;
  fonte_uri: string;
  nota_anomalia: string | null;
}

/** Firme dei progetti di legge con una data di ritiro nella fonte, per ramo (D-125): non contano nel profilo e restano nel dataset aperto (`firme`) con la data del ritiro. Numeri della Metodologia, «Firme ritirate». */
export interface FirmeRitirate {
  ramo: Ramo;
  n: number;
  n_primo_firmatario: number;
  n_cofirmatario: number;
}

export interface Meta extends Busta {
  aggiornato_il_ramo: Record<string, string | null> | null;
  aggiornamento: Record<string, number> | null;
  conteggi: Conteggi[];
  firme_ritirate: FirmeRitirate[];
  votazioni_escluse: VotazioniEscluse[];
  votazioni_openpolis: VotazioneOpenpolis[];
  n_votazioni_mancanti_fonte: Record<string, number>;
  n_anomalie_fonte: Record<string, number>;
  soglie: Record<string, number>;
}

export interface Kpi extends ConMotivo {
  ramo: RamoMetrica;
  n_votazioni: number;
  n_votazioni_aula: number;
  n_votazioni_principali: number;
  n_fiducie: number;
  n_leggi: number;
  n_leggi_conversione: number;
  presenza_mediana: number | null;
  etichette: Record<string, string>;
  n_persone_presenza: number;
}

export interface Seggi {
  gruppo_id: string;
  nome: string;
  sigla: string | null;
  seggi: number;
}

/** Seggi di un gruppo a una data: nome e sigla della denominazione in vigore alla data; nome breve con la regola di D-89 (c) applicata a quella sigla. */
export interface SeggiAllaData {
  gruppo_id: string;
  nome: string;
  sigla: string | null;
  nome_breve: string | null;
  seggi: number;
}

/** Seggi del ramo (D-38): seggi_totali = seggi elettivi (config.SEGGI_ELETTIVI) + parlamentari non elettivi in carica; seggi_vacanti = seggi elettivi − parlamentari elettivi in carica; vacanti_dal = giorno successivo all'ultimo giorno con più seggi elettivi occupati di oggi (dai mandati ufficiali), null senza seggi vacanti o se non ricavabile. senza_gruppo: parlamentari in carica senza adesione aperta nella fonte (D-155), con il periodo di D-35 se documentato; seggi dei gruppi + senza_gruppo = in_carica. */
export interface Composizione extends ConMotivo {
  ramo: Ramo;
  alla_data: string;
  in_carica: number;
  seggi_totali: number;
  seggi_vacanti: number;
  vacanti_dal: string | null;
  vacanti_fonte_uri: string[];
  senza_gruppo: SenzaGruppo[];
  gruppi: Seggi[];
}

/** Parlamentare in carica alla data senza adesione a un gruppo nella fonte: periodo documentato di D-35 (fonte_uri della scheda ufficiale) o, se non documentato, motivo `dato_non_disponibile`. */
export interface SenzaGruppo extends ConMotivo {
  persona_id: string;
  fonte_uri: string | null;
}

/** Composizione di un ramo a una data (D-92 (b)), ricostruita dalle adesioni e dai mandati con date; stesse formule di Composizione per seggi totali e vacanti (D-38). Gruppi con nome e sigla della denominazione in vigore alla data. Somma dei seggi dei gruppi + persone senza gruppo + seggi vacanti = seggi_totali (test). */
export interface ComposizioneAllaData {
  ramo: Ramo;
  alla_data: string;
  in_carica: number;
  seggi_totali: number;
  seggi_vacanti: number;
  senza_gruppo: SenzaGruppo[];
  gruppi: SeggiAllaData[];
}

export interface CellaHeatmap {
  tema_id: string;
  coalizione_id: string;
  ramo: RamoMetrica;
  n_votazioni: number;
  pct_favorevole: number;
}

export interface Home extends Busta {
  kpi: Kpi[];
  composizione: Composizione[];
  composizione_2022: ComposizioneAllaData[];
  heatmap: CellaHeatmap[];
  ultime_principali: VotazioneBreve[];
}

export interface Tema {
  id: string;
  nome: string;
  descrizione: string | null;
}

/** Posizione di ogni gruppo e partito su una votazione (null = non calcolata, il motivo è nella pagina della votazione). */
export interface PosizioniVotazione {
  gruppi: Record<string, Posizione | null>;
  partiti: Record<string, Posizione | null>;
}

export interface PosizioniTema extends Busta {
  tema_id: string;
  posizioni: Record<string, PosizioniVotazione>;
}

export interface ProvvedimentoTema extends ConMotivo {
  provvedimento: ProvvedimentoBreve | null;
  votazioni: VotazioneTema[];
}

export interface PaginaTema extends Busta {
  tema: Tema;
  n_votazioni_tema: Record<string, number>;
  n_votazioni_principali_tema: Record<string, number>;
  n_votazioni_tema_per_tipo: Record<string, Record<string, number>>;
  provvedimenti: ProvvedimentoTema[];
  profili: Profilo[];
  votazioni_escluse: VotazioniEscluse[];
}

export interface GruppoRamo {
  id: string;
  nome: string;
  sigla: string | null;
  seggi: number;
  coesione: Coesione;
}

export interface PaginaRamo extends Busta {
  ramo: Ramo;
  composizione: Composizione;
  kpi: Kpi;
  gruppi: GruppoRamo[];
  affinita: Affinita[];
  votazioni_escluse: VotazioniEscluse[];
}

export interface PeriodoGoverno {
  partito_id: string;
  governo_id: string;
  ruolo: "maggioranza" | "opposizione" | "appoggio_esterno";
  data_inizio: string;
  data_fine: string | null;
  fonte_uri: string | null;
}

/** Posizione del soggetto su una votazione principale. */
export interface PosizioneVotazione extends ConMotivo {
  votazione_id: string;
  posizione: Posizione | null;
  agreement_index: number | null;
}

export interface PaginaCoalizione extends Busta {
  id: string;
  nome: string;
  tipo: "elettorale_2022" | "governo";
  partiti: string[];
  periodi_governo: PeriodoGoverno[];
  coesione: Coesione[];
  profili: Profilo[];
  posizioni_principali: PosizioneVotazione[];
  votazioni_escluse: VotazioniEscluse[];
}

export interface Membro {
  persona_id: string;
  ramo: Ramo;
  dal: string;
  al: string;
  n_voti: number;
}

export interface MappaGruppo {
  gruppo_id: string;
  componente: string | null;
  data_inizio: string;
  data_fine: string | null;
  fonte_uri: string;
}

/** Dal primo all'ultimo giorno in cui il partito risulta in un ramo, dalle righe di mappa_gruppo_partito e mappa_persona_partito con stato 'partito' (D-165). al null = ancora presente alla data dei dati. */
export interface PeriodoInParlamento {
  ramo: RamoMetrica;
  dal: string;
  al: string | null;
  fonte_uri_dal: string;
  fonte_uri_al: string | null;
  dopo_composizione_2022: boolean;
}

export interface PaginaPartito extends Busta {
  id: string;
  nome: string;
  sigla: string | null;
  nome_breve: string | null;
  coalizione_2022_id: string | null;
  periodi_governo: PeriodoGoverno[];
  gruppi: MappaGruppo[];
  periodi_in_parlamento: PeriodoInParlamento[];
  membri: Membro[];
  coesione: Coesione[];
  profili: Profilo[];
  affinita: Affinita[];
  posizioni_principali: PosizioneVotazione[];
  votazioni_escluse: VotazioniEscluse[];
}

export interface Denominazione {
  nome: string;
  sigla: string | null;
  data_inizio: string;
  data_fine: string | null;
  fonte_uri: string | null;
}

/** Nome del gruppo in un periodo (U2b, decisione della redazione del 07/11/2026). Senato: le denominazioni ufficiali con date (`origine` = "denominazione"). Camera: la fonte pubblica solo il nome attuale; i nomi precedenti sono quelli scritti nelle etichette ufficiali degli incarichi del gruppo (`origine` = "incarichi", fonte_uri = primo incarico con quel nome): un periodo inizia con il primo incarico registrato con quel nome e finisce il giorno prima del primo incarico con il nome successivo. Il nome attuale ufficiale vale alla data dei dati (data_inizio null se la fonte non pubblica quando è cominciato). Alla data d vale il periodo che contiene d; alla data dei dati, il nome attuale. */
export interface DenominazioneAllaData {
  nome: string;
  sigla: string | null;
  data_inizio: string | null;
  data_fine: string | null;
  origine: "denominazione" | "incarichi" | "attuale";
  fonte_uri: string | null;
  nome_breve: string | null;
}

export interface Adesione {
  persona_id: string;
  gruppo_id: string;
  componente: string | null;
  data_inizio: string;
  data_fine: string | null;
  fonte_uri: string | null;
}

/** Percorso di una persona nel gruppo (D-100, U2b): solo date pubblicate nelle adesioni e nei mandati, nulla dedotto. */
export interface PercorsoMembro {
  persona_id: string;
  blocco: "dall_inizio" | "entrato_dopo" | "uscito";
  data_ingresso: string;
  provenienza_gruppo_id: string | null;
  data_uscita: string | null;
  destinazione_gruppo_id: string | null;
  mandato_cessato_il: string | null;
  fonte_uri: string | null;
}

export interface PaginaGruppo extends Busta {
  id: string;
  ramo: Ramo;
  nome: string;
  sigla: string | null;
  nome_breve: string | null;
  data_inizio: string | null;
  data_fine: string | null;
  fonte_uri: string | null;
  denominazioni: Denominazione[];
  seggi: number;
  adesioni: Adesione[];
  partiti: MappaGruppo[];
  coesione: Coesione[];
  profili: Profilo[];
  affinita: Affinita[];
  posizioni_principali: PosizioneVotazione[];
  votazioni_escluse: VotazioniEscluse[];
  membri_2022: string[];
  membri_2022_alla_data: string;
  motivo_membri_2022: "gruppo_costituito_dopo_la_data" | "nessun_membro_alla_data" | null;
  membri_oggi: string[];
  membri_oggi_alla_data: string;
  percorsi_membri: PercorsoMembro[];
  denominazioni_alla_data: DenominazioneAllaData[];
  seggi_costituzione: number;
  seggi_costituzione_alla_data: string;
  file_posizioni_tutte: string | null;
  n_posizioni_tutte: number;
}

export interface Mandato {
  id: string;
  ramo: Ramo;
  tipo: string | null;
  data_inizio: string;
  data_fine: string | null;
  motivo_fine: string | null;
  circoscrizione: string | null;
  collegio: string | null;
  sistema: string | null;
  lista_elezione: string | null;
  fonte_uri: string | null;
  nota_anomalia: string | null;
}

export interface Incarico {
  tipo: string;
  organo: string;
  ruolo: string | null;
  data_inizio: string | null;
  data_fine: string | null;
  fonte_uri: string | null;
}

export interface Periodo {
  ramo: Ramo;
  data_inizio: string;
  data_fine: string | null;
  fonte_uri: string;
}

export interface PartitoPeriodo {
  partito_id: string | null;
  stato_partito: "partito" | "misto_nessuna_componente";
  ramo: Ramo;
  dal: string;
  al: string;
  n_voti: number;
}

export interface Statistiche extends ConMotivo {
  ramo: RamoMetrica;
  n_votazioni: number | null;
  n_presenze: number | null;
  n_assenze: number | null;
  n_missioni: number | null;
  pct_presenza: number | null;
  pct_presenza_missioni_assenze: number | null;
  pct_missioni: number | null;
  n_votazioni_allineamento: number | null;
  n_voti_diversi_gruppo: number | null;
  pct_allineamento_gruppo: number | null;
}

/** Presenza in un mese (AAAA-MM), stessa formula e stessi voti di Statistiche; la somma dei mesi dà i totali del ramo. */
export interface PresenzaMese extends ConMotivo {
  mese: string;
  ramo: Ramo;
  n_votazioni: number;
  n_presenze: number;
  n_assenze: number;
  n_missioni: number;
  pct_presenza: number | null;
}

export interface VotoPrincipale extends ConMotivo {
  votazione_id: string;
  espressione: Espressione;
  gruppo_id: string | null;
  posizione_gruppo: Posizione | null;
  diverso_dal_gruppo: boolean | null;
}

export interface AttoFirmato {
  atto_id: string;
  ramo: Ramo;
  numero: string | null;
  titolo: string;
  stato: string | null;
  data_presentazione: string | null;
  fonte_uri: string | null;
}

/** Condizioni d'uso della foto ufficiale (D-92 (e)): stato della verifica e pagina ufficiale consultata. Il sito mostra la foto solo con stato `consentita` e la scelta della redazione; altrimenti le iniziali. */
export interface FotoLicenza {
  stato: "consentita" | "non_chiara" | "non_consentita";
  fonte_uri: string;
  verificata_il: string;
}

export interface Parlamentare extends Busta {
  id: string;
  nome: string;
  cognome: string;
  nome_fonte: string | null;
  cognome_fonte: string | null;
  genere: string | null;
  data_nascita: string | null;
  luogo_nascita: string | null;
  foto_url: string | null;
  foto_licenza: FotoLicenza | null;
  uri_camera: string | null;
  uri_senato: string | null;
  fonte_uri: string | null;
  mandati: Mandato[];
  adesioni: Adesione[];
  partiti: PartitoPeriodo[];
  periodi_senza_gruppo: Periodo[];
  presidenze_assemblea: Periodo[];
  incarichi: Incarico[];
  statistiche: Statistiche[];
  presenze_mensili: PresenzaMese[];
  profili: Profilo[];
  voti_principali: VotoPrincipale[];
  file_senza_tema: string[];
  n_atti_primo_firmatario: number;
  n_atti_cofirmatario: number;
  atti_primo_firmatario: AttoFirmato[];
}

export interface VoceParlamentare extends ConMotivo {
  id: string;
  nome: string;
  cognome: string;
  rami: Ramo[];
  in_carica: boolean;
  data_fine_mandato: string | null;
  gruppo_id: string | null;
  partito_id: string | null;
  circoscrizione: string | null;
  pct_presenza: number | null;
  pct_presenza_missioni_assenze: number | null;
  pct_missioni: number | null;
  pct_allineamento_gruppo: number | null;
}

export interface IndiceParlamentari extends Busta {
  parlamentari: VoceParlamentare[];
}

export interface PaginaVotazione extends Busta {
  votazione: VotazioneBreve;
  collegamenti: Collegamento[];
  documenti: Documento[];
  provvedimento: Provvedimento | null;
  motivo_senza_provvedimento: string | null;
  posizioni_gruppi: PosizioneSoggetto[];
  posizioni_partiti: PosizioneSoggetto[];
  posizioni_coalizioni: PosizioneSoggetto[];
  voti: Voto[] | null;
  motivo_senza_voti: "voto_segreto" | null;
  testo_voto_segreto: string | null;
}

/** Votazione principale nell'indice: i campi per i filtri (doc 05); il resto è nella pagina della votazione. */
export interface VotazioneIndice {
  id: string;
  ramo: Ramo;
  data: string;
  tipo: string;
  categoria: string | null;
  esito: "approvata" | "respinta" | null;
  tema_id: string | null;
  fonte: string;
  oggetto: string;
  titolo_breve: string | null;
  titolo_breve_fonte_uri: string | null;
  motivo_titolo_breve: "provvedimento_senza_titolo" | "nessun_atto_collegato" | "piu_atti_collegati" | "atto_senza_titolo" | null;
  oggetto_breve: string;
}

export interface VoceIndiceVotazioni extends ConMotivo {
  provvedimento_id: string | null;
  tipo: "ddl" | "mozione" | "documento" | "fiducia_governo" | null;
  titolo: string | null;
  tema_id: string | null;
  votazioni: VotazioneIndice[];
}

export interface BloccoIndiceVotazioni extends Busta {
  blocco: number;
  provvedimenti: VoceIndiceVotazioni[];
}

export interface VoceBlocco {
  blocco: number;
  file: string;
  dal: string;
  al: string;
  n_provvedimenti: number;
  n_votazioni: number;
}

export interface IndiceVotazioni extends Busta {
  blocchi: VoceBlocco[];
}

export interface BloccoArchivio extends Busta {
  blocco: number;
  votazioni: VotazioneBreve[];
}

export interface VoceArchivio {
  blocco: number;
  file: string;
  ramo: Ramo;
  dal: string;
  al: string;
  n_votazioni: number;
}

export interface IndiceArchivio extends Busta {
  blocchi: VoceArchivio[];
}

export interface FileAffinita extends Busta {
  ramo: RamoMetrica;
  soggetto_tipo: "gruppo" | "partito";
  affinita: Affinita[];
}

export interface IndiceAffinita extends Busta {
  file: Record<string, string>;
}

export interface Firmatario {
  testo: string;
  senatore_uri: string | null;
}

export interface AttoMozioneSenato {
  atto_uri: string;
  data_presentazione: string | null;
  testo_uri: string | null;
  firmatari: Firmatario[];
}

export interface VotazioneSezione {
  id: string;
  data: string;
  oggetto: string;
  esito: "approvata" | "respinta" | null;
  favorevoli: number | null;
  contrari: number | null;
  astenuti: number | null;
  modalita: string;
  fonte_uri: string;
}

export interface Mozione extends ConMotivo {
  id: string;
  ramo: Ramo;
  numero: string | null;
  titolo: string | null;
  titolo_fonte_uri: string | null;
  primo_firmatario: string | null;
  primo_firmatario_persona_id: string | null;
  primo_firmatario_fonte_uri: string | null;
  testo_uri: string | null;
  atti_fonte_uri: string[];
  firmatari: AttoMozioneSenato[];
  etichetta: string;
  votazioni: VotazioneSezione[];
}

export interface SezioneMozioni extends Busta {
  ramo: Ramo;
  blocco: number;
  mozioni: Mozione[];
}

export interface VoceMozioni {
  file: string;
  ramo: Ramo;
  n_mozioni: number;
  n_votazioni: number;
}

export interface IndiceMozioni extends Busta {
  etichetta: string;
  blocchi: VoceMozioni[];
}

export interface Immunita {
  votazione: VotazioneBreve;
  documenti: Documento[];
  voti_pubblici: boolean;
  testo_voto_segreto: string | null;
}

export interface SezioneImmunita extends Busta {
  votazioni: Immunita[];
}

/** Mozione della sezione a parte (D-70), come nell'export delle sezioni. */
export interface RiferimentoMozione {
  mozione_id: string;
  numero: string | null;
  titolo: string | null;
  titolo_fonte_uri: string | null;
  testo_uri: string | null;
}

export interface VotazioneSenzaTema {
  votazione_id: string;
  data: string;
  ramo: Ramo;
  oggetto: string;
  tipo: string;
  motivo_senza_tema: string;
  sezione: "mozione" | "immunita" | null;
  esito: "approvata" | "respinta" | null;
  mozione: RiferimentoMozione | null;
  documenti: Documento[];
  fonte: string;
  fonte_uri: string;
}

export interface BloccoSenzaTema extends Busta {
  ramo: Ramo;
  anno: number;
  blocco: number;
  votazioni: VotazioneSenzaTema[];
}

export interface VoceSenzaTema {
  file: string;
  ramo: Ramo;
  anno: number;
  blocco: number;
  dal: string;
  al: string;
  n_votazioni: number;
}

export interface IndiceSenzaTema extends Busta {
  n_votazioni: Record<string, number>;
  per_motivo: Record<string, Record<string, number>>;
  blocchi: VoceSenzaTema[];
}

/** Voti di una persona nelle votazioni senza tema: coppie (votazione_id, espressione); i dati della votazione sono nel catalogo votazioni_senza_tema/. Stesso perimetro della presenza; fuori il periodo della presidenza di Assemblea e `presidente` senza voto espresso (D-66). Voto segreto: la direzione del voto non è pubblica. */
export interface ParlamentareSenzaTema extends Busta {
  persona_id: string;
  anno: number | null;
  n_votazioni: number;
  per_motivo: Record<string, number>;
  per_espressione: Record<string, number>;
  testo_voto_segreto: string;
  voti: [string, Espressione][];
}

/** Riga compatta di una votazione nel catalogo per le posizioni di un gruppo su tutte le votazioni (U2b). */
export interface VotazioneCatalogo {
  i: string;
  d: string;
  e: "a" | "r" | null;
  t: string | null;
  k: number | null;
  o: string;
  u: string;
  p: boolean;
}

/** Blocco del catalogo delle votazioni di un ramo con almeno una posizione di gruppo, dalla più recente (U2b). L'ordine globale (blocco 1, poi 2…) è quello della stringa `posizioni` di gruppi/posizioni/<id>.json. */
export interface BloccoCatalogo extends Busta {
  ramo: Ramo;
  blocco: number;
  n_blocchi: number;
  da_indice: number;
  titoli: string[];
  votazioni: VotazioneCatalogo[];
}

/** Posizione del gruppo in ogni votazione del catalogo del ramo, un carattere per riga nell'ordine del catalogo: F favorevole, C contrario, A astenuto, D diviso, N presenti non votanti, S assente, M posizione non calcolata (tutti in missione), «-» nessuna posizione (votazione fuori dal periodo del gruppo). */
export interface PosizioniGruppoTutte extends Busta {
  gruppo_id: string;
  ramo: Ramo;
  n_votazioni_catalogo: number;
  file_catalogo: string[];
  posizioni: string;
}
