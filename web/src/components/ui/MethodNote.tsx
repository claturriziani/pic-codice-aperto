"use client";
import type { ReactNode } from "react";
import { hrefMetodologia, type Ancora } from "@/lib/metodologia";
import { Drawer } from "./Drawer";

/**
 * «Come lo calcoliamo» / «Come leggerlo»: apre un pannello laterale da destra (G2 del doc 18, approvata il 18/11/2026; supera
 * la finestra centrata di D-81). Struttura fissa: titolo, periodo dei dati, «In breve», «Come si calcola» (solo dove c'è un
 * calcolo) e «Leggi la spiegazione completa →» verso la voce di Cos'è PIC. La spiegazione completa sta solo in Cos'è PIC.
 */
export function MethodNote({ titolo, periodo, cosaVedi, formula, ancora, altriLink = [], etichetta = "Come lo calcoliamo" }: {
  titolo: string; periodo?: ReactNode; cosaVedi: ReactNode; formula?: ReactNode; ancora: Ancora; etichetta?: string;
  /** Altri collegamenti a Cos'è PIC, dopo il collegamento principale. */
  altriLink?: { ancora: Ancora; testo: string }[];
}) {
  return (
    <Drawer
      titolo={titolo}
      sottotitolo={periodo}
      trigger={<button type="button" className="link nota nota-bottone">{etichetta}</button>}
    >
      <div className="dialog-corpo">
        <section aria-labelledby="pannello-in-breve">
          <h3 id="pannello-in-breve" className="dialog-blocco">In breve</h3>
          <div className="dialog-testo">{cosaVedi}</div>
        </section>
        {formula && (
          <section aria-labelledby="pannello-formula">
            <h3 id="pannello-formula" className="dialog-blocco">Come si calcola</h3>
            <div className="dialog-testo pannello-formula">{formula}</div>
          </section>
        )}
      </div>
      <p className="mt-6 piccolo"><a className="link" href={hrefMetodologia(ancora)} data-metodologia={ancora}>Leggi la spiegazione completa →</a></p>
      {altriLink.map((l) => <p key={l.ancora} className="mt-2 piccolo"><a className="link" href={hrefMetodologia(l.ancora)} data-metodologia={l.ancora}>{l.testo}</a></p>)}
    </Drawer>
  );
}

/** Nome del design system v3.1 (§1.2 delle istruzioni): «Come lo calcoliamo» in un pannello laterale. */
export const HowDialog = MethodNote;
