"use client";
import type { ReactNode } from "react";
import { Angolari } from "./Angolari";

/**
 * Menu a tendina con la forma dei bottoni di selezione (D-119; A2, richiesta della redazione del 16/11/2026): rettangolare,
 * 44 px, fondo chiaro a riposo; con una voce scelta (valore diverso da «Tutti») pieno inchiostro, scritta chiara, mirino e
 * ombra del selezionato, come il bottone premuto di un Seg. Un solo componente per tutti i filtri del sito.
 */
export function SelectBottone({ id, valore, onCambia, children, etichetta, attrs }: {
  id?: string; valore: string | null; onCambia: (v: string) => void; children: ReactNode;
  /** Nome accessibile quando il menu non ha un <label> visibile. */
  etichetta?: string;
  attrs?: Record<string, string>;
}) {
  return (
    <span className="sel-bottone" data-scelto={valore ? "true" : "false"}>
      <select id={id} className="campo-v3" value={valore ?? ""} aria-label={etichetta} onChange={(e) => onCambia(e.target.value)} {...attrs}>
        {children}
      </select>
      <Angolari />
    </span>
  );
}
