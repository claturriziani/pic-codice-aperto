import type { Metadata } from "next";
import { metadati } from "@/lib/metadati";
import type { ReactNode } from "react";
import { SectionHead } from "@/components/ui/SectionHead";
import { PageHead } from "@/components/ui/PageHead";
import { NavLink } from "@/components/Controlli";
import { FotoParlamentari } from "@/components/FotoParlamentari";
import { leggiDatiHome } from "@/lib/home";
import { leggiMeta } from "@/lib/data";
import { data, numero, percentuale } from "@/lib/format";
import { ANCORE, ESEMPIO_RAMO, firmeRitirate } from "@/lib/metodologia";
import { PROGETTO, TITOLARE } from "@/lib/site";
import { PUNTI_CARDINE } from "@/content/faq";
import { esempiTestoBreve, regolaTestoBreve } from "@/lib/testoBreve";

export const metadata: Metadata = metadati("Cos’è PIC", "Cos’è Parlamento in chiaro: chi siamo, metodologia, fonti ufficiali di Camera e Senato, votazioni principali, come calcoliamo ogni numero e come citare.");

/*
 * Cos'è PIC (doc 18, approvato dalla redazione il 18/11/2026): unisce la vecchia Metodologia e Chi siamo. Testi del doc 18,
 * parte A. Regola della versione 2: nessun numero che cambia con i dati; restano solo date dei dati, soglie (parametri,
 * da meta.json) e date storiche. Le ancore vengono da lib/metodologia.ts.
 */

function Voce({ id, idExtra, titolo, breve, formula, children, sapere }: {
  id: string; idExtra?: string[]; titolo: string; breve: ReactNode; formula?: ReactNode; children?: ReactNode; sapere?: ReactNode[];
}) {
  return (
    <article className="pic-voce" aria-labelledby={id}>
      {idExtra?.map((x) => <span key={x} id={x} className="pic-ancora" />)}
      <h3 id={id} className="met-h3">{titolo}</h3>
      <div className="pic-breve">{breve}</div>
      {formula ? <div className="met-blocco"><h4 className="met-etichetta">Come si calcola</h4><div className="pannello-formula">{typeof formula === "string" ? <p>{formula}</p> : formula}</div></div> : null}
      {children ? <div className="met-blocco">{children}</div> : null}
      {sapere?.length ? (
        <div className="met-blocco">
          <h4 className="met-etichetta">Da sapere</h4>
          <ul className="elenco-punti">{sapere.map((s, i) => <li key={i}>{s}</li>)}</ul>
        </div>
      ) : null}
    </article>
  );
}

function Sezione({ id, numero: n, titolo, sottotitolo, children }: { id: string; numero: string; titolo: string; sottotitolo?: string; children: ReactNode }) {
  return (
    <section className="met-sezione" aria-labelledby={id}>
      <SectionHead numero={n} titolo={titolo} id={id} sottotitolo={sottotitolo} />
      {children}
    </section>
  );
}

const INDICE: [string, string][] = [
  [ANCORE.chiSiamo, "Chi siamo"], [ANCORE.metodologia, "La metodologia in 6 punti"], [ANCORE.visione, "Visione e obiettivi"],
  [ANCORE.fonti, "Le fonti"], [ANCORE.perchePrincipali, "Le votazioni principali"], [ANCORE.voci, "Le voci del sito"],
  [ANCORE.pagine, "Le pagine del sito"], [ANCORE.limiti, "Casi particolari nei dati"], [ANCORE.scelte, "Scelte della redazione"],
  [ANCORE.aggiornamento, "Come si aggiornano i dati"], [ANCORE.comeCitare, "Come citare"],
];

const CATEGORIE_PRINCIPALI = [
  "Voto finale su una legge", "Voto finale su una conversione di decreto-legge", "Voto finale su una ratifica di trattato",
  "Voto finale su una legge costituzionale", "Questione di fiducia, anche su un articolo o su un emendamento",
  "Mozione di sfiducia al Governo o per le dimissioni di un ministro", "Voto finale sull’istituzione di una commissione d’inchiesta",
  "Voto finale su una modifica del Regolamento",
];

