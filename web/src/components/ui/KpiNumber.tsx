"use client";
import { numero } from "@/lib/format";
import { useProgressoIngresso } from "@/lib/useInVista";
import { EmptyState } from "./EmptyState";
import type { ReactNode } from "react";

/**
 * Numero eroe con contatore. Il valore finale è nell'HTML statico; l'animazione (una sola volta, all'ingresso in vista,
 * easing cubico, --t-count) è solo un miglioramento e parte da una frazione del valore, mai da 0.
 * Valore mancante: EmptyState con il motivo. Variante normale con il filetto sinistro del Kpi v3.1 (`.kpi`, A2).
 */
export function KpiNumber({ valore, motivo, etichetta, unita, decimali = 0, confronto, piccolo = false }: {
  valore: number | null | undefined;
  motivo?: string | null;
  etichetta: string;
  unita?: string;
  decimali?: number;
  confronto?: ReactNode;
  /** Variante compatta (card dei temi, D-85): stesso contatore, cifre più piccole. */
  piccolo?: boolean;
}) {
  const { ref, p } = useProgressoIngresso<HTMLDivElement>("--t-count", 1600);
  if (valore === null || valore === undefined || !Number.isFinite(valore)) {
    return (
      <div className={piccolo ? undefined : "kpi"} data-kpi-mancante="true">
        <EmptyState motivo={motivo} />
        <div className="kpi-etichetta">{etichetta}</div>
      </div>
    );
  }
  const mostrato = valore * p;
  return (
    <div ref={ref} className={piccolo ? undefined : "kpi"}>
      <div className={piccolo ? "kpi-num kpi-num-piccolo" : "kpi-num"} data-valore-finale={valore}>
        <span aria-hidden={p < 1 ? true : undefined}>{numero(p >= 1 ? valore : mostrato, decimali)}</span>
        {p < 1 && <span className="sr-solo">{numero(valore, decimali)}</span>}
        {unita && <span className="kpi-unita">{unita}</span>}
      </div>
      <div className="kpi-etichetta">{etichetta}</div>
      {confronto && <div className="nota mt-1">{confronto}</div>}
    </div>
  );
}

/**
 * Numero in linea con lo stesso contatore di KpiNumber (U4c, D-117: «Presenza e missioni» del profilo). Valore finale
 * nell'HTML statico; nessuno 0 provvisorio (parte da PARTENZA); fermo con movimento ridotto (--t-count = 0).
 * Solo per valori presenti: il chiamante scrive «Dato non disponibile» quando il valore manca.
 */
export function NumeroAnimato({ valore, decimali = 0, className }: { valore: number; decimali?: number; className?: string }) {
  const { ref, p } = useProgressoIngresso<HTMLSpanElement>("--t-count", 1600);
  return (
    <strong ref={ref} className={className} data-valore-finale={valore}>
      <span aria-hidden={p < 1 ? true : undefined}>{numero(p >= 1 ? valore : valore * p, decimali)}</span>
      {p < 1 && <span className="sr-solo">{numero(valore, decimali)}</span>}
    </strong>
  );
}

/** Nome del design system v3.1 (§1.2 delle istruzioni; A1, D-138). */
export const Kpi = KpiNumber;
