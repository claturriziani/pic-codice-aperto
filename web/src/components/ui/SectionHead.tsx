import type { ReactNode } from "react";

/** Testa di sezione: `01` + `/ Titolo` + sottotitolo + linea (doc 11 §4). */
export function SectionHead({ numero, titolo, sottotitolo, id, livello = 2 }: { numero: string; titolo: string; sottotitolo?: ReactNode; id?: string; livello?: 2 | 3 }) {
  const H = livello === 2 ? "h2" : "h3";
  return (
    <header className="sezione-testa">
      <span className="sezione-num" aria-hidden="true">{numero}</span>
      <H id={id} className="sezione-titolo">{titolo}</H>
      {sottotitolo && <p className="sezione-sotto">{sottotitolo}</p>}
    </header>
  );
}
