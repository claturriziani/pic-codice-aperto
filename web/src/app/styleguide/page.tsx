import type { Metadata } from "next";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { HomeTitle } from "@/components/ui/HomeTitle";
import { Marchio } from "@/components/ui/Marchio";
import { KpiNumber } from "@/components/ui/KpiNumber";
import { Reveal } from "@/components/ui/Reveal";
import { Ring } from "@/components/ui/Ring";
import { SectionHead } from "@/components/ui/SectionHead";
import { SourceNote } from "@/components/ui/SourceNote";
import { PageHead } from "@/components/ui/PageHead";
import { TemaIcon } from "@/components/ui/TemaIcon";
import { Counter } from "@/components/ui/Counter";
import { Kpi } from "@/components/ui/KpiNumber";
import { HowDialog } from "@/components/ui/MethodNote";
import { leggiTemi } from "@/lib/votazioni";
import { ANCORE } from "@/lib/metodologia";
import { leggiMeta } from "@/lib/data";
import tokens from "@/lib/tokens.generated.json";
import { DemoChip, DemoControlli, DemoEmicicli, DemoOverlay, DemoPosizioni, DemoSeg, DemoTabella, Esempio } from "./Demo";

// La /styleguide è una pagina di lavoro: noindex anche in produzione.
export const metadata: Metadata = { title: "Styleguide", robots: { index: false, follow: false } };

const T = tokens as Record<string, string>;
const GRUPPI_TOKEN: { id: string; titolo: string; prefisso: string; nota?: string }[] = [
  { id: "base", titolo: "Base neutra (v3.1 §3.1: carta e inchiostro)", prefisso: "" },
  { id: "v31-voto", titolo: "Posizione di voto v3.1 (--v-*)", prefisso: "--v-", nota: "Tabellone d’aula; i nomi --vote-* sono alias di questi token." },
  { id: "v31-partiti", titolo: "Partiti v3.1 (--p-*)", prefisso: "--p-", nota: "§3.3; i nomi --party-* sono alias. I partiti non elencati nel §3.3 tengono il token di prima (D-138 A (a))." },
  { id: "voto", titolo: "Posizione di voto (--vote-*)", prefisso: "--vote-", nota: "«Assente» si usa con tratteggio a 45°; «diviso» solo come contorno." },
  { id: "coalizioni", titolo: "Coalizioni (--coal-*)", prefisso: "--coal-", nota: "«nuovi» si usa sempre con tratteggio (D-52)." },
  { id: "partiti", titolo: "Partiti (--party-*)", prefisso: "--party-", nota: "Ordine da sinistra a destra nell’emiciclo. azione-iv ha il suo (D-73)." },
  { id: "emicicli", titolo: "Emicicli (--seat-*)", prefisso: "--seat-" },
];
const BASE = ["--background", "--surface", "--ink", "--gray-1", "--gray-2", "--line", "--line-strong", "--seat", "--muted"];
const INDICE = [
  ["v31", "Design system v3.1"], ["token", "Token"], ["tipografia", "Tipografia"], ["titolo-home", "Titolo home"], ["struttura", "Struttura"], ["numeri", "Numeri"],
  ["emicicli", "Emicicli"], ["posizioni", "Posizioni"], ["tabelle", "Tabella"], ["overlay", "Tooltip, drawer e finestra"], ["stati", "Fonti e stati vuoti"],
  ["non-inclusi", "Non inclusi"],
];

function Campione({ nome }: { nome: string }) {
  const tratteggio = nome === "--coal-nuovi" || nome === "--vote-assente";
  return (
    <li>
      <div className="campione" data-tratteggio={tratteggio} style={{ background: `var(${nome})` }} />
      <div className="piccolo mt-1" style={{ fontWeight: 500 }}>{nome}</div>
      <div className="nota cifre">{T[nome]}</div>
    </li>
  );
}

const Sezione = ({ id, children }: { id: string; children: React.ReactNode }) => (
  <section id={id} className="py-12" style={{ borderTop: "1px solid var(--line)" }}>{children}</section>
);

