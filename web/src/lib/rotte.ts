import { PROGETTO } from "./site";
// Pagine che esistono davvero (regola comune B7: o la pagina esiste o il collegamento non c'è).
// Le route segnaposto (components/Segnaposto.tsx) non contano: un collegamento si attiva qui quando il task che
// realizza la pagina è chiuso, e i test sui collegamenti lo verificano. È l'unico punto che attiva un collegamento.
export const PAGINE_ATTIVE = {
  /** Pagina di una votazione principale (U3). */
  votazione: true,
  /** Elenco /votazioni (U3). */
  votazioni: true,
  /** Elenco /gruppi e pagine /gruppi/<id> (U2b). */
  gruppi: true,
  /** Profilo /parlamentari/<slug> (U4, perimetro ridotto di docs/15 D8). */
  parlamentare: true,
  /** Elenco /partiti e pagina di un partito /partiti/<id> (U4, D-96 D1: versione ridotta, fuori dal menu). */
  partito: true,
  /** Report di un tema (rinviati dopo il lancio, D-96 D4). */
  reportTema: false,
  /** Pagine istituzionali (U5, 11/11/2026): testi caricati, anche in bozza con l'etichetta «Testo provvisorio» (D-113). */
  /** /dati e /chi-siamo tolte il 18/11/2026 (doc 18, G1 e G3): redirect permanenti in vercel.json. */
  segnala: true,
  notelegali: true,
  privacy: true,
  terminiUso: true,
} as const;

/** Pagina di una votazione: null finché non esiste (U3). */
export const hrefVotazione = (id: string): string | null => (PAGINE_ATTIVE.votazione ? `/votazioni/${id}/` : null);
/** Report di un tema: null finché non esiste. */
export const hrefReportTema = (id: string): string | null => (PAGINE_ATTIVE.reportTema ? `/report/temi/${id}/` : null);
/** Pagina di un gruppo (U2b); con `tema` filtrata su un tema, sezione «Votazioni» (D-102). */
export const hrefGruppo = (id: string, tema?: string): string | null =>
  (PAGINE_ATTIVE.gruppi ? `/gruppi/${id}/${tema ? `?tema=${encodeURIComponent(tema)}#votazioni` : ""}` : null);
/** Profilo di un parlamentare (U4). */
export const hrefParlamentare = (slug: string): string | null => (PAGINE_ATTIVE.parlamentare ? `/parlamentari/${slug}/` : null);
/** Pagina di un partito (U4). */
export const hrefPartito = (id: string): string | null => (PAGINE_ATTIVE.partito ? `/partiti/${id}/` : null);

export interface VoceMenu {
  id: string;
  href: string;
  etichetta: string;
  /** La voce compare solo se la sua pagina esiste (B7). */
  attiva: boolean;
  /** Prefissi dei percorsi in cui la voce è quella corrente. */
  percorsi: string[];
}

/** Menu principale di D-99 (supera D-92 (a) per «Gruppi e parlamentari») con cinque voci dopo D-117, in quest'ordine. «Temi» porta alla sezione dei
 * temi della home (D-114); /temi resta raggiungibile da «Tutti i temi →» della sezione. */
export const VOCI_MENU: VoceMenu[] = [
  { id: "temi", href: "/#temi", etichetta: "Temi", attiva: true, percorsi: ["/temi/"] },
  { id: "gruppi", href: "/gruppi/", etichetta: "Gruppi", attiva: PAGINE_ATTIVE.gruppi, percorsi: ["/gruppi/"] },
  { id: "parlamentari", href: "/parlamentari/", etichetta: "Parlamentari", attiva: true, percorsi: ["/parlamentari/"] },
  { id: "votazioni", href: "/votazioni/", etichetta: "Votazioni", attiva: PAGINE_ATTIVE.votazioni, percorsi: ["/votazioni/"] },
  { id: "cos-e-pic", href: "/cos-e-pic/", etichetta: "Cos’è PIC", attiva: true, percorsi: ["/cos-e-pic/"] },
];

export const vociMenuAttive = () => VOCI_MENU.filter((v) => v.attiva);
export const voceCorrente = (percorso: string, v: VoceMenu) => v.percorsi.some((p) => percorso.startsWith(p) || `${percorso}/` === p);

/** Piè di pagina di D-92 (f): tre colonne; una voce compare solo se la pagina esiste (B7), una colonna vuota non compare. */
export interface VocePiede { href: string; etichetta: string; attiva: boolean; esterna?: boolean; posta?: boolean }
export function colonnePiede(repositoryPubblico: boolean, repositoryUrl: string): { titolo: string; voci: VocePiede[] }[] {
  // Colonne del doc 18 (C2, approvato dalla redazione il 18/11/2026): Progetto, Contatti, Note legali; nessuna colonna «Dati» (G3).
  const colonne = [
    { titolo: "Progetto", voci: [
      { href: "/cos-e-pic/", etichetta: "Cos’è PIC", attiva: true },
      { href: "/cos-e-pic/#chi-siamo", etichetta: "Chi siamo", attiva: true },
      { href: "/cos-e-pic/#metodologia", etichetta: "Metodologia", attiva: true },
      { href: "/cos-e-pic/#fonti", etichetta: "Le fonti", attiva: true },
    ] },
    { titolo: "Contatti", voci: [
      { href: "/segnala/", etichetta: "Segnala un errore", attiva: PAGINE_ATTIVE.segnala },
      { href: `mailto:${PROGETTO.email}`, etichetta: PROGETTO.email, attiva: true, esterna: true, posta: true },
      { href: repositoryUrl, etichetta: "Codice su GitHub", attiva: repositoryPubblico, esterna: true },
    ] },
    { titolo: "Legale", voci: [
      { href: "/note-legali/", etichetta: "Note legali", attiva: PAGINE_ATTIVE.notelegali },
      { href: "/privacy/", etichetta: "Privacy", attiva: PAGINE_ATTIVE.privacy },
      { href: "/termini-d-uso/", etichetta: "Termini d’uso", attiva: PAGINE_ATTIVE.terminiUso },
      { href: "/note-legali/#licenze", etichetta: "Licenze e riuso", attiva: PAGINE_ATTIVE.notelegali },
    ] },
  ];

  return colonne.map((c) => ({ ...c, voci: c.voci.filter((v) => v.attiva) })).filter((c) => c.voci.length > 0);
}
