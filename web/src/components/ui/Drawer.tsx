"use client";
import * as D from "@radix-ui/react-dialog";
import type { ReactNode } from "react";

/**
 * Pannello da destra con sfondo sfocato (--shadow-3), a tutta larghezza sotto i 720 px. Su Radix Dialog: role="dialog",
 * titolo collegato, chiusura con Esc, clic fuori o il pulsante, focus intrappolato e restituito al bottone che l'ha aperto.
 */
export function Drawer({ trigger, titolo, sottotitolo, children }: { trigger: ReactNode; titolo: string; sottotitolo?: ReactNode; children: ReactNode }) {
  return (
    <D.Root>
      <D.Trigger asChild>{trigger}</D.Trigger>
      <D.Portal>
        <D.Overlay className="drawer-sfondo" />
        <D.Content className="drawer-pannello" aria-modal="true" aria-describedby={undefined}>
          <div className="flex items-start justify-between gap-4">
            <D.Title className="dialog-titolo">{titolo}</D.Title>
            <D.Close className="btn-icona" aria-label="Chiudi">×</D.Close>
          </div>
          {sottotitolo && <p className="nota mt-2">{sottotitolo}</p>}
          <div className="mt-6">{children}</div>
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}
