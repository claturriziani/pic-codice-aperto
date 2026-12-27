// Texture «quotidiano» delle testate (v3.1 §6), come nell'apertura della home (richiesta della redazione del 17/11/2026): ombra
// di foto a retino a destra e colonne di giornale in trasparenza (≥ 768 px). Solo decorazione, nascosta alle tecnologie
// assistive; il testo delle colonne sono titoli e oggetti ufficiali delle ultime votazioni principali dell'export
// (lib/home → testiStampa), nessun testo inventato. Il contenitore deve avere la classe `testata-stampa`.
export function TexturaStampa({ testi }: { testi: string[] }) {
  return (
    <>
      <div className="ghost-photo" aria-hidden="true" />
      <div className="ghost-print" aria-hidden="true">
        {testi.map((t, i) => <p key={i}>{t}</p>)}
      </div>
    </>
  );
}
