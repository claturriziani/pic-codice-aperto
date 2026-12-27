import type { ReactNode } from "react";
import { TexturaStampa } from "./TexturaStampa";

/**
 * Testata di pagina (design system v3.1 §9 punto 1, istruzioni §1.2; A1, D-138): occhiello in mono → h1 `.display` →
 * introduzione (max 680 px) → controlli. Entrata `slide-in` d1–d4 (solo CSS, ferma con movimento ridotto). Un solo h1
 * per pagina: il titolo è sempre questo.
 */
export function PageHead({ occhiello, titolo, intro, controlli, id, come = "h1", stampa }: {
  occhiello?: ReactNode; titolo: ReactNode; intro?: ReactNode; controlli?: ReactNode; id?: string;
  /** Testi delle colonne di giornale (lib/home → testiStampa): con questo la testata ha la texture della home (§6). */
  stampa?: string[];
  /** «div» solo dove la pagina ha già il suo h1 (la /styleguide). */
  come?: "h1" | "div";
}) {
  const Titolo = come;
  return (
    <header className={stampa ? "page-head testata-stampa" : "page-head"} data-page-head="true">
      {stampa && <TexturaStampa testi={stampa} />}
      {occhiello && <p className="kicker slide-in d1">{occhiello}</p>}
      <Titolo id={id} className="display slide-in d2">{titolo}</Titolo>
      {intro && <div className="page-head-intro slide-in d3">{intro}</div>}
      {controlli && <div className="page-head-controlli slide-in d4">{controlli}</div>}
    </header>
  );
}
