"use client";
import { useEffect } from "react";

/** Elementi che ricevono lo «scatto» al clic (D-166), gli stessi di componenti.css: i
 * bottoni di selezione e il marchio dell'header. */
const SELETTORE_CLIC = ".segmentato button, .pillola[aria-pressed], .legenda-voce, .marchio";
/** Menu a tendina (SelectBottone): scattano quando cambia la voce scelta, non al clic che apre il menu. */
const SELETTORE_MENU = ".sel-bottone";

/** Segna l'elemento con `data-scatto` per il tempo dell'animazione (fuoco 220 ms + lampo 420 ms). */
function scatta(el: HTMLElement) {
  el.removeAttribute("data-scatto");
  void el.offsetWidth; // riparte da capo se stava ancora scattando
  el.setAttribute("data-scatto", "");
  // se nel frattempo è ripartito, vale il nuovo timer
  const timer = window.setTimeout(() => { if (el.dataset.scattoTimer === String(timer)) el.removeAttribute("data-scatto"); }, 900);
  el.dataset.scattoTimer = String(timer);
}

/**
 * «Scatto» (D-166): segna con `data-scatto` il bottone di selezione (o il marchio) appena cliccato (mouse, tocco o tastiera:
 * Invio e Spazio generano anch'essi un click) e il menu a tendina di cui è appena cambiata la voce. Il CSS anima solo
 * gli elementi selezionati (`[aria-pressed="true"]`, `[data-scelto="true"]`) che hanno anche `data-scatto`, quindi quelli
 * già selezionati all'apertura della pagina non scattano, e un clic che deseleziona (o la scelta di «Tutti») non scatta.
 * Un solo ascoltatore per tipo di evento in tutto il sito, montato nel layout: nessun componente va toccato.
 */
export function ScattoAlClic() {
  useEffect(() => {
    function alClic(e: MouseEvent) {
      const el = (e.target as Element | null)?.closest<HTMLElement>(SELETTORE_CLIC);
      if (el && !(el as HTMLButtonElement).disabled) scatta(el);
    }
    function alCambio(e: Event) {
      const el = (e.target as Element | null)?.closest<HTMLElement>(SELETTORE_MENU);
      if (el) scatta(el);
    }
    document.addEventListener("click", alClic);
    document.addEventListener("change", alCambio);
    return () => { document.removeEventListener("click", alClic); document.removeEventListener("change", alCambio); };
  }, []);
  return null;
}
