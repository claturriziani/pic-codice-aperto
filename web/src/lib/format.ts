// Formattazione unica dei valori (regola 1 di CLAUDE.md): un valore mancante non diventa mai 0 né vuoto.
export const DATO_NON_DISPONIBILE = "Dato non disponibile";
/** Esito assente nella fonte (le 112 verifiche del numero legale del Senato non hanno esito): non è un dato mancante (redazione, 09/11/2026, D-116). */
export const NESSUN_ESITO = "Nessun esito nella fonte";
const ESITO_TESTO = { approvata: "Approvata", respinta: "Respinta" } as const;
/** Testo dell'esito di una votazione, unico per tutto il sito: «Approvata», «Respinta» o «Nessun esito nella fonte». */
export const testoEsito = (esito: "approvata" | "respinta" | null | undefined): string => (esito ? ESITO_TESTO[esito] : NESSUN_ESITO);

export type TipoValore = "numero" | "data" | "percentuale";

export interface OpzioniFormato {
  tipo: TipoValore;
  /** Cifre decimali (numero e percentuale). Percentuale: 1 di default, numero: 0. */
  decimali?: number;
}

const nf = new Map<number, Intl.NumberFormat>();
function formatoNumero(decimali: number) {
  let f = nf.get(decimali);
  if (!f) {
    // useGrouping "always": 1.234 anche a 4 cifre, come nel resto del sito
    f = new Intl.NumberFormat("it-IT", { minimumFractionDigits: decimali, maximumFractionDigits: decimali, useGrouping: "always" });
    nf.set(decimali, f);
  }
  return f;
}

/** Unica funzione di formattazione. `null`, `undefined`, NaN e stringhe vuote → "Dato non disponibile". */
export function formatta(valore: number | string | null | undefined, { tipo, decimali }: OpzioniFormato): string {
  if (valore === null || valore === undefined || valore === "") return DATO_NON_DISPONIBILE;
  if (tipo === "data") {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(valore));
    return m ? `${m[3]}/${m[2]}/${m[1]}` : DATO_NON_DISPONIBILE;
  }
  const n = typeof valore === "number" ? valore : Number(valore);
  if (!Number.isFinite(n)) return DATO_NON_DISPONIBILE;
  if (tipo === "percentuale") return `${formatoNumero(decimali ?? 1).format(n)}%`;
  return formatoNumero(decimali ?? 0).format(n);
}

/** Scorciatoie: tutte passano da `formatta`. La percentuale è già in scala 0–100, come nei JSON. */
export const numero = (v: number | null | undefined, decimali = 0) => formatta(v, { tipo: "numero", decimali });
export const data = (v: string | null | undefined) => formatta(v, { tipo: "data" });
export const percentuale = (v: number | null | undefined, decimali = 1) => formatta(v, { tipo: "percentuale", decimali });

/**
 * Sempre in missione: pct_presenza nullo perché tutte le votazioni del mandato sono in missione
 * (n_missioni = n_votazioni, n_presenze = 0). Si legge dai conteggi, mai da un elenco di nomi.
 */
export function sempreInMissione(s: { pct_presenza: number | null; n_votazioni: number | null; n_presenze: number | null; n_missioni: number | null } | null | undefined): boolean {
  return !!s && s.pct_presenza === null && s.n_votazioni !== null && s.n_votazioni > 0 && s.n_missioni === s.n_votazioni && s.n_presenze === 0;
}
