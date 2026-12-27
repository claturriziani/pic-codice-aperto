/**
 * I quattro angolari del marchio PIC (D-91; D-119): i soli quattro angoli di un quadrato, mai un riquadro chiuso.
 * Unica geometria del sito, usata dal marchio (Marchio.tsx) e dai bottoni di selezione: lato, spessore e distanza dal
 * bordo sono i token --angolare-* di web/design-tokens.css, così il logo definitivo cambia in un punto solo.
 * Decorativi: nascosti alle tecnologie assistive; il colore è quello del testo (currentColor) salvo regole del contesto.
 */
export function Angolari({ className }: { className?: string }) {
  return (
    <span className={className ? `angolari ${className}` : "angolari"} aria-hidden="true">
      <span /><span /><span /><span />
    </span>
  );
}

/**
 * Testo di un bottone di selezione (D-119): riserva la larghezza del grassetto (la copia in grassetto è invisibile e
 * occupa la stessa cella), così la selezione non sposta il layout. Con `className` (per esempio .legenda-nome) il testo
 * lungo si tronca con «…».
 */
export function TestoSelezione({ testo, className, nascosto }: { testo: string; className?: string; nascosto?: boolean }) {
  return (
    <span className={className ? `sel-testo ${className}` : "sel-testo"} data-testo={testo} aria-hidden={nascosto || undefined}>
      <span>{testo}</span>
    </span>
  );
}
