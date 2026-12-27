"use client";
// Filtro per tema condiviso (C, D-138): stesso controllo `?tema=` nella pagina del gruppo (U2b) e nel profilo del
// parlamentare. Il valore nell'URL vale solo se è uno dei temi dell'export; altrimenti nessun filtro. I componenti che
// usano l'hook stanno dentro <Suspense> (useSearchParams nell'export statico).
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { SelectBottone } from "@/components/ui/SelectBottone";
import { tracciaFiltro } from "@/lib/analytics";

export interface TemaOpzione { id: string; nome: string }

/** Tema scelto nell'URL (`?tema=`) e funzione per cambiarlo; `ancora` è il frammento a cui torna la pagina (es. «votazioni»). */
export function useTemaUrl(temi: TemaOpzione[], ancora?: string): [string | null, (id: string) => void] {
  const params = useSearchParams();
  const router = useRouter();
  const percorso = usePathname();
  const valore = params.get("tema");
  const tema = temi.some((t) => t.id === valore) ? valore : null;
  const cambia = (id: string) => {
    tracciaFiltro("tema", id);
    const q = new URLSearchParams(params.toString());
    if (id) q.set("tema", id); else q.delete("tema");
    const s = q.toString();
    router.replace(`${s ? `${percorso}?${s}` : percorso}${ancora ? `#${ancora}` : ""}`, { scroll: false });
  };
  return [tema, cambia];
}

/**
 * Menu dei temi: «Tutti i temi» più i temi dell'export, nell'ordine ricevuto (alfabetico, lib/votazioni.ts → leggiTemi).
 * Forma dei bottoni di selezione (D-119; A2, richiesta della redazione del 16/11/2026): rettangolare, 44 px; con un tema scelto
 * pieno inchiostro con il mirino, come il bottone selezionato di un Seg.
 */
export function SelettoreTema({ temi, valore, onCambia }: { temi: TemaOpzione[]; valore: string | null; onCambia: (id: string) => void }) {
  return (
    <span className="selettore-tema">
      <SelectBottone valore={valore} onCambia={onCambia} etichetta="Tema" attrs={{ "data-selettore-tema": "true" }}>
        <option value="">Tutti i temi</option>
        {temi.map((t) => <option key={t.id} value={t.id}>{t.nome}</option>)}
      </SelectBottone>
    </span>
  );
}
