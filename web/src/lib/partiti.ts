// Partito → token colore di web/design-tokens.css (doc 11, D-40). Nessun colore scritto qui:
// la mappa nomina solo variabili che devono esistere nel file dei token (verificate da tokens.generated.json,
// ricavato da design-tokens.css), altrimenti il modulo fallisce e con lui la build.
// Regole: colore proprio solo ai partiti con un gruppo parlamentare e un token (D-40); tutti gli altri
// stanno in --party-altri. Identità di partito e posizione di voto non stanno mai nello stesso grafico
// (CLAUDE.md, regola 8) e ogni colore è sempre accompagnato dalla sigla o dall'etichetta.
import token from "./tokens.generated.json";

const TOKEN_PARTITO: Record<string, string> = {
  avs: "--party-avs",
  pd: "--party-pd",
  m5s: "--party-m5s",
  iv: "--party-iv",
  "azione-iv": "--party-azione-iv",
  azione: "--party-azione",
  "noi-moderati": "--party-noi-moderati",
  fi: "--party-fi",
  lega: "--party-lega",
  fdi: "--party-fdi",
  "per-le-autonomie": "--party-autonomie",
};
/** Colore del gruppo Misto (D-149): il Misto non ha un partito, ma ha un colore proprio negli emicicli e negli elenchi. */
const TOKEN_MISTO = "--party-misto";
const TOKEN_ALTRI = "--party-altri";

for (const nome of [...Object.values(TOKEN_PARTITO), TOKEN_ALTRI, TOKEN_MISTO]) {
  if (!(nome in token)) throw new Error(`[partiti] il token ${nome} non esiste in web/design-tokens.css`);
}

export interface IdentitaPartito {
  /** Nome della variabile CSS, es. "--party-fdi". */
  token: string;
  /** Valore da usare negli stili: `var(--party-fdi)`. */
  colore: string;
  /** false = colore comune "altri" (nessun token proprio). */
  coloreProprio: boolean;
}

export function identitaPartito(partitoId: string): IdentitaPartito {
  const proprio = TOKEN_PARTITO[partitoId];
  const nome = proprio ?? TOKEN_ALTRI;
  return { token: nome, colore: `var(${nome})`, coloreProprio: proprio !== undefined };
}

/** Il gruppo Misto si riconosce dalla sigla ufficiale («MISTO» alla Camera, «Misto» al Senato). */
export const eMisto = (sigla: string | null | undefined) => (sigla ?? "").trim().toLowerCase() === "misto";

/**
 * Colore di un gruppo (D-149): quello del partito associato oggi; il gruppo Misto ha il suo colore (`--party-misto`);
 * gli altri gruppi senza partito colorato il colore comune.
 */
export function identitaGruppo(sigla: string | null | undefined, partitoId: string | null | undefined): IdentitaPartito {
  if (eMisto(sigla)) return { token: TOKEN_MISTO, colore: `var(${TOKEN_MISTO})`, coloreProprio: true };
  return identitaPartito(partitoId ?? "");
}

/** Partiti con token proprio, nell'ordine dei token (sinistra → destra negli emicicli, doc 11 §3.C). */
export const PARTITI_CON_TOKEN = Object.keys(TOKEN_PARTITO);

/** Posizione di un partito nell'ordine dei token; chi non ha token proprio viene dopo tutti. */
export function ordinePartito(partitoId: string | null | undefined): number {
  const i = partitoId ? PARTITI_CON_TOKEN.indexOf(partitoId) : -1;
  return i === -1 ? PARTITI_CON_TOKEN.length : i;
}
