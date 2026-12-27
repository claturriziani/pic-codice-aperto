import { cn } from "@/lib/utils";

/**
 * Etichetta «Testo provvisorio» (D-113, U5): l'unico componente che la mostra, in ogni pagina con un testo in bozza.
 * Solo token del design system (classe .testo-provvisorio in componenti.css). `nota` aggiunge una precisazione breve
 * («in revisione», «sezione in preparazione»).
 */
export function TestoProvvisorio({ nota, className }: { nota?: string; className?: string }) {
  return (
    <p className={cn("testo-provvisorio", className)} data-testo-provvisorio="">
      <span className="testo-provvisorio-etichetta">Testo provvisorio</span>
      {nota ? <span className="testo-provvisorio-nota">{nota}</span> : null}
    </p>
  );
}

/** Segnaposto dei testi non ancora documentati (B11, D-46): il controllo di produzione (PIC_PRODUZIONE=1) lo cerca nella build. */
export const SEGNAPOSTO = "[DA SCRIVERE]";

/**
 * Una parte del testo che non si può ancora scrivere perché il fatto non è documentato: il sito dice che è in
 * preparazione e mostra il segnaposto, visibile in sviluppo e sullo staging; con PIC_PRODUZIONE=1 la build fallisce
 * finché ne resta uno (scripts/controlla-produzione.mjs).
 */
export function InPreparazione({ cosa }: { cosa: string }) {
  return (
    <p className="in-preparazione" data-da-scrivere="">
      <span className="segnaposto">{SEGNAPOSTO}</span> In preparazione: {cosa}.
    </p>
  );
}
