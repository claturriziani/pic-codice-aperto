// Icone dei temi (design system v3.1 §2-bis; A1, D-138): griglia 24, tratto 1,5 px, solo inchiostro (currentColor),
// inquadrate dal mirino del marchio. Sempre accanto al nome del tema, mai da sole: l'icona è nascosta alle tecnologie
// assistive. I file SVG originali sono in web/public/temi/ (tema_<slug>.svg). La corrispondenza id del tema → icona è in
// lib/temiIcone.ts con i tracciati (unica eccezione, come lib/partiti.ts per i colori: test t33).
import { ICONA_TEMA, TEMA_PATHS } from "@/lib/temiIcone";

/**
 * Icona di un tema dall'id dell'export. Misure del §2-bis: 72 (testata del tema), 48 (card della home), 44 (elenco Temi),
 * 28 (testata della votazione), 22 (riga di votazione). Un tema senza icona non mostra nulla (il nome resta).
 */
export function TemaIcon({ tema, size = 40, framed = true, className = "" }: { tema: string; size?: number; framed?: boolean; className?: string }) {
  const slug = ICONA_TEMA[tema];
  const d = slug ? TEMA_PATHS[slug] : undefined;
  if (!d) return null;
  return (
    <svg aria-hidden="true" focusable="false" width={size} height={size} viewBox={framed ? "-6 -6 36 36" : "0 0 24 24"} fill="none"
      stroke="currentColor" strokeWidth={1.5} strokeLinecap="round" strokeLinejoin="round" className={`tema-icona ${className}`.trim()} data-tema-icona={slug}>
      {framed && <path d="M-5 0v-5h5 M24 -5h5v5 M29 24v5h-5 M0 29h-5v-5" strokeWidth={1} />}
      <path d={d} />
    </svg>
  );
}
