import { Children, cloneElement, isValidElement, type ReactElement, type ReactNode } from "react";
import { PageHead } from "./ui/PageHead";
import { SectionHead } from "./ui/SectionHead";
import { TestoProvvisorio } from "./TestoProvvisorio";

/**
 * Impianto delle pagine istituzionali (U5; A3, D-138, istruzioni v3.1 §1.3): testata `PageHead`, colonna da 760 px
 * (`--report`), sezioni numerate 01, 02… nell'ordine in cui compaiono, ancore stabili. Testi del doc 18 approvati
 * (D-152, D-153): l'etichetta «Testo provvisorio» (D-113) compare solo con `provvisorio`. Le parti non documentate
 * usano InPreparazione (la build di produzione si ferma finché ne resta una).
 */
export function PaginaIstituzionale({ titolo, intro, provvisorio = false, children }: {
  titolo: string; intro?: ReactNode; provvisorio?: boolean; children: ReactNode;
}) {
  let n = 0;
  const sezioni = Children.map(children, (c) =>
    isValidElement(c) && c.type === SezioneIstituzionale
      ? cloneElement(c as ReactElement<SezioneProps>, { numero: String(++n).padStart(2, "0") })
      : c,
  );
  return (
    <div className="contenitore">
      <div className="pagina-istituzionale">
        <PageHead titolo={titolo} intro={intro} />
        {provvisorio ? <TestoProvvisorio className="mb-10" /> : null}
        <div className="ist-sezioni">{sezioni}</div>
      </div>
    </div>
  );
}

type SezioneProps = { id: string; titolo: string; numero?: string; children: ReactNode };

export function SezioneIstituzionale({ id, titolo, numero, children }: SezioneProps) {
  return (
    <section className="ist-sezione" aria-labelledby={id}>
      <SectionHead numero={numero ?? ""} titolo={titolo} id={id} />
      <div className="ist-testo">{children}</div>
    </section>
  );
}
