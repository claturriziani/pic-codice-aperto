// Ricerca del sito (T3.7): indice di Pagefind costruito sulla build statica (web/out/, `pagefind --site out`).
// Entrano nell'indice solo le pagine che hanno `data-pagefind-body` (regola di Pagefind: se una pagina lo usa, quelle
// senza non si indicizzano): profili dei parlamentari, gruppi, temi, votazioni principali (le sole con una pagina,
// D-92 (d)) e partiti. Niente FAQ, pagine istituzionali, elenchi. L'attributo sta sull'intestazione della pagina:
// si indicizzano nome, qualifica e righe descrittive, non gli elenchi dei membri o dei voti.
// Il titolo del risultato è il nome breve leggibile (B9) passato qui; il ramo è una meta a parte. Nessun testo di
// ranking scritto dalla redazione: l'ordine è quello di Pagefind.

export type TipoRicerca = "parlamentare" | "gruppo" | "tema" | "votazione" | "partito";

/** Gruppi dei risultati, nell'ordine in cui compaiono. */
export const TIPI_RICERCA: { id: TipoRicerca; etichetta: string }[] = [
  { id: "parlamentare", etichetta: "Parlamentari" },
  { id: "gruppo", etichetta: "Gruppi" },
  { id: "tema", etichetta: "Temi" },
  { id: "votazione", etichetta: "Votazioni principali" },
  { id: "partito", etichetta: "Partiti" },
];

const NOME_RAMO = { camera: "Camera", senato: "Senato" } as const;

/** Attributi da mettere sull'intestazione di una pagina indicizzata. `data` (gg/mm/aaaa, solo per le votazioni)
 * distingue le votazioni con lo stesso titolo. */
export function attributiRicerca(tipo: TipoRicerca, titolo: string, ramo?: "camera" | "senato" | null, data?: string): Record<string, string> {
  const meta = ["title[data-ricerca-titolo]"];
  const a: Record<string, string> = {
    "data-pagefind-body": "",
    "data-pagefind-filter": `tipo:${tipo}`,
    "data-ricerca-titolo": titolo,
  };
  if (ramo) {
    meta.push("ramo[data-ricerca-ramo]");
    a["data-ricerca-ramo"] = NOME_RAMO[ramo];
  }
  if (data) {
    meta.push("data[data-ricerca-data]");
    a["data-ricerca-data"] = data;
  }
  a["data-pagefind-meta"] = meta.join(", ");
  return a;
}

/** Caratteri minimi prima di cercare. */
export const MIN_CARATTERI = 2;
/** Risultati caricati (Pagefind carica i frammenti uno per risultato). */
export const MAX_RISULTATI = 40;

export interface RisultatoRicerca { url: string; titolo: string; ramo: string | null; data: string | null; tipo: TipoRicerca }

/** Raggruppa i risultati per tipo nell'ordine di TIPI_RICERCA; i gruppi vuoti non compaiono. */
export function raggruppa(risultati: RisultatoRicerca[]) {
  return TIPI_RICERCA.map((t) => ({ ...t, risultati: risultati.filter((r) => r.tipo === t.id) })).filter((g) => g.risultati.length > 0);
}
