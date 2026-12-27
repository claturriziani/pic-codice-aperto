// Seggi totali di un ramo per l'emiciclo (D-38). Solo lato server, in fase di build.
// Seggi totali, vacanti e data dei vacanti vengono dall'export (home.json → composizione: seggi_totali, seggi_vacanti,
// vacanti_dal), calcolati dall'ETL dai mandati ufficiali e da SEGGI_ELETTIVI di etl/config.py: nessun numero qui.
import type { Composizione } from "@/types/data";
import { ErroreDati } from "./data";

/** Parlamentari in carica senza gruppo nella composizione di oggi (D-155); lista vuota con un export che non li riporta. */
export function senzaGruppo(c: Composizione): number {
  return (c.senza_gruppo ?? []).length;
}

/**
 * Seggi totali del ramo dall'export, dopo due controlli di coerenza: i seggi attribuiti ai gruppi più i parlamentari
 * senza gruppo (D-155) sono i parlamentari in carica (altrimenti un parlamentare in carica senza gruppo sarebbe
 * disegnato come seggio vacante) e, con i vacanti, fanno i seggi totali. Se uno dei due non torna, la build si ferma.
 */
export function seggiTotali(c: Composizione): number {
  const attribuiti = c.gruppi.reduce((s, g) => s + g.seggi, 0);
  const senza = senzaGruppo(c);
  if (attribuiti + senza !== c.in_carica) {
    throw new ErroreDati(`home.json, composizione ${c.ramo}: ${c.in_carica} in carica ma ${attribuiti} seggi attribuiti ai gruppi e ${senza} senza gruppo`);
  }
  if (attribuiti + senza + c.seggi_vacanti !== c.seggi_totali) {
    throw new ErroreDati(`home.json, composizione ${c.ramo}: ${attribuiti} seggi attribuiti + ${senza} senza gruppo + ${c.seggi_vacanti} vacanti, ma ${c.seggi_totali} seggi totali`);
  }
  return c.seggi_totali;
}
