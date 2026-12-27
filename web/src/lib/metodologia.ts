import type { FirmeRitirate, Meta } from "@/types/data";

// Ancore stabili della pagina /cos-e-pic/ (doc 18, approvato dalla redazione il 18/11/2026; prima /metodologia, T3.2b). Sono
// l'unica fonte degli id: la pagina li scrive nel markup e i pannelli «Come lo calcoliamo» li usano per «Leggi la
// spiegazione completa →». Un test verifica che ogni ancora usata esista. Gli id della vecchia Metodologia restano dove
// la voce esiste ancora, così i collegamenti già pubblicati continuano a funzionare.
export const ANCORE = {
  chiSiamo: "chi-siamo",
  metodologia: "metodologia",
  visione: "visione",
  fonti: "fonti",
  perchePrincipali: "perche-principali",
  voci: "voci-del-sito",
  homeNumeri: "home-numeri",
  leggi: "leggi",
  decreti: "decreti",
  fiducia: "fiducia",
  parlamentarePresenza: "parlamentare-presenza",
  homeComposizione: "home-composizione",
  homeTemi: "home-temi",
  votazioniPrincipaliTutte: "votazioni-principali-e-tutte",
  temaPosizioni: "tema-posizioni",
  temaNumeroVotazioni: "tema-numero-votazioni",
  parlamentare: "parlamentare",
  partito: "partito",
  parlamentareAtti: "parlamentare-atti",
  /** ATTI-RAMO (D-125): firme ritirate degli atti presentati. */
  firmeRitirate: "firme-ritirate",
  testoBreve: "testo-breve",
  emicicli: "emicicli",
  foto: "foto-dei-parlamentari",
  pagine: "pagine-del-sito",
  homeUltime: "home-ultime",
  temaVotazioni: "tema-votazioni",
  gruppoMembri: "gruppo-membri",
  parlamentarePercorso: "parlamentare-percorso",
  parlamentareVotazioni: "parlamentare-votazioni",
  votazioniElenco: "votazioni-elenco",
  votazione: "votazione",
  limiti: "limiti-dei-dati",
  scelte: "scelte-della-redazione",
  /** PIPE (D-131): procedura notturna di aggiornamento dei dati. */
  aggiornamento: "come-si-aggiornano-i-dati",
  comeCitare: "come-citare",
} as const;

export type Ancora = (typeof ANCORE)[keyof typeof ANCORE];

/** Collegamento a una sezione di Cos'è PIC (trailingSlash: true). */
export const HREF_PIC = "/cos-e-pic/";
export const hrefMetodologia = (a: Ancora) => `${HREF_PIC}#${a}`;

/**
 * Esempio della Metodologia «Perché il numero di votazioni cambia da un soggetto all’altro» (U2b, bozza per la redazione):
 * tema e partiti dell'esempio. I numeri si leggono dall'export (lib/metodologiaDati.ts); se l'esempio non c'è più nei dati
 * la build si ferma, così il testo non resta con numeri sbagliati.
 */
export const ESEMPIO_NUMERO_VOTAZIONI = { tema: "ambiente-energia", soloCamera: "piu-europa", dueRami: "avs" } as const;

/**
 * Esempio reale della regola del ramo (D-124, Metodologia «Atti presentati»): un progetto presentato alla Camera e letto al
 * Senato (stesso `id_ddl_senato`), con lo stesso deputato primo firmatario nei due atti. Verificato sul DB il 10/11/2026
 * (docs/DATA_NOTES.md, «Regola del ramo e firme ritirate»). Nessun nome di parlamentare nel testo pubblico.
 */
export const ESEMPIO_RAMO = {
  camera: "http://dati.camera.it/ocd/attocamera.rdf/ac19_741",
  senato: "http://dati.senato.it/ddl/59138",
} as const;

/**
 * Firme ritirate per ramo (D-125), da meta.json. Il testo approvato dice che i dati della Camera non riportano firme
 * ritirate e dà i numeri del Senato: se i dati non lo confermano la build si ferma, così il testo non resta sbagliato.
 */
export function firmeRitirate(meta: Meta): { camera: FirmeRitirate; senato: FirmeRitirate } {
  const per = (r: "camera" | "senato") => {
    const x = meta.firme_ritirate.find((f) => f.ramo === r);
    if (!x) throw new Error(`meta.json: firme ritirate del ramo ${r} assenti`);
    return x;
  };
  const camera = per("camera"), senato = per("senato");
  if (camera.n !== 0) throw new Error(`Metodologia «Firme ritirate»: la Camera ha ${camera.n} firme ritirate, il testo dice che non ne ha`);
  if (senato.n === 0) throw new Error("Metodologia «Firme ritirate»: nessuna firma ritirata al Senato, il testo va rivisto");
  return { camera, senato };
}

/**
 * Votazioni escluse per ramo e motivo, da meta.json. L'export scrive anche gli zeri verificati; un motivo assente resta
 * `undefined` e `numero()` lo mostra come «Dato non disponibile», mai come zero (regola 1 di CLAUDE.md, ATTI-RAMO).
 */
export const votazioniEscluse = (meta: Meta, ramo: string, motivo: string): number | undefined =>
  meta.votazioni_escluse.find((e) => e.ramo === ramo && e.motivo === motivo)?.n_votazioni;
