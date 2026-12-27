import type { Metadata } from "next";
import { metadati } from "@/lib/metadati";
import { PaginaIstituzionale, SezioneIstituzionale } from "@/components/PaginaIstituzionale";
import { FotoParlamentari } from "@/components/FotoParlamentari";
import { NavLink } from "@/components/Controlli";
import { leggiMeta } from "@/lib/data";
import { PROGETTO, TITOLARE, mailto } from "@/lib/site";
import { FOTO_PARLAMENTARI } from "@/content/foto";

export const metadata: Metadata = metadati("Note legali", "Note legali di Parlamento in chiaro: titolare e contatti, licenze e riuso, attribuzione, indipendenza, rettifiche, marchio e foto dei parlamentari.");

// Doc 18, parte D (approvata dalla redazione il 18/11/2026). Licenza CC BY-SA 4.0 di testi, grafici e numeri: risposta 2 del
// 18/11 (coerente con D-11, decisione nuova D-152). Licenza del codice: Apache 2.0 (D-10), riga tolta fino al repository pubblico (D-159). Revisore legale: punti I del doc 18.
export default function Page() {
  const meta = leggiMeta();
  const licenza = (inizio: string) => meta.fonte.find((f) => f.id.startsWith(inizio))?.licenza ?? "Dato non disponibile";
  const email = <a className="link" href={`mailto:${PROGETTO.email}`}>{PROGETTO.email}</a>;
  return (
    <PaginaIstituzionale titolo="Note legali">
      <SezioneIstituzionale id="titolare" titolo="Titolare e contatti">
        <p>Parlamento in chiaro è un progetto di <a className="link" href={TITOLARE.linkedin} target="_blank" rel="noopener noreferrer">{TITOLARE.nome}</a>, persona fisica, che ne è titolare e responsabile.</p>
        <p>Il progetto è gratuito e senza pubblicità. Oggi non riceve finanziamenti; quelli che arriveranno saranno indicati in <NavLink className="link" href="/cos-e-pic/#chi-siamo">Cos’è PIC › Chi siamo</NavLink>.</p>
        <p>Contatti: {email}</p>
      </SezioneIstituzionale>

      <SezioneIstituzionale id="licenze" titolo="Licenze e riuso">
        <span id="licenza" />
        <p>Parlamento in chiaro è fatto di testi, grafici e numeri.</p>
        <ul className="elenco-punti">
          <li><strong>Testi, grafici e numeri delle pagine del sito:</strong> Creative Commons Attribuzione – Condividi allo stesso modo 4.0 (<a className="link" href="https://creativecommons.org/licenses/by-sa/4.0/deed.it" target="_blank" rel="noopener noreferrer">CC BY-SA 4.0 ↗</a>).</li>
        </ul>
        <p><strong>Cosa puoi fare.</strong> Copiare, ridistribuire, modificare e usare i contenuti del sito, anche per fini commerciali, citando la fonte (vedi «Come attribuire») e indicando le modifiche. Se pubblichi un’opera derivata, la rilasci con la stessa licenza.</p>
        <p><strong>Con condizioni proprie.</strong> Alcuni contenuti seguono le condizioni di chi li pubblica:</p>
        <ul className="elenco-punti">
          <li><strong>Foto dei parlamentari:</strong> le condizioni d’uso della Camera dei deputati e del Senato della Repubblica, collegate sotto ogni foto.</li>
          <li><strong>Nome e logo:</strong> «Parlamento in chiaro», la sigla PIC e il logo (vedi «Marchio»).</li>
          <li><strong>Documenti collegati</strong> (resoconti, atti, testi di legge): le condizioni dei siti che li pubblicano.</li>
          <li><strong>Voti di Openpolis:</strong> i voti individuali di {meta.votazioni_openpolis.length} votazioni, indicate sulla loro pagina come «Fonte: Openpolis», hanno licenza CC BY-NC 4.0 (openpolis.it).</li>
        </ul>
        <p><strong>Da dove vengono i dati.</strong> I numeri del sito sono un’elaborazione dei dati aperti della Camera dei deputati (dati.camera.it, licenza indicata dalla fonte: {licenza("camera")}) e del Senato della Repubblica (dati.senato.it, {licenza("senato")}), descritta in <NavLink className="link" href="/cos-e-pic/">Cos’è PIC</NavLink>.</p>
        <p>Il testo legale della licenza è su creativecommons.org: in caso di differenza prevale il testo legale.</p>
      </SezioneIstituzionale>

      <SezioneIstituzionale id="attribuzione" titolo="Come attribuire">
        <p><strong>Formula breve</strong> (articoli, grafici, post), con il collegamento alla pagina e alla licenza:</p>
        <blockquote className="dati-avviso">Fonte: Parlamento in chiaro su dati di Camera dei deputati e Senato della Repubblica · CC BY-SA 4.0</blockquote>
        <p><strong>Formula estesa</strong> (opere derivate):</p>
        <blockquote className="dati-avviso">«[titolo della pagina]» di Parlamento in chiaro ([indirizzo]), elaborazione di dati di Camera dei deputati (dati.camera.it, {licenza("camera")}) e Senato della Repubblica (dati.senato.it, {licenza("senato")}). Licenza CC BY-SA 4.0: creativecommons.org/licenses/by-sa/4.0/deed.it</blockquote>
        <p>Altri modelli: <NavLink className="link" href="/cos-e-pic/#come-citare">Cos’è PIC › Come citare</NavLink>.</p>
      </SezioneIstituzionale>

      <SezioneIstituzionale id="affiliazione" titolo="Indipendenza">
        <p>Parlamento in chiaro è un progetto indipendente dalla Camera dei deputati e dal Senato della Repubblica e parla solo a nome proprio. Camera e Senato non hanno approvato né verificato i contenuti del sito.</p>
        <p>Chi riusa i contenuti li presenta come elaborazione di Parlamento in chiaro, senza far intendere che Parlamento in chiaro, la Camera o il Senato approvino il proprio lavoro.</p>
      </SezioneIstituzionale>

      <SezioneIstituzionale id="rettifica" titolo="Segnalazioni e rettifiche">
        <p><strong>Segnalare un errore.</strong> Chiunque può segnalare un errore scrivendo a {email}. Rispondiamo entro 10 giorni lavorativi. Se l’errore è confermato, lo correggiamo al primo aggiornamento dei dati. Se il dato è riportato come lo pubblica la fonte ufficiale, lo segnaliamo alla Camera o al Senato.</p>
        <p><strong>Se sei un parlamentare o una persona citata nel sito.</strong> Puoi chiedere l’accesso, la rettifica e gli altri diritti previsti dagli articoli 15-22 del Regolamento UE 2016/679 (GDPR) per i dati che ti riguardano, scrivendo a <a className="link" href={mailto("Richiesta sui miei dati")}>{PROGETTO.email}</a> con oggetto «Richiesta sui miei dati». Rispondiamo entro un mese. Puoi anche presentare reclamo al Garante per la protezione dei dati personali. Dettagli nella pagina <NavLink className="link" href="/privacy/">Privacy</NavLink>.</p>
      </SezioneIstituzionale>

      <SezioneIstituzionale id="marchio" titolo="Marchio">
        <p>Il nome «Parlamento in chiaro», la sigla PIC e il logo identificano il progetto. Puoi usarli per citare il progetto o rimandare al sito; per altri usi scrivi a <a className="link" href={mailto("Marchio")}>{PROGETTO.email}</a>.</p>
      </SezioneIstituzionale>

      <SezioneIstituzionale id="foto" titolo={FOTO_PARLAMENTARI.titolo}>
        <FotoParlamentari />
      </SezioneIstituzionale>
    </PaginaIstituzionale>
  );
}
