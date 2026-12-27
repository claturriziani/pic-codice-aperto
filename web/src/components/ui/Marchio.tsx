import { NavLink } from "../Controlli";
import { Angolari } from "./Angolari";
import { NOME_RIGA_1, NOME_RIGA_2, NOME_SITO, PROGETTO } from "@/lib/site";

/**
 * Marchio dell'header (D-91; D-119: senza corsivo; D-120: quadrante nero): la sigla in serif regular, chiara, in un quadrante
 * pieno (--marchio-fondo) con quattro angolari chiari (solo i quattro angoli di un quadrato, componente Angolari condiviso con i
 * bottoni di selezione), accanto il nome su due righe in serif maiuscolo. Solo colori neutri dei token (inchiostro). Collegamento
 * alla home; il testo accessibile è il nome intero, la grafica è nascosta alle tecnologie assistive.
 * Sotto i 480 px resta la sola sigla con gli angolari (il nome compare da `min-width: 480px`, vedi .marchio-nome).
 * I colori definitivi e un eventuale logo sono rinviati (addendum v2 §4).
 */
export function Marchio({ corrente = false }: { corrente?: boolean }) {
  return (
    <NavLink href="/" className="marchio" aria-current={corrente ? "page" : undefined}>
      <span className="sr-solo">{NOME_SITO}, pagina iniziale</span>
      <span className="marchio-sigla" aria-hidden="true">
        <Angolari />
        <span className="marchio-sigla-testo">{PROGETTO.sigla}</span>
      </span>
      <span className="marchio-nome" aria-hidden="true">
        <span>{NOME_RIGA_1}</span>
        <span>{NOME_RIGA_2}</span>
      </span>
    </NavLink>
  );
}
