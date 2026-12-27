// Foto dei parlamentari (D-150, D-151): un solo testo per tutto il sito (Metodologia «Foto dei parlamentari», /note-legali) e le
// didascalie delle foto. Solo fatti: da dove vengono le foto, come sono mostrate, cosa compare se mancano. Le condizioni
// d'uso sono quelle degli avvisi legali dei due rami, collegati nelle didascalie.
// Testo approvato, revisione chiusa (redazione, 21/11/2026).
import type { Ramo } from "@/types/data";

export const FOTO_PARLAMENTARI = {
  titolo: "Foto dei parlamentari",
  testo: "Le foto dei parlamentari sono quelle ufficiali della Camera dei deputati e del Senato della Repubblica, mostrate intere, senza modifiche, con l’indicazione della fonte. Le foto dei deputati sono caricate dal sito della Camera; quelle dei senatori sono copie identiche dei file pubblicati sul sito del Senato. Dove una foto non è disponibile o non si carica, il sito mostra le iniziali.",
} as const;

/** Fonte e condizioni d'uso per ramo (avvisi legali letti il 17/11/2026). `licenza`: solo se l'avviso la indica. */
export const FONTE_FOTO: Record<Ramo, { fonte: string; breve: string; condizioni: string; licenza: string | null }> = {
  camera: { fonte: "Camera dei deputati", breve: "Camera", condizioni: "https://comunicazione.camera.it/policy/avvisolegale", licenza: null },
  senato: { fonte: "Senato della Repubblica", breve: "Senato", condizioni: "https://www.senato.it/guida-al-sito/avviso-legale", licenza: "CC BY" },
};

export const altFoto = (nome: string) => `Foto ufficiale di ${nome}`;

/**
 * Dimensioni intrinseche delle foto ufficiali (docs/DATA_NOTES.md, 17-18/11/2026): Camera 250×346, Senato 180×240 (copie
 * servite da /foto/senato/). Vanno negli attributi `width` e `height` dell'immagine: il browser riserva lo spazio con le
 * proporzioni giuste prima del caricamento (niente spostamenti dell'impaginazione, S5-03); la larghezza la fissa il CSS.
 */
export const dimensioniFoto = (url: string): { width: number; height: number } =>
  url.startsWith("/foto/senato/") ? { width: 180, height: 240 } : { width: 250, height: 346 };