export default function Page() {
  const meta = leggiMeta();
  const fonti = meta.fonte.map((f) => ({ nome: f.nome, url: f.url }));
  return (
    <div className="contenitore pb-12">
      <header className="py-12">
        <p className="nota">Pagina di lavoro, non indicizzata · Design system v3.1 (docs/11_DESIGN_v3.1.md; A1, D-138)</p>
        <h1 className="mt-2 text-[length:var(--fs-display)]">Styleguide</h1>
        <p className="mt-3 text-gray-1" style={{ maxWidth: "var(--read)" }}>
          Componenti e token del sito. Tutti i dati qui sotto sono <strong>finti</strong> (gruppi A, B, C…) e marcati come esempio; nessun nome reale di persone o partiti.
          Solo la data di «Aggiornato al» è quella reale di <code>meta.json</code>.
        </p>
        <nav aria-label="Sezioni della styleguide" className="mt-4">
          <ul className="flex flex-wrap gap-x-4 gap-y-0 piccolo">
            {INDICE.map(([id, nome]) => <li key={id}><a className="link inline-block py-1" href={`#${id}`}>{nome}</a></li>)}
          </ul>
        </nav>
      </header>

      <Sezione id="v31">
        <SectionHead numero="00" titolo="Design system v3.1: componenti condivisi" sottotitolo="Istruzioni §1.2 (A1, D-138). Le pagine li adottano in A2; qui ogni componente con dati di esempio." />
        <div className="grid gap-10">
          <div>
            <p className="nota mb-2"><code>Header</code>: testatina inchiostro («XIX legislatura · Edizione del …», data di <code>meta.json</code>) sopra l’header sticky opaco; <code>Footer</code>: filetto doppio 3 px, marchio e frase, tre colonne. Sono quelli di questa pagina.</p>
          </div>
          <div>
            <p className="nota mb-2"><code>PageHead</code>: occhiello mono → titolo display → introduzione → controlli, entrata da sinistra d1–d4 (ferma con movimento ridotto). Qui il titolo è un div: la pagina ha già il suo h1. <Esempio /></p>
            <PageHead come="div" occhiello="Sezione · Esempio" titolo="Titolo di pagina di esempio" intro={<p>Introduzione di esempio, al massimo 680 px. Testo senza significato.</p>} controlli={<DemoSeg />} />
          </div>
          <div>
            <p className="nota mb-2"><code>SectionHead</code>: filetto, numero, «/ Titolo», sottotitolo (questa stessa testata).</p>
          </div>
          <div>
            <p className="nota mb-2"><code>Counter</code> e <code>Kpi</code>: valore finale nell’HTML, conteggio dal 60% al 100% quando in vista, mai uno 0 provvisorio; «Dato non disponibile» se il valore manca. <Esempio /></p>
            <p className="mb-4">Contatore in linea: <Counter valore={4321} /> · <Counter valore={64.2} decimali={1} unita="%" /> · <Counter valore={null} /></p>
            <div className="grid gap-10 sm:grid-cols-3">
              <Kpi valore={6789} etichetta="Kpi di esempio" />
              <Kpi valore={null} motivo="Esempio: il valore non è nei dati." etichetta="Kpi senza dato" />
            </div>
          </div>
          <div>
            <p className="nota mb-2"><code>Seg</code>: bottoni 44 px, selezionato pieno inchiostro con mirino. <Esempio /></p>
            <DemoSeg />
          </div>
          <div>
            <p className="nota mb-2"><code>Reveal</code>: vedi «Struttura». <code>HowDialog</code>: «Come lo calcoliamo» con «Cosa vedi» e «Come leggerlo».</p>
            <HowDialog titolo="Esempio di finestra" ancora={ANCORE.parlamentare} cosaVedi={<p>Testo di esempio.</p>} formula={<p>Testo di esempio.</p>} />
          </div>
          <div>
            <p className="nota mb-2"><code>TemaIcon</code>: dieci icone, sempre accanto al nome del tema (§2-bis). Misure 72, 48, 44, 28, 22 px.</p>
            <ul className="grid list-none gap-4 p-0" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))" }} data-temi-icone="true">
              {leggiTemi().map((t) => <li key={t.id} className="flex items-center gap-3"><TemaIcon tema={t.id} size={44} /><span>{t.nome}</span></li>)}
            </ul>
            <p className="mt-4 flex flex-wrap items-end gap-4" aria-label="Misure dell'icona">
              {[72, 48, 44, 28, 22].map((n) => <span key={n} className="flex items-center gap-2"><TemaIcon tema={leggiTemi()[0].id} size={n} /><span className="nota cifre">{n} px</span></span>)}
            </p>
          </div>
        </div>
      </Sezione>

      <Sezione id="token">
        <SectionHead numero="01" titolo="Token" sottotitolo="Il colore si usa solo per i dati. Ogni colore ha sempre sigla o etichetta." />
        <div className="grid gap-10">
          {GRUPPI_TOKEN.map((g) => {
            const nomi = g.prefisso === "" ? BASE : Object.keys(T).filter((n) => n.startsWith(g.prefisso));
            return (
              <div key={g.id}>
                <h3 className="piccolo mb-1" style={{ fontFamily: "var(--sans)", fontWeight: 600 }}>{g.titolo}</h3>
                {g.nota && <p className="nota mb-3">{g.nota}</p>}
                <ul className="grid list-none gap-4 p-0" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))" }}>
                  {nomi.map((n) => <Campione key={n} nome={n} />)}
                </ul>
              </div>
            );
          })}
        </div>
      </Sezione>

      <Sezione id="tipografia">
        <SectionHead numero="02" titolo="Tipografia" sottotitolo="Newsreader per titoli e numeri, Archivo per il testo, IBM Plex Mono per occhielli, date e fonti (v3.1 §4)." />
        <div className="grid gap-5">
          <p style={{ fontFamily: "var(--serif)", fontSize: "var(--fs-display)", lineHeight: 1.1 }}>Titolo di pagina · serif {T["--fs-display"]}</p>
          <p style={{ fontFamily: "var(--serif)", fontSize: "var(--fs-h2)", lineHeight: 1.2 }}>Titolo di sezione · serif {T["--fs-h2"]}</p>
          <p className="kpi-num">1.234 <span className="nota">numero eroe, cifre tabulari</span></p>
          <p className="num-font" style={{ fontSize: "30px" }}>5.678 <span className="nota">num-font: Newsreader 500, cifre tabulari</span></p>
          <p className="kicker">Occhiello · IBM Plex Mono maiuscolo</p>
          <p className="label">Etichetta, date, fonti · IBM Plex Mono</p>
          <p style={{ fontWeight: 600 }}>Etichetta forte · Archivo 600 {T["--fs-body"]}</p>
          <p>Corpo del testo · Archivo 400 {T["--fs-body"]}, interlinea 1,55. Testo di esempio senza significato.</p>
          <p className="piccolo">Piccolo, interfaccia e tabelle · Archivo {T["--fs-small"]}</p>
          <p className="nota">Note, fonti e date · Archivo {T["--fs-note"]}, <code>--gray-2</code> ({T["--gray-2"]})</p>
        </div>
      </Sezione>

      <Sezione id="titolo-home">
        <SectionHead numero="03" titolo="Marchio e titolo della home" sottotitolo={<>Occhiello, h1 su due righe («Parlamento in chiaro.», maiuscolo solo di stile) e sottotitolo, in sequenza al caricamento. {T["--fs-home-title"]} sotto 768 px, 88 px da 768 px.</>} />
        <div className="py-4">
          <p className="nota mb-2">Marchio dell’header: sigla in serif regular (senza corsivo, D-119), chiara, in un quadrante pieno nero con quattro angolari chiari (D-120, token <code>--marchio-fondo</code> e <code>--marchio-segno</code>), nome su due righe in maiuscolo; solo inchiostro. Gli angolari sono il componente <code>Angolari</code>, lo stesso dei bottoni di selezione. Colori e logo definitivi rinviati.</p>
          <Marchio />
        </div>
        <div className="py-4"><HomeTitle come="div" /></div>
        <p className="nota mt-6">Il nome, la sigla e l’indirizzo del sito vengono da <code>PROGETTO</code> in <code>lib/site.ts</code> (D-91). Qui il titolo è un div perché la /styleguide ha già il proprio h1; in home è l’unico h1.</p>
      </Sezione>

      <Sezione id="struttura">
        <SectionHead numero="04" titolo="Struttura" sottotitolo="Sezioni aperte con divisori; card solo per elementi ripetuti." />
        <div className="grid gap-8">
          <div><p className="nota mb-2">Chip di partito e coalizione <Esempio /></p><DemoChip /></div>
          <div className="grid gap-4 md:grid-cols-3">
            {["Elemento A", "Elemento B", "Elemento C"].map((t) => (
              <Card key={t} interattiva><p style={{ fontWeight: 600 }}>{t}</p><p className="piccolo text-gray-1 mt-1">Card (raggio 8 px, ombra solo all’hover).</p></Card>
            ))}
          </div>
          <Reveal><p className="piccolo text-gray-1">Questo blocco compare con una leggera dissolvenza al primo ingresso in vista, una sola volta, e termina a piena opacità. Con movimento ridotto è subito visibile.</p></Reveal>
          <DemoControlli />
        </div>
      </Sezione>

      <Sezione id="numeri">
        <SectionHead numero="05" titolo="Numeri e anelli" sottotitolo="Il valore finale è nell’HTML; il conteggio parte una volta all’ingresso in vista e non mostra mai 0." />
        <p className="mb-6"><Esempio /></p>
        <div className="grid gap-10 sm:grid-cols-3">
          <KpiNumber valore={12345} etichetta="Numero di esempio" confronto="confronto di esempio" />
          <KpiNumber valore={87.5} decimali={1} unita="%" etichetta="Percentuale di esempio" />
          <KpiNumber valore={null} motivo="Esempio: il valore non è nei dati." etichetta="Valore mancante" />
        </div>
        <div className="mt-10 flex flex-wrap gap-10">
          <Ring valore={92.3} etichetta="Anello alto (esempio)" />
          <Ring valore={18.6} etichetta="Anello basso (esempio)" />
          <Ring valore={null} motivo="Esempio: il valore non è nei dati." etichetta="Anello senza dato" />
        </div>
        <p className="nota mt-4">L’arco è sempre in inchiostro: non cambia colore in base al valore.</p>
      </Sezione>

      <Sezione id="emicicli">
        <SectionHead numero="06" titolo="Emicicli" sottotitolo="Composizione, non posizioni di voto. Selezione condivisa tra i due rami e la legenda." />
        <p className="mb-6"><Esempio /> Il Gruppo E esiste solo nella «Camera» e il Gruppo D solo nel «Senato»: scegliendoli, l’altro emiciclo resta neutro e lo dice.</p>
        <DemoEmicicli />
      </Sezione>

      <Sezione id="posizioni">
        <SectionHead numero="07" titolo="Barre di posizione" sottotitolo="Solo colori --vote-*; il nome del gruppo sta in un’area distinta. Sei categorie (D-73 punto 4, T3.3): favorevole, astenuto, contrario, diviso (solo contorno), presenti che non hanno votato (grigio pieno), assente (grigio tratteggiato). Sotto la barra i valori diversi da zero; tutte le categorie nella legenda." />
        <p className="mb-6"><Esempio /></p>
        <DemoPosizioni />
      </Sezione>

      <Sezione id="tabelle">
        <SectionHead numero="08" titolo="Tabella" sottotitolo="Ordinabile, con ricerca, cifre tabulari." />
        <p className="mb-6"><Esempio /></p>
        <DemoTabella />
      </Sezione>

      <Sezione id="overlay">
        <SectionHead numero="09" titolo="Tooltip, drawer e finestra" sottotitolo="Livelli sovrapposti: ombre --shadow-2 e --shadow-3." />
        <DemoOverlay />
        <p className="nota mt-6"><strong>Finestra (Dialog) · D-83.</strong> Finestra modale centrata, larghezza massima 520 px (16 px di margine su mobile); «Come lo calcoliamo» la usa al posto del drawer. Il drawer resta per il dettaglio di una votazione e per i filtri su mobile.</p>
        <p className="nota mt-2">Mega menù dei temi: si apre dalla freccia accanto a «Temi» nell’header; Esc lo chiude e riporta il focus.</p>
      </Sezione>

      <Sezione id="stati">
        <SectionHead numero="10" titolo="Fonti e stati vuoti" />
        <div className="grid gap-8">
          <div>
            <p className="nota mb-2">Nota di data (nelle pagine: «Aggiornato al …» da <code>meta.json</code>; le fonti stanno nel piè di pagina e in «Le fonti» della Metodologia)</p>
            <SourceNote aggiornatoIl={meta.aggiornato_il} />
            <p className="nota mt-4 mb-2">Nota con fonte (variante con <code>fonti</code>, per usi particolari)</p>
            <SourceNote fonti={fonti} aggiornatoIl={meta.aggiornato_il} />
          </div>
          <div>
            <p className="nota mb-2">Stato vuoto</p>
            <EmptyState motivo="Esempio: il motivo viene dai dati." />
          </div>
        </div>
      </Sezione>

      <Sezione id="non-inclusi">
        <SectionHead numero="11" titolo="Non inclusi in T3.0" />
        <ul className="piccolo text-gray-1 grid gap-2" style={{ maxWidth: "var(--read)", listStyle: "disc", paddingLeft: "1.2em" }}>
          <li>Ticker delle ultime votazioni: non realizzato (addendum v2 §9: scelta della proposta, non obbligo).</li>
          <li>Ricerca nell’header: arriva con Pagefind.</li>
          <li>Proposte del §10 dell’addendum v2: non implementate.</li>
        </ul>
      </Sezione>
    </div>
  );
}
