import type { CSSProperties } from "react";
import { identitaPartito } from "@/lib/partiti";
import { stileCoalizione } from "@/lib/coalizioni";
import { Tooltip } from "./Tooltip";

function Segno({ token, forma }: { token: string | null; forma: "pieno" | "contorno" | "tratteggio" }) {
  const stile = { "--segno": token ? `var(${token})` : "var(--ink)" } as CSSProperties;
  return <span className="chip-segno" data-forma={forma} style={stile} aria-hidden="true" />;
}

/** Pallino del colore del partito + sigla; il nome completo sta nel tooltip e, per le tecnologie assistive, nel testo. Il colore non è mai da solo. */
export function PartyChip({ partitoId, sigla, nome }: { partitoId: string; sigla: string; nome: string }) {
  const { token } = identitaPartito(partitoId);
  const chip = (
    <span className="chip" data-partito={partitoId}>
      <Segno token={token} forma="pieno" />
      <span aria-hidden="true">{sigla}</span>
      <span className="sr-solo">{nome}</span>
    </span>
  );
  return <Tooltip contenuto={nome}>{chip}</Tooltip>;
}

/** Marcatore di coalizione + sigla. "nuovi": colore con tratteggio; maggioranza/opposizione: pieno / contorno, senza colore. */
export function CoalitionChip({ coalizioneId, sigla, nome }: { coalizioneId: string; sigla: string; nome: string }) {
  const { token, forma } = stileCoalizione(coalizioneId);
  const chip = (
    <span className="chip" data-coalizione={coalizioneId}>
      <Segno token={token} forma={forma} />
      <span aria-hidden="true">{sigla}</span>
      <span className="sr-solo">{nome}</span>
    </span>
  );
  return <Tooltip contenuto={nome}>{chip}</Tooltip>;
}
