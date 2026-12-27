// Coalizione → stile di marcatore (doc 11 §3.B, D-52). Come per i partiti, il codice nomina solo variabili
// che devono esistere in web/design-tokens.css; nessun colore scritto qui.
// Maggioranza / opposizione (vista governo) non usano il colore ma la forma: pieno / contorno.
// "nuovi" (formazioni nate dopo il 2022) ha il colore --coal-nuovi con tratteggio.
import token from "./tokens.generated.json";

export type Forma = "pieno" | "contorno" | "tratteggio";
export interface StileCoalizione { token: string | null; forma: Forma }

const MAPPA: Record<string, StileCoalizione> = {
  cdx_2022: { token: "--coal-cdx", forma: "pieno" },
  csx_2022: { token: "--coal-csx", forma: "pieno" },
  m5s_2022: { token: "--coal-m5s", forma: "pieno" },
  terzo_polo_2022: { token: "--coal-terzo-polo", forma: "pieno" },
  altri_2022: { token: "--coal-altri", forma: "pieno" },
  nuovi: { token: "--coal-nuovi", forma: "tratteggio" },
  maggioranza: { token: null, forma: "pieno" },
  opposizione: { token: null, forma: "contorno" },
};

for (const s of Object.values(MAPPA)) {
  if (s.token && !(s.token in token)) throw new Error(`[coalizioni] il token ${s.token} non esiste in web/design-tokens.css`);
}

export const COALIZIONI_NOTE = Object.keys(MAPPA);

export function stileCoalizione(coalizioneId: string): StileCoalizione {
  return MAPPA[coalizioneId] ?? { token: "--coal-altri", forma: "pieno" };
}
