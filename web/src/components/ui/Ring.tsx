"use client";
import { percentuale } from "@/lib/format";
import { useProgressoIngresso } from "@/lib/useInVista";
import { EmptyState } from "./EmptyState";

const RAGGIO = 44;
const CIRCONFERENZA = 2 * Math.PI * RAGGIO;

/**
 * Anello per una percentuale 0–100. L'arco è sempre in inchiostro: non cambia colore in base al valore
 * (nessuna lettura di merito, addendum v2 §2). Il valore finale è nell'HTML statico; l'animazione parte una volta
 * all'ingresso in vista da una frazione del valore, mai da 0.
 */
export function Ring({ valore, motivo, etichetta, decimali = 1 }: { valore: number | null | undefined; motivo?: string | null; etichetta: string; decimali?: number }) {
  const { ref, p } = useProgressoIngresso<SVGSVGElement>("--t-ring", 1400);
  if (valore === null || valore === undefined || !Number.isFinite(valore)) {
    return (
      <div>
        <EmptyState motivo={motivo} />
        <div className="kpi-etichetta">{etichetta}</div>
      </div>
    );
  }
  const frazione = Math.max(0, Math.min(1, valore / 100));
  const progresso = p >= 1 ? 1 : p;
  const mostrato = p >= 1 ? valore : valore * progresso;
  return (
    <figure style={{ margin: 0 }}>
      <svg ref={ref} viewBox="0 0 120 120" width="120" height="120" role="img" aria-label={`${etichetta}: ${percentuale(valore, decimali)}`} data-valore-finale={valore}>
        <circle className="anello-traccia" cx="60" cy="60" r={RAGGIO} strokeWidth="6" />
        <circle
          className="anello-arco" cx="60" cy="60" r={RAGGIO} strokeWidth="6"
          strokeDasharray={CIRCONFERENZA} strokeDashoffset={CIRCONFERENZA * (1 - frazione * progresso)}
          transform="rotate(-90 60 60)"
        />
        <text className="anello-num" x="60" y="68" textAnchor="middle" fontSize="26" aria-hidden="true">{percentuale(mostrato, decimali)}</text>
      </svg>
      <figcaption className="kpi-etichetta" style={{ textAlign: "center", maxWidth: 120 }}>{etichetta}</figcaption>
    </figure>
  );
}
