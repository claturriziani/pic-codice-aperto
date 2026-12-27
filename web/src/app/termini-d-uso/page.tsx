import type { Metadata } from "next";
import { metadati } from "@/lib/metadati";
import { PaginaIstituzionale, SezioneIstituzionale } from "@/components/PaginaIstituzionale";
import { NavLink } from "@/components/Controlli";
import { PROGETTO, TITOLARE } from "@/lib/site";

export const metadata: Metadata = metadati("Termini d’uso", "Termini d’uso di Parlamento in chiaro: il servizio, le informazioni pubblicate, il riuso dei contenuti, le responsabilità e i contatti.");

// Doc 18, parte E (approvata dalla redazione il 18/11/2026). Foro: Perugia (risposta del 18/11). Riferimenti normativi da
// verificare con il revisore legale (art. 1229 c.c.; D.lgs. 206/2005, art. 33).
export default function Page() {
  const email = <a className="link" href={`mailto:${PROGETTO.email}`}>{PROGETTO.email}</a>;
  return (
    <PaginaIstituzionale titolo="Termini d’uso" intro={<p className="nota">In vigore dal 02/12/2026</p>}>
      <SezioneIstituzionale id="servizio" titolo="Il servizio">
        <p>Parlamento in chiaro è un sito gratuito, curato da <a className="link" href={TITOLARE.linkedin} target="_blank" rel="noopener noreferrer">{TITOLARE.nome}</a>, che mostra dati sull’attività della Camera dei deputati e del Senato della Repubblica nella XIX legislatura. Si consulta senza registrazione. Usando il sito accetti questi termini.</p>
      </SezioneIstituzionale>
      <SezioneIstituzionale id="informazioni" titolo="Le informazioni">
        <p>Il sito ha scopo informativo. Per il valore legale di un voto o di un atto fanno fede i resoconti e gli atti pubblicati da Camera e Senato, a cui ogni votazione rimanda. Ogni pagina indica la data dei dati; le votazioni successive entrano al primo aggiornamento. Regole di calcolo e casi particolari sono in <NavLink className="link" href="/cos-e-pic/">Cos’è PIC</NavLink>.</p>
      </SezioneIstituzionale>
      <SezioneIstituzionale id="riuso" titolo="Riuso dei contenuti">
        <p>Testi, grafici e numeri si riusano alle condizioni di <NavLink className="link" href="/note-legali/#licenze">Note legali › Licenze e riuso</NavLink>.</p>
      </SezioneIstituzionale>
      <SezioneIstituzionale id="uso" titolo="Ti chiediamo di">
        <ul className="elenco-punti">
          <li>usare programmi automatici con moderazione, senza rallentare il sito o renderlo irraggiungibile ad altri;</li>
          <li>presentare i contenuti come elaborazione di Parlamento in chiaro, e non come dati ufficiali o approvati da Camera e Senato;</li>
          <li>attribuire a Parlamento in chiaro solo dati riportati senza alterazioni.</li>
        </ul>
      </SezioneIstituzionale>
      <SezioneIstituzionale id="responsabilita" titolo="Responsabilità">
        <p>Curiamo i dati con i controlli descritti in Cos’è PIC e correggiamo gli errori segnalati. Nei limiti consentiti dalla legge, non rispondiamo dei danni derivanti da errori o ritardi delle fonti ufficiali, da interruzioni del servizio o dall’uso che altri fanno dei contenuti. Resta ferma la responsabilità per dolo o colpa grave.</p>
      </SezioneIstituzionale>
      <SezioneIstituzionale id="collegamenti" titolo="Collegamenti esterni">
        <p>Il sito rimanda ai siti di Camera, Senato e altre fonti, che hanno condizioni proprie.</p>
      </SezioneIstituzionale>
      <SezioneIstituzionale id="modifiche" titolo="Modifiche">
        <p>I termini possono cambiare. La versione in vigore è questa, con la data in alto; le versioni precedenti si possono chiedere a {email}.</p>
      </SezioneIstituzionale>
      <SezioneIstituzionale id="foro" titolo="Legge applicabile e foro">
        <p>Si applica la legge italiana. Per le controversie è competente il foro di Perugia, salvo il foro del consumatore previsto dalla legge.</p>
      </SezioneIstituzionale>
      <SezioneIstituzionale id="contatti" titolo="Contatti">
        <p><a className="link" href={`mailto:${PROGETTO.email}`}>{PROGETTO.email}</a></p>
      </SezioneIstituzionale>
    </PaginaIstituzionale>
  );
}
