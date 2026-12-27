"use client";
import { DATO_NON_DISPONIBILE, numero } from "@/lib/format";
import { useProgressoIngresso } from "@/lib/useInVista";

/**
 * Contatore (design system v3.1 §4 e §8; A1, D-138): ogni numero mostrato usa `num-font`. Il valore reale è nell'HTML
 * statico; quando è in vista l'animazione conta dal 60% al 100% (PARTENZA di lib/useInVista.ts) in --t-count, una sola
 * volta: mai uno 0 provvisorio (regola 8 di CLAUDE.md); con movimento ridotto il valore finale subito. Un valore
 * mancante scrive «Dato non disponibile», mai 0. Stesso meccanismo di KpiNumber e NumeroAnimato.
 */
export function Counter({ valore, decimali = 0, unita, className = "" }: { valore: number | null | undefined; decimali?: number; unita?: string; className?: string }) {
  const { ref, p } = useProgressoIngresso<HTMLSpanElement>("--t-count", 1600);
  if (valore === null || valore === undefined || !Number.isFinite(valore)) {
    return <span className={`num-font ${className}`.trim()} data-dato-mancante="true">{DATO_NON_DISPONIBILE}</span>;
  }
  return (
    <span ref={ref} className={`num-font ${className}`.trim()} data-valore-finale={valore}>
      <span aria-hidden={p < 1 ? true : undefined}>{numero(p >= 1 ? valore : valore * p, decimali)}{unita}</span>
      {p < 1 && <span className="sr-solo">{numero(valore, decimali)}{unita}</span>}
    </span>
  );
}
