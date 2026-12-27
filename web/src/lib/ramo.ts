import type { Ramo } from "@/types/data";

/** Vista globale nell'URL (?ramo=camera). Default "parlamento": il parametro non compare. */
export type VistaRamo = "parlamento" | Ramo;
export const VISTE_RAMO: { id: VistaRamo; etichetta: string }[] = [
  { id: "parlamento", etichetta: "Parlamento" },
  { id: "camera", etichetta: "Camera" },
  { id: "senato", etichetta: "Senato" },
];
/** Votazioni delle posizioni dei temi nell'URL (?voti=tutte). Default "principali" (D-67, D-85). */
export type VistaVoti = "principali" | "tutte";
export const VISTE_VOTI: { id: VistaVoti; etichetta: string }[] = [
  { id: "principali", etichetta: "Votazioni principali" },
  { id: "tutte", etichetta: "Tutte le votazioni" },
];
export function leggiVotiDaUrl(v: string | null): VistaVoti {
  return v === "tutte" ? "tutte" : "principali";
}

/**
 * Soggetti delle barre di posizione della pagina del tema (D-102): partiti (iniziale) e gruppi parlamentari.
 * Nell'URL: ?soggetti=gruppi. I gruppi esistono solo dentro un ramo: con Parlamento la vista torna ai partiti.
 */
export type VistaSoggetti = "partiti" | "gruppi";
export const VISTE_SOGGETTI: { id: VistaSoggetti; etichetta: string }[] = [
  { id: "partiti", etichetta: "Partiti" },
  { id: "gruppi", etichetta: "Gruppi" },
];
export function leggiSoggettiDaUrl(soggetti: string | null): VistaSoggetti {
  return soggetti === "gruppi" ? "gruppi" : "partiti";
}
/** La vista mostrata: «Gruppi» con Parlamento torna ai partiti. */
export function soggettiPerRamo(v: VistaSoggetti, ramo: VistaRamo): { vista: VistaSoggetti; gruppiSenzaRamo: boolean } {
  return v === "gruppi" && ramo === "parlamento" ? { vista: "partiti", gruppiSenzaRamo: true } : { vista: v, gruppiSenzaRamo: false };
}

export function leggiRamoDaUrl(v: string | null): VistaRamo {
  return v === "camera" || v === "senato" ? v : "parlamento";
}
