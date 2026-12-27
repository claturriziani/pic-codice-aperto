import type { ReactNode } from "react";
import { NOME_RIGA_1, NOME_RIGA_2 } from "@/lib/site";

/** Testi dell'apertura della home: §1.3 delle istruzioni v3.1 parola per parola (D-139 punto 7); sottotitolo di D-157. */
export const OCCHIELLO = "Cosa fanno i nostri rappresentanti in Parlamento?";
export const SOTTOTITOLO = "Una fotografia dell’attività politica della XIX Legislatura con i dati ufficiali di Camera e Senato.";
export const TESTO_TITOLO = `${NOME_RIGA_1} ${NOME_RIGA_2}.`;

/**
 * Apertura della home (v3.1 §1.3 punto 1, §4, §8; A2, D-139): occhiello mono, h1 su due righe «Parlamento» / «in chiaro.»
 * con la seconda riga in Newsreader corsivo (D-139 punto 4), sottotitolo, bottoni (`azioni`). Entrata da sinistra a destra
 * in quest'ordine (slide-in d1–d4, solo CSS, ferma con movimento ridotto). L'h1 non parte mai invisibile (LCP).
 * `come="div"` serve solo alla /styleguide, che ha già il proprio h1; in home è sempre h1.
 */
export function HomeTitle({ come: Elemento = "h1", azioni }: { come?: "h1" | "div"; azioni?: ReactNode }) {
  const id = Elemento === "h1" ? "titolo-home" : undefined;
  return (
    <div className="apertura">
      <p className="occhiello slide-in d1">{OCCHIELLO}</p>
      <Elemento className="home-title" id={id}>
        <span className="titolo-riga slide-in-titolo">{NOME_RIGA_1}</span>{" "}
        <em className="titolo-riga slide-in-titolo">{NOME_RIGA_2}.</em>
      </Elemento>
      <p className="sottotitolo-home slide-in d3">{SOTTOTITOLO}</p>
      {azioni && <div className="btn-azioni slide-in d4">{azioni}</div>}
    </div>
  );
}
