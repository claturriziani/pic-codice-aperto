"use client";
import { Angolari, TestoSelezione } from "./Angolari";
/** Bottoni filtro (D-119: forma dei bottoni di selezione, non più pillole): stato attivo scuro in sovrimpressione con gli
 * angolari. `multipla` permette più voci attive. */
export function FilterPills({ etichetta, voci, attive, onCambia, multipla = false }: {
  etichetta: string;
  voci: { id: string; etichetta: string }[];
  attive: string[];
  onCambia: (attive: string[]) => void;
  multipla?: boolean;
}) {
  function premi(id: string) {
    const presente = attive.includes(id);
    if (multipla) onCambia(presente ? attive.filter((a) => a !== id) : [...attive, id]);
    else onCambia(presente ? [] : [id]);
  }
  return (
    <div role="group" aria-label={etichetta} className="flex flex-wrap gap-2">
      {voci.map((v) => (
        <button key={v.id} type="button" className="pillola" aria-pressed={attive.includes(v.id)} onClick={() => premi(v.id)}><Angolari /><TestoSelezione testo={v.etichetta} /></button>
      ))}
    </div>
  );
}
