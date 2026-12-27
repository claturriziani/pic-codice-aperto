"use client";
import { Angolari, TestoSelezione } from "./Angolari";
/** Controllo segmentato: gruppo di pulsanti con `aria-pressed`. Usato per "Parlamento / Camera / Senato" e per le coalizioni.
 * Forma dei bottoni di selezione di D-119: angoli retti, angolari del marchio, selezionato scuro in sovrimpressione. */
export function SegmentedControl<T extends string>({ etichetta, voci, valore, onCambia }: {
  etichetta: string;
  voci: { id: T; etichetta: string }[];
  valore: T;
  onCambia: (id: T) => void;
}) {
  return (
    <div role="group" aria-label={etichetta} className="segmentato">
      {voci.map((v) => (
        <button key={v.id} type="button" aria-pressed={valore === v.id} onClick={() => onCambia(v.id)}><Angolari /><TestoSelezione testo={v.etichetta} /></button>
      ))}
    </div>
  );
}

/** Nome del design system v3.1 (§1.2 delle istruzioni; A1, D-138): bottoni 44 px, selezionato pieno inchiostro con mirino. */
export const Seg = SegmentedControl;
