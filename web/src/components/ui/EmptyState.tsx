import { DATO_NON_DISPONIBILE } from "@/lib/format";

/** Valore mancante: "Dato non disponibile" e il motivo (CLAUDE.md regola 1). Mai 0, mai vuoto. */
export function EmptyState({ motivo, className }: { motivo?: string | null; className?: string }) {
  return (
    <p className={`vuoto piccolo ${className ?? ""}`} role="status">
      <strong>{DATO_NON_DISPONIBILE}</strong>
      {motivo ? <span>{motivo}</span> : null}
    </p>
  );
}