export default function Page() {
  const d = leggiDatiHome();
  const meta = leggiMeta();
  const soglia = (k: string) => d.soglie[k];
  const pct = (x: number | undefined) => (x === undefined ? "Dato non disponibile" : percentuale(x * 100, 0));
  const agg = meta.aggiornamento as Record<string, number> | undefined;
  // la build si ferma se i dati non confermano «firme ritirate solo al Senato» (D-125)
  firmeRitirate(meta);
  const regola = regolaTestoBreve();
  const esempio = esempiTestoBreve().emendamento;
  const licenza = (inizio: string) => d.fonti.find((f) => f.id.startsWith(inizio))?.licenza ?? "Dato non disponibile";
  const titolare = <a className="link" href={TITOLARE.linkedin} target="_blank" rel="noopener noreferrer">{TITOLARE.nome}</a>;
  const email = <a className="link" href={`mailto:${PROGETTO.email}`}>{PROGETTO.email}</a>;

  return (
    <div className="contenitore metodologia pb-16">
      <PageHead
        titolo="Cos’è PIC"
        intro={<>
          <p>Chi siamo, da dove vengono i dati e come calcoliamo ogni numero del sito.</p>
          <p className="nota mt-2">Dati aggiornati al <span className="cifre">{data(meta.aggiornato_il)}</span> · ultima votazione: Camera <span className="cifre">{data(d.ultimo_dato.camera)}</span>, Senato <span className="cifre">{data(d.ultimo_dato.senato)}</span></p>
        </>}
      />

      <nav aria-label="In questa pagina" className="met-indice">
        <ul>{INDICE.map(([id, t], i) => <li key={id}><a className="link" href={`#${id}`}><span className="cifre">{String(i + 1).padStart(2, "0")}</span> {t}</a></li>)}</ul>
      </nav>

      <Sezione id={ANCORE.chiSiamo} numero="01" titolo="Chi siamo">
        <div className="met-testo">
          <p>Parlamento in chiaro (PIC) è un progetto di {titolare}. È gratuito e senza pubblicità. Oggi il progetto non riceve finanziamenti; quelli che arriveranno saranno indicati in questa sezione.</p>
          <p>Raccogliamo i dati ufficiali di Camera e Senato sulla XIX legislatura e li mettiamo in ordine, perché chiunque possa vedere come hanno votato gruppi, partiti e parlamentari.</p>
          <p>Scrivici a {email}: rispondiamo entro 10 giorni lavorativi. Titolare e dati legali: <NavLink className="link" href="/note-legali/">Note legali</NavLink>.</p>
        </div>
      </Sezione>

      <Sezione id={ANCORE.metodologia} numero="02" titolo="La metodologia in 6 punti">
        <ul className="punti-cardine">
          {PUNTI_CARDINE.map((p, i) => (
            <li key={p.titolo}>
              <article className="punto-cardine">
                <p className="label">{String(i + 1).padStart(2, "0")}</p>
                <h3 className="punto-cardine-titolo mt-2">{p.titolo}</h3>
                <p className="mt-2 text-gray-1">{p.testo}</p>
                <p className="punto-cardine-link nota"><NavLink className="link" href={p.href}>{p.link}</NavLink></p>
              </article>
            </li>
          ))}
        </ul>
      </Sezione>

      <Sezione id={ANCORE.visione} numero="03" titolo="Visione e obiettivi">
        <div className="met-testo">
          <p>Parlamento in chiaro è una piattaforma pubblica e gratuita. Mostra cosa hanno fatto in Parlamento tutte le forze politiche della XIX legislatura: come hanno votato, quanto sono state presenti e su quali temi.</p>
          <p>Ogni numero si può verificare: i dati vengono dalle fonti ufficiali, le regole di calcolo sono in questa pagina e ogni votazione porta alla sua fonte.</p>
          <p>Il sito descrive fatti: per ogni votazione dice come ha votato ciascuno, con le stesse parole e le stesse regole per tutti i gruppi, i partiti e i parlamentari. Dove un dato non c’è, il sito scrive «Dato non disponibile»; uno zero è sempre un valore verificato.</p>
          <p><strong>Un progetto indipendente.</strong> Parlamento in chiaro è indipendente dalla Camera dei deputati e dal Senato della Repubblica. Per il valore legale di un voto o di un atto fanno fede i resoconti e gli atti pubblicati dai due rami: ogni votazione porta lì con il collegamento «Fonte ↗».</p>
        </div>
      </Sezione>

      <Sezione id={ANCORE.fonti} numero="04" titolo="Le fonti">
        <ul className="punti-cardine pic-fonti">
          {(["camera", "senato"] as const).map((r) => {
            const f = d.fonti.find((x) => x.id.startsWith(r));
            return (
              <li key={r}>
                <article className="punto-cardine">
                  <h3 className="punto-cardine-titolo">{r === "camera" ? "Camera dei deputati" : "Senato della Repubblica"}</h3>
                  <p className="nota mt-2">{f?.url ? <a className="link" href={f.url} target="_blank" rel="noopener noreferrer">{new URL(f.url).host} ↗</a> : null} · licenza indicata dalla fonte: {licenza(r)}</p>
                  <p className="mt-2 text-gray-1">{r === "camera"
                    ? "Deputati, mandati, gruppi, incarichi, atti, votazioni e voti individuali."
                    : "Senatori, gruppi, disegni di legge, votazioni e voti individuali. Per le componenti del gruppo Misto e la carica di Presidente del Senato usiamo anche le schede di attività ufficiali dei senatori, citate una per una."}</p>
                  <p className="nota mt-2">Ultima votazione: <span className="cifre">{data(d.ultimo_dato[r])}</span></p>
                </article>
              </li>
            );
          })}
        </ul>
        <div className="met-testo mt-6">
          <p><strong>Come trattiamo i dati.</strong> Uniamo i dati dei due rami in uno schema unico, li classifichiamo per tema e ne calcoliamo i conteggi descritti in questa pagina: i numeri del sito sono un’elaborazione dei dati delle fonti. Titoli e testi ufficiali restano come pubblicati.</p>
          <p>Licenze e formula per citarci: <NavLink className="link" href="/note-legali/#licenze">Note legali › Licenze e riuso</NavLink>.</p>
        </div>
      </Sezione>

      <Sezione id={ANCORE.perchePrincipali} numero="05" titolo="Le votazioni principali">
        <div className="met-testo">
          <p>Camera e Senato votano decine di migliaia di volte in una legislatura. La maggior parte delle votazioni riguarda emendamenti, ordini del giorno e singoli articoli: passaggi intermedi, spesso molto numerosi sullo stesso provvedimento.</p>
          <p>Votare a favore di un emendamento è diverso dal votare a favore della legge: si può approvare un emendamento e poi votare contro la legge, o il contrario. Per questo le pagine dei temi partono dalle <strong>votazioni principali</strong>:</p>
        </div>
        <ul className="elenco-punti met-testo mt-4">{CATEGORIE_PRINCIPALI.map((c) => <li key={c}>{c}</li>)}</ul>
        <div className="met-testo mt-6">
          <p>La regola si applica allo stesso modo a tutte le votazioni: nessuna è scelta una per una: decide solo la categoria della votazione, come la registrano Camera e Senato. Le votazioni di uno stesso provvedimento, alla Camera e al Senato, sono raggruppate insieme.</p>
          <p><strong>Ogni votazione conta.</strong> Emendamenti, articoli e ordini del giorno entrano in presenze e posizioni e si vedono con il filtro «Tutte le votazioni». Mozioni e votazioni sulle immunità parlamentari hanno un tipo proprio nell’elenco delle votazioni.</p>
          <p><strong>Categorie valutate.</strong> Due categorie sono rimaste fuori dalle principali: le risoluzioni sui documenti di finanza pubblica e sulle relazioni per lo scostamento, e le risoluzioni sulle comunicazioni del Presidente del Consiglio prima dei Consigli europei. Una categoria entra tra le principali solo se si riconosce con certezza, con lo stesso metodo, alla Camera e al Senato. La redazione riesaminerà la scelta dopo il lancio.</p>
        </div>
      </Sezione>

      <Sezione id={ANCORE.voci} numero="06" titolo="Le voci del sito" sottotitolo="Come calcoliamo ogni numero: in breve, la formula e cosa sapere. Ogni bottone «Come lo calcoliamo» porta qui.">
        <div className="pic-voci">
          <Voce id={ANCORE.homeNumeri} titolo="Votazioni svolte"
            breve="Le votazioni elettroniche in aula di Camera e Senato nella XIX legislatura, con il voto di ciascun parlamentare."
            formula="votazioni svolte = votazioni nei dati − verifiche del numero legale − controprove"
            sapere={["Contano le votazioni nominali elettroniche (al Senato anche per appello nominale), comprese quelle a scrutinio segreto.", "Verifiche del numero legale e controprove si vedono nell’elenco delle votazioni con «Tutte le votazioni» e contano a parte."]} />
          <Voce id={ANCORE.leggi} titolo="Leggi approvate e pubblicate"
            breve="Le leggi che hanno un numero ufficiale, contate una volta ciascuna."
            sapere={["Gli atti con un numero di legge pubblicato dalla fonte, contati una volta per numero e data.", "Ogni legge è approvata dai due rami: nella vista di un ramo contiamo le leggi con un atto in quel ramo, quindi i numeri dei due rami non si sommano.", "La legge 175/2022 (atto C.5) è solo nei dati del Senato."]} />
          <Voce id={ANCORE.decreti} titolo="Decreti-legge convertiti"
            breve="Le leggi con cui il Parlamento ha convertito un decreto-legge del Governo: tra le leggi approvate, quelle che derivano da un disegno di legge di conversione." />
          <Voce id={ANCORE.fiducia} titolo="Questioni di fiducia"
            breve="Le votazioni sulla fiducia posta dal Governo, anche su un articolo o su un emendamento: è un voto sul Governo oltre che sul testo. Nel sito hanno sempre la loro etichetta."
            sapere={["Ogni votazione conta una volta, anche quando sullo stesso provvedimento ce n’è più di una."]} />
          <Voce id={ANCORE.parlamentarePresenza} titolo="Presenza"
            breve="Quante volte un parlamentare ha partecipato alle votazioni del suo mandato. È presenza ogni partecipazione registrata: favorevole, contrario, astenuto, presente senza votare, voto segreto, presidenza della seduta."
            formula={<><p>Presenza (missioni escluse dal calcolo) = presenze ÷ (votazioni del mandato − missioni)</p><p>Presenza su tutte le votazioni = presenze ÷ votazioni del mandato</p><p>Votazioni in missione = missioni ÷ votazioni del mandato</p></>}
            sapere={[
              "Il primo è il valore principale, negli elenchi e nella home. Presenza su tutte le votazioni, assenze e missioni sommano a 100.",
              "Presenza mediana: mettendo in fila i parlamentari dal meno al più presente, è la presenza di chi sta a metà. Si calcola con le missioni escluse, su tutti i parlamentari con una presenza calcolata.",
              "I primi due valori hanno basi diverse: per questo la presenza su tutte le votazioni più le missioni non dà la presenza con le missioni escluse.",
              "Al Senato l’assenza si ricava: un senatore in carica il giorno del voto senza alcuna espressione registrata è assente.",
              "Per chi risulta in missione in tutte le votazioni del mandato la pagina scrive «In missione» al posto della presenza.",
              "Nel periodo della presidenza dell’Assemblea, i Presidenti di Camera e Senato non hanno voti espressi nei dati ufficiali: la pagina lo scrive al posto della presenza.",
              "Per chi ha un incarico di governo, una frase riporta le votazioni in missione e l’incarico con le sue date, come scritti nelle fonti.",
              "I valori sono arrotondati a un decimale: rifacendo la somma può risultare 99,9 o 100,1.",
            ]} />
          <Voce id={ANCORE.homeComposizione} titolo="Seggi"
            breve="Chi siede oggi alla Camera e al Senato, gruppo per gruppo."
            sapere={[
              "I seggi elettivi sono 400 alla Camera e 200 al Senato (Costituzione, artt. 56 e 57); al Senato si aggiungono i senatori a vita e di diritto in carica. Un seggio è vacante se è elettivo e nei dati ufficiali non ha un parlamentare in carica.",
              "Seggi di un gruppo: i parlamentari in carica iscritti al gruppo alla data dei dati, dalle adesioni ufficiali con le loro date; nel giorno di un cambio vale il nuovo gruppo. La pagina del gruppo mostra anche i seggi dopo la costituzione dei gruppi, al 27/10/2022, o alla data di inizio del gruppo, se è nato dopo.",
              "La data di un seggio vacante è il giorno dopo la fine dell’ultimo mandato non sostituito, dai mandati ufficiali; quando non si ricava così, la pagina non la indica.",
              "La disposizione dei punti è illustrativa: mostra i gruppi, non i posti in aula.",
            ]} />
          <Voce id={ANCORE.homeTemi} titolo="Tema"
            breve={`Ogni provvedimento ha uno dei ${numero(d.temi.length)} temi del sito, e il tema vale per tutte le sue votazioni.`}
            sapere={[
              "Il tema viene dalla commissione a cui il provvedimento è assegnato nei dati ufficiali o, dove serve, da una scelta della redazione (sezione 09). Conta solo il tema principale.",
              "Ogni tema mostra tre numeri: votazioni del tema, votazioni principali, provvedimenti con almeno una votazione principale.",
              "Le votazioni senza un atto collegato, le risoluzioni e le votazioni procedurali non hanno tema: contano in presenze e posizioni e sono nel profilo di ogni parlamentare, con il motivo.",
            ]} />
          <Voce id={ANCORE.votazioniPrincipaliTutte} titolo="Votazioni principali e tutte le votazioni"
            breve="In ogni pagina si sceglie tra le votazioni principali (vista iniziale) e tutte le votazioni."
            sapere={[
              "Votazioni principali: le otto categorie della sezione 05.",
              "Tutte le votazioni: anche emendamenti, articoli, ordini del giorno, questioni pregiudiziali e le altre votazioni sul provvedimento.",
              "Nelle pagine dei temi «Tutte le votazioni» comprende le votazioni con un tema; nelle pagine dei gruppi e dei partiti anche quelle senza tema del loro ramo.",
            ]} />
          <Voce id={ANCORE.temaPosizioni} idExtra={[ANCORE.temaNumeroVotazioni]} titolo="Posizione di un gruppo, di un partito, di una coalizione"
            breve="Per ogni votazione diciamo come si è espresso un gruppo, un partito o una coalizione, partendo dai voti dei suoi parlamentari quel giorno. Le stesse regole e soglie valgono per tutti.">
            <ol className="pic-passi">
              <li><strong>Chi conta.</strong> I parlamentari del soggetto alla data del voto con un voto registrato, compresi assenti e in missione. Se sono tutti in missione, la posizione non si calcola.</li>
              <li><strong>Assente</strong>, se i presenti sono meno del <strong>{pct(soglia("presenza_gruppo"))}</strong> dei membri senza missione.</li>
              <li><strong>Presenti, non hanno votato</strong>, se nessun presente ha votato favorevole, contrario o astenuto.</li>
              <li><strong>La scelta della maggioranza dei presenti</strong> (favorevole, contrario o astenuto), oppure <strong>Diviso</strong> se nessuna scelta supera il <strong>{pct(soglia("maggioranza_gruppo"))}</strong> dei presenti e le prime due sono separate da meno di <strong>{numero((soglia("divario_diviso") ?? NaN) * 100)} punti</strong>.</li>
            </ol>
            <p>Per partiti e coalizioni contano i parlamentari il cui gruppo o componente, alla data del voto, è associato al partito.</p>
            <p><strong>Nelle pagine dei temi.</strong> Ogni riga ha una barra con sei posizioni (favorevole, astenuto, contrario, diviso, presenti che non hanno votato, assente), in percentuale delle votazioni del tema in cui il soggetto ha una posizione; accanto, il loro numero. Sotto {numero(soglia("pochi_dati") ?? NaN)} votazioni la riga scrive «Pochi dati».</p>
            <p><strong>Nelle pagine dei gruppi e dei partiti.</strong> Sotto la posizione di ogni votazione principale, la barra con i voti dei parlamentari in quella votazione: gli stessi conteggi della pagina della votazione.</p>
            <p><strong>Perché il numero di votazioni cambia da un soggetto all’altro.</strong> Per tre motivi, uguali per tutti: contano le votazioni del ramo e del periodo in cui il soggetto ha parlamentari (un partito con soli deputati conta solo la Camera; un gruppo nato durante la legislatura conta dal giorno della sua nascita); le votazioni a scrutinio segreto sono tra le votazioni del tema, ma senza posizioni; se tutti i membri sono in missione, la votazione non entra nel numero del soggetto.</p>
            <h4 className="met-etichetta">Da sapere</h4>
            <ul className="elenco-punti">
              <li>Le soglie sono quelle scritte qui sopra e valgono per tutti.</li>
              {d.scissioni.map((x) => <li key={x.nome}>Un partito che si è diviso compare con il nome comune fino alla divisione e poi con i nomi dei nuovi partiti: «{x.nome}» fino al {x.fine.map((f) => `${data(f.data)} ${f.ramo === "camera" ? "alla Camera" : "al Senato"}`).join(" e al ")}, poi {x.successori.map((n) => `«${n}»`).join(" e ")}.</li>)}
              <li>Le questioni di fiducia sono tra le votazioni principali di ogni tema.</li>
            </ul>
          </Voce>
          <Voce id={ANCORE.parlamentare} titolo="Voti come il proprio gruppo"
            breve="Quante volte un parlamentare ha votato come il suo gruppo di quel giorno."
            formula="voti come il proprio gruppo ÷ voti confrontabili"
            sapere={[
              "Sono confrontabili i voti favorevoli, contrari o astenuti del parlamentare nelle votazioni in cui il gruppo ha una posizione favorevole, contraria o astenuta. Il profilo mostra la percentuale e, sotto, il numero dei voti diversi dal proprio gruppo.",
              "Le votazioni a scrutinio segreto restano fuori dal confronto: i voti individuali non sono pubblici.",
              "L’etichetta «Voto diverso dal gruppo» nelle righe delle votazioni segue la stessa regola.",
            ]} />
          <Voce id={ANCORE.partito} titolo="Partito di un parlamentare"
            breve="Il partito di un parlamentare è quello associato al suo gruppo, o alla sua componente del gruppo Misto, nel giorno di ogni voto."
            sapere={[
              "Una tabella della redazione collega gruppi e componenti ai partiti, con le date di inizio e fine (sezione 09). Le date di un parlamentare in un partito sono la prima e l’ultima votazione con quel partito.",
              "«Con il partito nell’ultima votazione» indica chi ha il partito nell’ultima votazione del ramo nei dati.",
              "Chi è nel gruppo Misto senza componente politica compare come «Gruppo Misto senza componente».",
              "I seggi di una componente del Misto non sono pubblicati dalla fonte: la pagina del partito scrive «Dato non disponibile».",
            ]} />
          <Voce id={ANCORE.parlamentareAtti} idExtra={[ANCORE.firmeRitirate]} titolo="Atti presentati"
            breve="I progetti di legge firmati da un parlamentare, come primo firmatario o come cofirmatario."
            sapere={[
              "Disegni e proposte di legge, ordinari e costituzionali, della XIX legislatura, dalle firme nei dati aperti. Ogni atto conta una volta per ruolo. Per i deputati contano gli atti della Camera, per i senatori gli atti del Senato: la stessa regola per tutti.",
              <>Esempio: il progetto <a className="link" href={ESEMPIO_RAMO.camera} target="_blank" rel="noopener noreferrer">A.C. 741 ↗</a>, presentato alla Camera il 28/12/2022, è al Senato l’atto <a className="link" href={ESEMPIO_RAMO.senato} target="_blank" rel="noopener noreferrer">S.1483 ↗</a>; nei dati dei due rami lo stesso deputato è primo firmatario. Nel suo profilo il progetto conta una volta, come atto della Camera.</>,
              "Contano le firme in vigore: le firme con una data di ritiro, presenti nei dati del Senato, restano fuori.",
              "Contano gli atti di iniziativa parlamentare; gli atti del Governo, del CNEL, delle regioni e di iniziativa popolare hanno altri firmatari.",
              "Mozioni, interrogazioni, interpellanze e ordini del giorno sono altri tipi di atto, oggi fuori dai dati del sito.",
            ]} />
          <Voce id={ANCORE.testoBreve} titolo="Titolo e testo breve delle votazioni"
            breve="Ogni votazione si presenta con due testi ufficiali: il titolo del provvedimento e, sotto, l’oggetto della votazione accorciato.">
            <p>Dall’oggetto togliamo solo le intestazioni che la Camera ripete all’inizio, quando il testo che segue ripete lo stesso elemento con lo stesso numero. Nessuna parola si aggiunge, si cambia o si sposta; se restano meno di {numero(regola.minParole)} parole, mostriamo l’oggetto intero. Gli oggetti del Senato restano come pubblicati. Passando sul testo breve compare l’oggetto intero.</p>
            <h4 className="met-etichetta">Le formule tolte, nell’ordine in cui si provano</h4>
            <ul className="elenco-punti" data-formule-testo-breve="">
              {[...regola.intere, ...regola.inizio].map((f) => <li key={f.nome} data-formula={f.nome}>{f.descrizione}</li>)}
            </ul>
            <p><strong>Esempio.</strong> Camera, <span className="cifre">{data(esempio.data)}</span>. Oggetto ufficiale: «{esempio.oggetto}». Testo breve: «{esempio.breve}».</p>
            <p><strong>Grafia del titolo.</strong> Le parole scritte tutte in maiuscolo nella fonte hanno la sola iniziale maiuscola; restano maiuscole le sigle di un elenco pubblico, i numeri romani e le lettere attaccate a cifre. «Fratelli d’Italia» e «Civici d’Italia» hanno la «d’» minuscola, come nel nome ufficiale. I caratteri che alcuni testi della Camera codificano due volte (per esempio «&amp;#39;» al posto dell’apostrofo) si mostrano come caratteri.</p>
          </Voce>
          <Voce id={ANCORE.emicicli} titolo="Emicicli"
            breve="Nel sito ci sono due emicicli, ognuno con un solo significato del colore. La disposizione è illustrativa, non la pianta dell’aula."
            sapere={[
              "Chi siede in Parlamento (home, pagine dei gruppi): un punto per seggio; il colore indica il gruppo, sempre con il nome accanto.",
              "Come hanno votato (pagina della votazione): un punto per ogni parlamentare con un voto registrato, compresi assenti e in missione; il colore indica il voto. I punti sono raggruppati per gruppo, nello stesso ordine della home.",
            ]} />
          <Voce id={ANCORE.foto} titolo="Foto dei parlamentari" breve={<FotoParlamentari />} />
        </div>
      </Sezione>

      <Sezione id={ANCORE.pagine} numero="07" titolo="Le pagine del sito">
        <div className="pic-tabella">
          <table>
            <thead><tr><th scope="col">Pagina</th><th scope="col">Sezioni</th></tr></thead>
            <tbody>
              <tr><th scope="row">Home</th><td>01 La legislatura in numeri · 02 Chi siede in Parlamento · 03 I temi · 04 Ultime votazioni · 05 La metodologia in breve</td></tr>
              <tr><th scope="row">Tema</th><td>01 In numeri · 02 Posizioni · 03 Votazioni principali</td></tr>
              <tr><th scope="row">Gruppo</th><td>01 Numeri chiave · 02 Come ha votato · 03 Parlamentari</td></tr>
              <tr><th scope="row">Parlamentare</th><td>01 Percorso · 02 Presenza e missioni · 03 Numeri dell’attività · 04 Votazioni principali</td></tr>
              <tr><th scope="row">Partito</th><td>01 Gruppi parlamentari · 02 Parlamentari · 03 Come ha votato</td></tr>
              <tr><th scope="row">Votazioni</th><td>Elenco con filtri e ricerca</td></tr>
              <tr><th scope="row">Votazione</th><td>01 I numeri · 02 Come hanno votato · 03 Per gruppo</td></tr>
            </tbody>
          </table>
        </div>
        <div className="pic-voci mt-6">
          <Voce id={ANCORE.homeUltime} titolo="Ultime votazioni (home)" breve="Le quattro votazioni principali più recenti di Camera e Senato, per data e seduta, con titolo, data, ramo, testo breve, esito e «Fonte ↗»." />
          <Voce id={ANCORE.temaVotazioni} titolo="Votazioni principali del tema" breve="I provvedimenti del tema con almeno una votazione principale, dal più recente; per ognuno le sue votazioni, con data, ramo ed esito. Il titolo è quello della scheda della redazione, se c’è, altrimenti il titolo ufficiale." />
          <Voce id={ANCORE.gruppoMembri} titolo="Parlamentari del gruppo"
            breve="Tutti i parlamentari che hanno aderito al gruppo, dalle adesioni ufficiali, in ordine alfabetico, in tre elenchi."
            sapere={[
              "Nel gruppo dall’inizio: in carica nel gruppo dal 27/10/2022, o dalla nascita del gruppo.",
              "Entrati dopo: con il gruppo di provenienza, quando l’adesione precedente finisce il giorno dell’ingresso o il giorno prima.",
              "Usciti: con il gruppo successivo, quando la nuova adesione comincia il giorno dell’uscita o il giorno dopo, oppure con la fine del mandato.",
              "Due periodi nello stesso gruppo che si toccano (per esempio un cambio di componente nel Misto) contano come uno.",
              "Nome del gruppo nel tempo: il Senato pubblica le denominazioni dei gruppi con le loro date; per la Camera, i nomi precedenti vengono dalle etichette ufficiali degli incarichi del gruppo (presidente, tesoriere, segretario). Se alla data di un voto il gruppo aveva un altro nome, la riga lo indica.",
            ]} />
          <Voce id={ANCORE.parlamentarePercorso} titolo="Percorso del parlamentare" breve="Partiti, gruppi e incarichi nella legislatura: i gruppi dalle adesioni ufficiali, con le date e, nel Misto, la componente; il partito di ogni periodo; gli incarichi pubblicati dalle fonti ufficiali." />
          <Voce id={ANCORE.parlamentareVotazioni} titolo="Votazioni principali del parlamentare"
            breve="Per ogni votazione principale del mandato: il voto registrato, anche «In missione» e «Assente», la posizione del gruppo di quel giorno e, se diversi, «Voto diverso dal gruppo». I bottoni sopra l’elenco mostrano solo le votazioni con quel voto."
            sapere={["Il margine colorato della riga indica: verde, favorevole come il gruppo; rosso, contrario come il gruppo; giallo scuro, astenuto come il gruppo; ocra, voto diverso dal gruppo; nero, gli altri casi."]} />
          <Voce id={ANCORE.votazioniElenco} titolo="Elenco delle votazioni"
            breve="Vista iniziale: le votazioni principali, dalla più recente, 20 per pagina. «Tutte le votazioni» mostra ogni votazione nei dati, anche verifiche del numero legale e controprove."
            sapere={["Filtri per tema, ramo, tipo, esito e anno; la ricerca guarda il titolo e l’oggetto ufficiale.", "Le votazioni principali hanno una pagina propria; le altre portano alla fonte ufficiale. L’esito è scritto «Approvata» o «Respinta», come pubblicato dalla fonte.", "Le verifiche del numero legale del Senato non hanno esito nella fonte: la riga scrive «Nessun esito nella fonte»."]} />
          <Voce id={ANCORE.votazione} titolo="Pagina della votazione"
            breve="Titolo, data, ramo, seduta, esito, tema e collegamenti alla fonte, agli atti e, per le leggi, a Normattiva."
            sapere={["In «I numeri», favorevoli, contrari, astenuti, presenti e votanti come li pubblica la fonte.", "In «Come hanno votato» e «Per gruppo», per ogni gruppo, con il nome di quel giorno: favorevoli, contrari, astenuti, presenti che non hanno votato, chi presiede la seduta senza voto, assenti e in missione.", "Per le votazioni a scrutinio segreto la pagina mostra i totali."]} />
        </div>
      </Sezione>

      <Sezione id={ANCORE.limiti} numero="08" titolo="Casi particolari nei dati" sottotitolo="Riportiamo i dati come li pubblicano Camera e Senato. Questi sono i casi in cui serve una regola in più.">
        <ul className="punti-cardine pic-casi">
          {[
            ["Totali e voti individuali", <>Per ogni votazione confrontiamo i totali ufficiali con la somma dei voti individuali. Se la fonte pubblica numeri diversi tra loro, li riportiamo come pubblicati e la pagina della votazione lo dice. Se questi casi superano lo {meta.soglie?.anomalie_fonte !== undefined ? percentuale(meta.soglie.anomalie_fonte * 100, 1) : "Dato non disponibile"} delle votazioni di un ramo, la pubblicazione si ferma per una verifica.</>],
            ["Scrutinio segreto", "La fonte pubblica chi ha partecipato ma non come ha votato: chi ha partecipato conta come presente e la pagina mostra i totali."],
            ["Missioni", "Restano fuori dal calcolo della presenza principale."],
            ["Assenze al Senato", "Si ricavano: un senatore in carica il giorno del voto senza alcuna espressione registrata è assente."],
            ["Presidenti di Camera e Senato", "Nel periodo della presidenza la pagina scrive che nei dati ufficiali non risultano voti espressi."],
            ["Verifiche del numero legale e controprove", "Sono nell’elenco delle votazioni e contano a parte."],
            ["Votazioni per alzata di mano", "Non hanno voti individuali nei dati aperti di Camera e Senato e restano fuori dai conteggi."],
            ["Periodo", "I numeri riguardano la XIX legislatura fino all’ultima votazione disponibile, indicata in testa a ogni pagina. I dati possono arrivare dalle fonti con qualche giorno di ritardo."],
          ].map(([t, x]) => (
            <li key={t as string}><article className="punto-cardine pic-caso"><h3 className="punto-cardine-titolo">{t}</h3><p className="mt-2 text-gray-1">{x}</p></article></li>
          ))}
        </ul>
      </Sezione>

      <Sezione id={ANCORE.scelte} numero="09" titolo="Scelte della redazione" sottotitolo="I calcoli sono automatici. Alcune informazioni, però, non sono nei dati ufficiali: le registra la redazione in tabelle con date e fonti, con la stessa regola per tutti.">
        <div className="pic-tabella">
          <table>
            <thead><tr><th scope="col">Scelta</th><th scope="col">Regola</th></tr></thead>
            <tbody>
              <tr><th scope="row">Tema dei provvedimenti</th><td>Ogni provvedimento ha uno dei {numero(d.temi.length)} temi; un provvedimento nuovo resta senza tema finché la redazione non lo assegna</td></tr>
              <tr><th scope="row">Gruppo → partito</th><td>Ogni gruppo e ogni componente del Misto è collegato a un partito, con date di inizio e fine</td></tr>
              <tr><th scope="row">Nomi brevi</th><td>Un nome leggibile per gruppi e partiti; il nome ufficiale resta accanto</td></tr>
              <tr><th scope="row">Testo breve</th><td>Si tolgono solo le formule descritte in «Titolo e testo breve delle votazioni»</td></tr>
              <tr><th scope="row">Note sulle anomalie</th><td>Descrivono il dato e citano la fonte ufficiale</td></tr>
            </tbody>
          </table>
        </div>
      </Sezione>

      <Sezione id={ANCORE.aggiornamento} numero="10" titolo="Come si aggiornano i dati" sottotitolo="I dati si aggiornano ogni notte con un programma che legge i dati aperti di Camera e Senato. La data dell’ultimo aggiornamento è in testa a ogni pagina.">
        <ul className="punti-cardine pic-casi">
          <li><article className="punto-cardine"><h3 className="punto-cardine-titolo">Ogni notte</h3><p className="mt-2 text-gray-1">Per ciascun ramo rileggiamo parlamentari, gruppi, adesioni e le votazioni {agg?.giorni_votazioni ? <>degli ultimi <span className="cifre">{numero(agg.giorni_votazioni)}</span> giorni</> : "dei giorni precedenti"}, comprese quelle già pubblicate; poi ricalcoliamo tipi, temi, votazioni principali e statistiche.</p></article></li>
          <li><article className="punto-cardine"><h3 className="punto-cardine-titolo">Ogni settimana</h3><p className="mt-2 text-gray-1">Rileggiamo anche gli atti presentati {agg?.giorni_atti ? <>negli ultimi <span className="cifre">{numero(agg.giorni_atti)}</span> giorni</> : "di recente"}, con firmatari e iter, tutte le votazioni della Camera della legislatura e, a rotazione, un anno di votazioni del Senato.</p></article></li>
          <li><article className="punto-cardine"><h3 className="punto-cardine-titolo">Prima di pubblicare</h3><p className="mt-2 text-gray-1">I dati nuovi vanno online solo se passano i controlli qui sotto; altrimenti restano online quelli precedenti.</p></article></li>
        </ul>
        <div className="met-testo mt-6">
          <ul className="elenco-punti">
            <li>I totali di ogni votazione coincidono con la somma dei voti individuali, salvo i casi pubblicati così dalla fonte (sezione 08).</li>
            <li>Ogni votazione principale con un problema dei dati ha la sua nota.</li>
            <li>Ogni voto ha un gruppo, salvo i periodi documentati, e un partito.</li>
            <li>Ogni votazione e ogni atto hanno il collegamento alla fonte ufficiale, e ogni collegamento tra votazione e atto porta a dati che esistono.</li>
            <li>Ogni questione di fiducia e ogni mozione di sfiducia è riconosciuta.</li>
          </ul>
          <p><strong>Le scelte restano alla redazione.</strong> Il programma non fa scelte editoriali: un provvedimento nuovo resta senza tema e una votazione principale nuova resta senza scheda finché la redazione non registra la scelta; un gruppo o una componente del Misto senza partito ferma la pubblicazione finché la redazione non registra il collegamento.</p>
          <p><strong>Se una fonte non risponde,</strong> {agg?.tentativi_extra && agg?.attesa_minuti ? <>il programma riprova <span className="cifre">{numero(agg.tentativi_extra)}</span> volte a distanza di <span className="cifre">{numero(agg.attesa_minuti)}</span> minuti; poi, </> : null}per quel ramo restano online i dati precedenti con la loro data.</p>
        </div>
      </Sezione>

      <Sezione id={ANCORE.comeCitare} numero="11" titolo="Come citare">
        <div className="met-testo">
          <p><strong>In un articolo o in un post:</strong> Fonte: elaborazione di Parlamento in chiaro su dati di Camera dei deputati e Senato della Repubblica, con il collegamento alla pagina usata.</p>
          <p><strong>Una pagina del sito:</strong> Parlamento in chiaro, «[titolo della pagina]», [indirizzo della pagina], consultato il [data].</p>
          <p>Licenza e condizioni di riuso: <NavLink className="link" href="/note-legali/#licenze">Note legali › Licenze e riuso</NavLink>.</p>
        </div>
      </Sezione>
    </div>
  );
}
