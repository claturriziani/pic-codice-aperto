import type { Metadata } from "next";
import { metadati } from "@/lib/metadati";
import { PaginaIstituzionale, SezioneIstituzionale } from "@/components/PaginaIstituzionale";
import { NavLink } from "@/components/Controlli";
import { PROGETTO, mailto } from "@/lib/site";

export const metadata: Metadata = metadati("Segnala un errore", "Come segnalare a Parlamento in chiaro un dato che non corrisponde alla fonte ufficiale di Camera o Senato e cosa succede dopo la segnalazione.");

// Doc 18, parte S (approvata dalla redazione il 18/11/2026): segnalazioni via email a un solo indirizzo, niente moduli di terze
// parti (supera il modulo Tally di U5). Tempi di risposta: 10 giorni lavorativi (risposta della redazione del 18/11).
const CORPO = "Pagina:\nDato:\nFonte ufficiale:\n";

export default function Page() {
  return (
    <PaginaIstituzionale
      titolo="Segnala un errore"
      intro={<p>Hai trovato un dato che non corrisponde alla fonte ufficiale? Scrivici: lo verifichiamo e, se serve, lo correggiamo.</p>}
    >
      <SezioneIstituzionale id="cosa-scrivere" titolo="Cosa scrivere">
        <p>Per verificare in fretta ci servono tre cose:</p>
        <ol className="pic-passi">
          <li>l’indirizzo della pagina;</li>
          <li>il dato che ti sembra sbagliato;</li>
          <li>se puoi, il collegamento alla fonte ufficiale con il dato giusto.</li>
        </ol>
        <p className="mt-4"><a className="pillola" href={mailto("Segnalazione errore", CORPO)} data-segnala-email="">Scrivi a {PROGETTO.email}</a></p>
      </SezioneIstituzionale>

      <SezioneIstituzionale id="dopo-la-segnalazione" titolo="Dopo la segnalazione">
        <ol className="pic-passi">
          <li><strong>Verifichiamo</strong> il dato sulla fonte ufficiale e ti rispondiamo entro 10 giorni lavorativi.</li>
          <li><strong>Correggiamo</strong> l’errore al primo aggiornamento dei dati.</li>
        </ol>
        <p>Se il dato è riportato come lo pubblica la fonte, lo segnaliamo alla Camera o al Senato.</p>
        <p>Sei un parlamentare o una persona citata nel sito? Per i dati che ti riguardano: <NavLink className="link" href="/note-legali/#rettifica">Note legali › Segnalazioni e rettifiche</NavLink>. Come trattiamo la tua email: <NavLink className="link" href="/privacy/">Privacy</NavLink>.</p>
      </SezioneIstituzionale>
    </PaginaIstituzionale>
  );
}
