import type { Metadata } from "next";
import { metadati } from "@/lib/metadati";
import { PaginaIstituzionale, SezioneIstituzionale } from "@/components/PaginaIstituzionale";
import { PROGETTO, TITOLARE, mailto } from "@/lib/site";

export const metadata: Metadata = metadati("Privacy", "Informativa privacy di Parlamento in chiaro: titolare del trattamento, dati raccolti durante la visita e quando ci scrivi, dati dei parlamentari e diritti.");

// Doc 18, parte F (approvata dalla redazione il 18/11/2026): titolare persona fisica, email su casella Aruba conservate 12 mesi.
// Basi giuridiche delle email e dei dati dei parlamentari: testi della redazione del 21/11/2026 (revisione legale chiusa), al
// posto dei segnaposto InPreparazione. «Quando visiti il sito»: solo i punti dell'elenco, l'ultimo «Verifica cookie»
// (redazione, 21/11 sera: tolti i paragrafi Dati tecnici, Statistiche e Verifica cookie).
export default function Page() {
  const email = <a className="link" href={mailto("Privacy")}>{PROGETTO.email}</a>;
  return (
    <PaginaIstituzionale titolo="Privacy" intro={<p className="nota">In vigore dal 02/12/2026</p>}>
      <SezioneIstituzionale id="titolare" titolo="Titolare del trattamento">
        <p><a className="link" href={TITOLARE.linkedin} target="_blank" rel="noopener noreferrer">{TITOLARE.nome}</a>, persona fisica. Contatti: {email}, oggetto «Privacy».</p>
      </SezioneIstituzionale>

      <SezioneIstituzionale id="visita" titolo="Quando visiti il sito">
        <ul className="elenco-punti">
          <li><strong>Senza registrazione.</strong> Il sito si consulta senza account e senza moduli.</li>
          <li><strong>Server.</strong> Il sito è ospitato da Vercel Inc. Usiamo i dati tecnici delle visite solo per il funzionamento e la sicurezza del sito.</li>
          <li><strong>Statistiche di visita.</strong> Usiamo Umami, senza cookie: conta le visite in forma aggregata e non registra chi le fa.</li>
          <li><strong>Foto dei deputati.</strong> Le foto dei deputati si caricano dal sito della Camera dei deputati: aprendo una pagina con una foto, il browser si collega a quel sito, che riceve l’indirizzo IP come per ogni sito visitato. Vale l’informativa privacy della Camera. Le foto dei senatori sono pubblicate su questo sito.</li>
          <li><strong>Verifica cookie.</strong> Il sito non usa cookie né tecnologie simili per tracciare le visite.</li>
        </ul>
      </SezioneIstituzionale>

      <SezioneIstituzionale id="email" titolo="Quando ci scrivi">
        <p>Se scrivi a {email} trattiamo il tuo indirizzo email e quello che scrivi, solo per rispondere e, se serve, correggere i dati. La casella di posta è fornita da Aruba S.p.A. Conserviamo i messaggi per 12 mesi dalla chiusura della segnalazione.</p>
        <p>Trattiamo questi dati per nostro legittimo interesse a rispondere e a correggere i dati (art. 6.1.f GDPR) oppure, se eserciti i tuoi diritti privacy, per obbligo di legge (art. 6.1.c). Aruba conserva i messaggi nell’Unione europea e non li comunichiamo ad altri.</p>
      </SezioneIstituzionale>

      <SezioneIstituzionale id="parlamentari" titolo="Dati dei parlamentari">
        <p>Pubblichiamo dati sull’attività istituzionale di deputati e senatori della XIX legislatura (mandati, gruppi, incarichi, votazioni, atti, foto ufficiali), tutti pubblicati dalla Camera dei deputati e dal Senato della Repubblica, per informare sull’attività del Parlamento. I dati restano online per la durata del progetto e si aggiornano con le fonti.</p>
        <p>Li trattiamo per legittimo interesse a informare sull’attività del Parlamento (art. 6.1.f GDPR), nel quadro della libertà di informazione (art. 85 GDPR). Voti e gruppi possono rivelare opinioni politiche: sono dati resi pubblici dagli stessi parlamentari nell’esercizio del mandato (art. 9.2.e). Non pubblichiamo dati sulla vita privata.</p>
        <p>Se sei un parlamentare puoi chiedere la correzione di un dato o opporti al trattamento (art. 21 GDPR) scrivendo a {email}.</p>
      </SezioneIstituzionale>

      <SezioneIstituzionale id="diritti" titolo="I tuoi diritti">
        <p>Puoi chiedere accesso, rettifica, cancellazione, limitazione, opposizione e gli altri diritti degli articoli 15-22 del GDPR scrivendo a {email}. Rispondiamo entro un mese. Puoi presentare reclamo al Garante per la protezione dei dati personali (<a className="link" href="https://www.garanteprivacy.it" target="_blank" rel="noopener noreferrer">garanteprivacy.it ↗</a>).</p>
      </SezioneIstituzionale>

      <SezioneIstituzionale id="modifiche" titolo="Modifiche">
        <p>Questa informativa può cambiare; la versione in vigore è questa, con la data in alto.</p>
      </SezioneIstituzionale>
    </PaginaIstituzionale>
  );
}
