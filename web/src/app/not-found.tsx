import type { Metadata } from "next";
import Link from "next/link";
import { PageHead } from "@/components/ui/PageHead";

export const metadata: Metadata = {
  title: "Pagina non trovata",
  description: "L’indirizzo aperto non corrisponde a nessuna pagina di Parlamento in chiaro.",
  robots: { index: false },
};

/** 404 (A3, istruzioni v3.1 §1.3): `.display`, una frase, bottone primario verso la home; testata e piè del layout. */
export default function NotFound() {
  return (
    <div className="contenitore">
      <div className="pagina-istituzionale pagina-404" data-pagina-404="">
        <PageHead
          titolo="Pagina non trovata"
          intro={<p>L’indirizzo che hai aperto non corrisponde a nessuna pagina del sito.</p>}
          controlli={<div className="btn-azioni"><Link className="btn-v3" data-variante="primario" href="/">Torna alla home</Link></div>}
        />
      </div>
    </div>
  );
}
