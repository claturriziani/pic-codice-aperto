"use client";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

interface Stato { fissata: string | null; anteprima: string | null }
interface Selezione extends Stato {
  /** Formazione evidenziata ora: l'anteprima (passaggio del cursore) ha la precedenza sulla selezione fissata. */
  attiva: string | null;
  mostraAnteprima: (chiave: string | null) => void;
  /** Clic su una formazione: la fissa; un secondo clic sulla stessa la annulla; un clic su un'altra la cambia. */
  alterna: (chiave: string) => void;
}

const Contesto = createContext<Selezione | null>(null);

/**
 * Selezione condivisa tra gli emicicli di Camera e Senato e la legenda (addendum v2 §7).
 * La chiave è la formazione (partito, via lib/partiti.ts): lo stesso partito resta evidenziato in entrambi i rami.
 */
export function SelezioneEmiciclo({ children, iniziale = null }: { children: ReactNode; iniziale?: string | null }) {
  // `iniziale`: chiave già selezionata all'apertura (pagina del gruppo, U2b: il gruppo della pagina evidenziato)
  const [stato, setStato] = useState<Stato>({ fissata: iniziale, anteprima: null });
  const mostraAnteprima = useCallback((chiave: string | null) => setStato((s) => (s.anteprima === chiave ? s : { ...s, anteprima: chiave })), []);
  const alterna = useCallback((chiave: string) => setStato((s) => ({ ...s, fissata: s.fissata === chiave ? null : chiave })), []);
  const valore = useMemo<Selezione>(() => ({ ...stato, attiva: stato.anteprima ?? stato.fissata, mostraAnteprima, alterna }), [stato, mostraAnteprima, alterna]);
  return <Contesto.Provider value={valore}>{children}</Contesto.Provider>;
}

export function useSelezione(): Selezione | null {
  return useContext(Contesto);
}
