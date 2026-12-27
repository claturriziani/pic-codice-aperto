import type { ReactNode } from "react";
import { data, DATO_NON_DISPONIBILE } from "@/lib/format";

export interface FonteNota { nome: string; url: string | null }

/**
 * Piede di blocco in --gray-2. Senza `fonti` (D-82: le fonti si citano una sola volta nel sito, nel piè di pagina e in
 * «Le fonti» della Metodologia): «Aggiornato al gg/mm/aaaa». Con `fonti`: «Fonte: Camera dei deputati ↗ · Aggiornato al …».
 * La data è quella reale di meta.json, passata dal chiamante.
 */
export function SourceNote({ fonti, aggiornatoIl, children }: { fonti?: FonteNota[]; aggiornatoIl: string | null | undefined; children?: ReactNode }) {
  return (
    <p className="nota">
      {fonti && <>
        Fonte:{" "}
        {fonti.length === 0 ? DATO_NON_DISPONIBILE : fonti.map((f, i) => (
          <span key={f.nome}>
            {i > 0 && ", "}
            {f.url ? <a className="link" href={f.url} target="_blank" rel="noopener noreferrer">{f.nome} ↗</a> : f.nome}
          </span>
        ))}
        {" · "}
      </>}
      Aggiornato al {data(aggiornatoIl)}
      {children ? <> · {children}</> : null}
    </p>
  );
}
