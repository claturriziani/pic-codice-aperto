"use client";
import * as D from "@radix-ui/react-dialog";
import type { ReactNode } from "react";

/**
 * Finestra modale centrata (T3.2b, D-83). Nessun testo e nessun dato nel componente.
 * Su Radix Dialog: role="dialog", aria-labelledby sul titolo, chiusura con Esc, con il pulsante o cliccando fuori,
 * focus intrappolato nella finestra e restituito al pulsante che l'ha aperta, scroll della pagina bloccato.
 * Larghezza massima 520 px; su mobile a tutta larghezza con 16 px di margine. Animazione ridotta con prefers-reduced-motion.
 */
export function Dialog({ trigger, titolo, sottotitolo, children, chiudi = "Chiudi" }: {
  trigger: ReactNode; titolo: string; sottotitolo?: ReactNode; children: ReactNode; chiudi?: string;
}) {
  return (
    <D.Root>
      <D.Trigger asChild>{trigger}</D.Trigger>
      <D.Portal>
        <D.Overlay className="dialog-sfondo" />
        <D.Content className="dialog-contenuto" aria-modal="true" aria-describedby={undefined}>
          <div className="flex items-start justify-between gap-4">
            <D.Title className="dialog-titolo">{titolo}</D.Title>
            <D.Close className="btn-icona" aria-label={chiudi}>×</D.Close>
          </div>
          {sottotitolo && <p className="nota mt-2">{sottotitolo}</p>}
          <div className="mt-6">{children}</div>
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}
