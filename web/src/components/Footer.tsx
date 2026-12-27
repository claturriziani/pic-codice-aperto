import { NavLink } from "./Controlli";
import { data } from "@/lib/format";
import { verificaEsportazione } from "@/lib/data";
import { colonnePiede } from "@/lib/rotte";
import { DESCRIZIONE_SITO, REPOSITORY_PUBBLICO, REPOSITORY_URL, TITOLARE } from "@/lib/site";
import { Marchio } from "./ui/Marchio";

/**
 * Piè di pagina a colonne (D-92 (f)): Dati, Progetto, Note legali. Solo collegamenti a pagine che esistono (B7,
 * lib/rotte.ts): una colonna senza voci non compare. In fondo indipendenza, titolare, attribuzione delle fonti e licenza (doc 18, C3; supera la riga «Non affiliato» di D-82).
 * Design system v3.1 (A1, D-138): filetto doppio 3 px in alto, marchio e frase sopra le colonne.
 */
export function Footer() {
  const meta = verificaEsportazione();
  const colonne = colonnePiede(REPOSITORY_PUBBLICO, REPOSITORY_URL);
  return (
    <footer className="piede piede-filetto mt-24 py-10 text-[length:var(--fs-small)] text-gray-2">
      <div className="contenitore flex flex-col gap-8">
        <div className="flex flex-col gap-3" data-piede-marchio="true">
          <Marchio />
          <p className="max-w-[var(--read)] text-gray-1">{DESCRIZIONE_SITO}</p>
        </div>
        <nav aria-label="Piè di pagina" className="piede-colonne">
          {colonne.map((c) => (
            <div key={c.titolo}>
              <h2 className="piede-titolo">{c.titolo}</h2>
              <ul className="mt-2 flex flex-col gap-2 text-gray-1">
                {c.voci.map((v) => (
                  <li key={v.href}>
                    {v.posta
                      ? <a className="link" href={v.href}>{v.etichetta}</a>
                      : v.esterna
                      ? <a className="link" href={v.href} target="_blank" rel="noopener noreferrer">{v.etichetta} ↗</a>
                      : <NavLink href={v.href}>{v.etichetta}</NavLink>}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
        <div className="flex flex-col gap-2">
          <p className="text-gray-1">Parlamento in chiaro · progetto indipendente di <a className="link" href={TITOLARE.linkedin} target="_blank" rel="noopener noreferrer">{TITOLARE.nome}</a>.</p>
          <p className="text-gray-1">Elaborazione di dati della Camera dei deputati e del Senato della Repubblica · <NavLink className="link" href="/note-legali/#licenze">CC BY-SA 4.0</NavLink> · <NavLink className="link" href="/cos-e-pic/#fonti">Le fonti</NavLink></p>
          <p title={`Controlli del run ${meta.run_controlli}`}>Dati aggiornati al {data(meta.aggiornato_il)}</p>
        </div>
      </div>
    </footer>
  );
}
