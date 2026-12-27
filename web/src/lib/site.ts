// Interruttore unico per l'indicizzazione. Il prototipo non è pubblico né indicizzato (D-54).
// In produzione si builda con PIC_PRODUZIONE=1: scompaiono il meta robots noindex,
// il divieto in robots.txt e la scritta del prototipo, e compaiono gli indirizzi canonici. Vedi web/README.md.
export const PRODUZIONE = process.env.PIC_PRODUZIONE === "1";

/**
 * Nome del progetto in un solo punto (D-91). Ogni testo del sito legge da qui; l'equivalente per il dataset aperto
 * è PROGETTO_NOME in etl/config.py. «in chiaro» è minuscolo nei testi; il maiuscolo del marchio e del titolo della
 * home è solo stile (text-transform), il testo resta «Parlamento in chiaro».
 */
export const PROGETTO = {
  nome: "Parlamento in chiaro",
  sigla: "PIC",
  url: "https://www.parlamentoinchiaro.it",
  /** Unico indirizzo del sito: segnalazioni, rettifiche, privacy, marchio (doc 18, G5). Dominio da attivare (D-91 (i)). */
  email: "info@parlamentoinchiaro.it",
} as const;

/** Titolare del sito (risposta della redazione del 18/11/2026, doc 18): persona fisica, con il profilo LinkedIn ovunque compare il nome. */
export const TITOLARE = {
  nome: "Claudio Turriziani",
  linkedin: "https://www.linkedin.com/in/claudio-turriziani-73703b113/",
} as const;

export const NOME_SITO = PROGETTO.nome;
/** Le due righe del nome: «Parlamento» / «in chiaro» (marchio e titolo della home). */
export const [NOME_RIGA_1, ...RESTO_NOME] = PROGETTO.nome.split(" ");
export const NOME_RIGA_2 = RESTO_NOME.join(" ");

/** Descrizione del sito: metadati (layout.tsx) e piè di pagina (v3.1, «marchio + frase»). */
export const DESCRIZIONE_SITO = "Come hanno votato e operato i gruppi, i partiti e i parlamentari di Camera e Senato nella XIX legislatura.";

export const SCRITTA_PROTOTIPO = "Prototipo – dati parziali in verifica";

/**
 * Collegamento «Codice su GitHub» nel piè di pagina (D-92 (f)): solo se il repository è pubblico. Il repository diventa
 * pubblico al lancio, dopo il controllo dei dati sensibili e la scelta della licenza del codice (D-10); i passi sono nella
 * checklist di lancio (prompts/settimana-5/06_checklist_lancio.md). Fino ad allora falso: la voce non compare.
 */
export const REPOSITORY_PUBBLICO: boolean = false;
export const REPOSITORY_URL = "https://github.com/claturriziani/parlamentoinchiaro";

/** Oggetti già compilati delle email (doc 18, G5 e S3): un solo indirizzo, un oggetto per richiesta. */
export const mailto = (oggetto: string, corpo?: string) =>
  `mailto:${PROGETTO.email}?subject=${encodeURIComponent(oggetto)}${corpo ? `&body=${encodeURIComponent(corpo)}` : ""}`;
