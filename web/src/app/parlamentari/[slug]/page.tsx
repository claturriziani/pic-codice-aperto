import type { Metadata } from "next";
import { metadati } from "@/lib/metadati";
import { datiPersona, JsonLd } from "@/components/DatiStrutturati";
import { TexturaStampa } from "@/components/ui/TexturaStampa";
import { testiStampa } from "@/lib/home";
import { VotiPrincipaliProfilo } from "@/components/parlamentari/VotiPrincipaliProfilo";
import { KpiNumber, NumeroAnimato } from "@/components/ui/KpiNumber";
import { MethodNote } from "@/components/ui/MethodNote";
import { SectionHead } from "@/components/ui/SectionHead";
import { SourceNote } from "@/components/ui/SourceNote";
import { elencaParlamentari } from "@/lib/data";
import { DATO_NON_DISPONIBILE, data, numero, percentuale } from "@/lib/format";
import { MOTIVO } from "@/lib/etichette";
import { ANCORE } from "@/lib/metodologia";
import { FotoProfilo } from "@/components/FotoParlamentare";
import { fotoDi } from "@/lib/foto";
import { leggiDatiProfilo, NOME_RAMO, type DatiProfilo, type TappaGruppo, type TappaPartito } from "@/lib/parlamentari";
import type { Incarico } from "@/types/data";
import { attributiRicerca } from "@/lib/ricerca";

export const dynamicParams = false;
export const generateStaticParams = () => elencaParlamentari().map((slug) => ({ slug }));

/** «deputato/deputata», «senatore/senatrice» dal genere della fonte; senza genere la forma del ramo. */
function qualifica(p: Pick<DatiProfilo, "ramo" | "genere">): string {
  if (p.ramo === "camera") return p.genere === "F" ? "deputata" : p.genere === "M" ? "deputato" : "membro della Camera dei deputati";
  return p.genere === "F" ? "senatrice" : p.genere === "M" ? "senatore" : "membro del Senato della Repubblica";
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  const p = leggiDatiProfilo(slug);
  const partito = p.partito?.partito ? ` (${p.partito.partito.breve})` : "";
  const titolo = `${p.nome} ${p.cognome}`;
  // testo senza aggettivi (S4-01): «Nome Cognome, deputato/a (Partito): presenze, voti e attività nella XIX legislatura»
  return metadati(titolo, `${titolo}, ${qualifica(p)}${partito}: presenze, voti e attività nella XIX legislatura.`);
}

const IN_RAMO = { camera: "alla Camera", senato: "al Senato" } as const;
const DEL_RAMO = { camera: "della Camera", senato: "del Senato" } as const;

/** Valore non numerico («In missione»): testo statico con l'aspetto dei Kpi. I numeri usano KpiNumber (D-117). */
function Numero({ valore, etichetta, children }: { valore: string; etichetta: string; children?: React.ReactNode }) {
  return (
    <div className="kpi">
      <div className="kpi-num">{valore}</div>
      <div className="kpi-etichetta">{etichetta}</div>
      {children && <div className="nota mt-1">{children}</div>}
    </div>
  );
}

function Vuoto({ testo, etichetta }: { testo: string; etichetta: string }) {
  return (
    <div className="kpi">
      <p className="vuoto piccolo">{testo}</p>
      <div className="kpi-etichetta">{etichetta}</div>
    </div>
  );
}

const nomePresidenza = (ramo: "camera" | "senato") =>
  ramo === "camera"
    ? "Nei dati ufficiali della Camera non risultano voti registrati per il Presidente della Camera nel periodo della presidenza."
    : "Nei dati ufficiali del Senato non risulta alcun voto espresso per il Presidente del Senato nel periodo della presidenza.";

function NomeGruppo({ g }: { g: TappaGruppo }) {
  const nome = g.gruppo.href ? <a className="link" href={g.gruppo.href}>{g.gruppo.breve}</a> : g.gruppo.breve;
  return <>{nome}{g.componente ? <> · componente {g.componente}</> : null}</>;
}
function NomePartito({ t }: { t: TappaPartito }) {
  if (!t.partito) return <>{t.misto ? "Gruppo Misto senza componente" : DATO_NON_DISPONIBILE}</>;
  return t.partito.href ? <a className="link" href={t.partito.href}>{t.partito.breve}</a> : <>{t.partito.breve}</>;
}
const periodo = (dal: string | null, al: string | null) =>
  al ? <>dal <span className="cifre">{data(dal)}</span> al <span className="cifre">{data(al)}</span></> : <>dal <span className="cifre">{data(dal)}</span></>;
/** Conteggio di «Presenza e missioni»: contatore animato se il dato c'è, altrimenti «Dato non disponibile» (mai uno zero). */
const Conteggio = ({ v }: { v: number | null }) =>
  v === null ? <strong className="cifre">{DATO_NON_DISPONIBILE}</strong> : <NumeroAnimato valore={v} className="cifre" />;
/** D-138 D: etichette dei tre valori di presenza (approvate dalla redazione il 16/11/2026). */
const ETICHETTE_PRESENZA = {
  presenza: "Presenza (missioni escluse dal calcolo)",
  suTutte: "Presenza su tutte le votazioni",
  missioni: "Votazioni in missione",
} as const;
const testoIncarico = (i: Incarico) => `${i.organo}${i.ruolo ? `, ${i.ruolo}` : ""}`;


/** «Come lo calcoliamo» + «Aggiornato al …» in fondo a una sezione di dati (v3.1 §5, §9 punto 4). */
function Metodo({ children, aggiornato }: { children: React.ReactNode; aggiornato: string | null }) {
  return <div className="come-lo-calcoliamo">{children}<SourceNote aggiornatoIl={aggiornato} /></div>;
}

/**
 * Profilo del parlamentare (U4, perimetro ridotto di docs/15 §3 D8; design v3.1, A2, D-140). Intestazione come in
 * 07_profilo: foto ufficiale intera con didascalia o, se manca, avatar quadrato con retino e iniziali (D-150), occhiello «Parlamentare · Ramo», nome, mandato e
 * scheda ufficiale, tre campi Gruppo · Partito · Circoscrizione. Sezioni: 01 Percorso; 02 Presenza e missioni (i tre valori
 * di D-138 D con i conteggi e la presenza mediana del ramo); 03 Numeri dell'attività (voti come il proprio gruppo, atti
 * presentati); 04 Votazioni principali (filtro per tema `?tema=`, conteggi per voto `?voto=`). La sezione «Numeri chiave»
 * del §1.3 non c'è più: il suo contenuto è in 02 e 03 (D-140). Contatori animati come in home (D-117).
 */
export default async function Page({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const p = leggiDatiProfilo(slug);
  const { s, mediana, nPersoneMediana, presidenza } = p.presenza;
  const sempre = p.presenza.sempreInMissione;
  const motivo = s?.motivo ? MOTIVO[s.motivo] ?? null : null;
  const nome = `${p.nome} ${p.cognome}`;
  const foto = fotoDi(p.id);
  const ultimo = p.ultimoDato;
  const periodoDati = <>XIX legislatura, fino al <span className="cifre">{data(ultimo)}</span></>;
  const mancante = `${DATO_NON_DISPONIBILE}${motivo ? `. ${motivo}` : ""}`;
  const pct = (v: number | null | undefined) => v !== null && v !== undefined;
  return (
    <div className="contenitore" data-profilo={p.id}>
      <JsonLd dati={datiPersona(p, qualifica(p))} />
      <header className="profilo-testa-v3 testata-stampa" {...attributiRicerca("parlamentare", nome, p.ramo)}>
        <TexturaStampa testi={testiStampa()} />
        <FotoProfilo nome={p.nome} cognome={p.cognome} url={foto?.url ?? null} ramo={foto?.ramo ?? p.ramo} />
        <div className="min-w-0">
          <p className="kicker slide-in d1">Parlamentare · {NOME_RAMO[p.ramo]}</p>
          <h1 className="display slide-in d2">{nome}</h1>
          <p className="profilo-mandato slide-in d3">
            {p.inCarica
              ? <>In carica {IN_RAMO[p.ramo]} dal <span className="cifre">{data(p.dataInizio)}</span>.</>
              : <>Mandato {IN_RAMO[p.ramo]} dal <span className="cifre">{data(p.dataInizio)}</span> al <span className="cifre">{data(p.dataFine)}</span>{p.motivoFine ? <> (motivo nella fonte: «{p.motivoFine}»)</> : null}.</>}
            {p.fonteUri && <> <a className="link nota" href={p.fonteUri} rel="noopener" target="_blank">Scheda nei dati ufficiali ↗</a></>}
          </p>
        </div>
      </header>
      <dl className="profilo-campi profilo-dati">
        <div><dt className="label">Gruppo{p.inCarica ? "" : " (ultimo)"}</dt><dd>{p.gruppo ? <NomeGruppo g={p.gruppo} /> : DATO_NON_DISPONIBILE}</dd></div>
        <div><dt className="label">Partito{p.inCarica ? "" : " (ultimo)"}</dt><dd>{p.partito ? <NomePartito t={p.partito} /> : DATO_NON_DISPONIBILE}</dd></div>
        <div><dt className="label">Circoscrizione</dt><dd>{p.circoscrizione ?? DATO_NON_DISPONIBILE}{p.collegio ? <span className="nota">Collegio {p.collegio}</span> : null}</dd></div>
      </dl>

      <section className="tema-sezione" aria-labelledby="percorso">
        <SectionHead numero="01" titolo="Percorso" id="percorso" sottotitolo="Partiti, gruppi e incarichi nella legislatura, dai dati ufficiali con le loro date." />
        <div className="profilo-colonne profilo-percorso">
          <div>
            <h3 className="membri-titolo">Partiti</h3>
            {p.partiti.length ? (
              <ol className="elenco-punti profilo-tappe">
                {p.partiti.map((t, i) => <li key={i}><NomePartito t={t} /> <span className="nota">voti {periodo(t.dal, t.al)}</span></li>)}
              </ol>
            ) : <p className="nota">{DATO_NON_DISPONIBILE}</p>}
          </div>
          <div>
            <h3 className="membri-titolo">Gruppi</h3>
            {p.gruppi.length ? (
              <ol className="elenco-punti profilo-tappe">
                {p.gruppi.map((g, i) => <li key={i} data-gruppo={g.gruppo.id}><NomeGruppo g={g} /> <span className="nota">{periodo(g.dal, g.al)}</span></li>)}
              </ol>
            ) : <p className="nota">Nessuna adesione a un gruppo nei dati.</p>}
          </div>
          <div>
            <h3 className="membri-titolo">Incarichi</h3>
            {p.incarichi.length + p.incarichiGoverno.length ? (
              <ul className="elenco-punti profilo-tappe">
                {[...p.incarichiGoverno, ...p.incarichi].map((x, i) => <li key={i}>{testoIncarico(x)} <span className="nota">{periodo(x.data_inizio, x.data_fine)}</span></li>)}
              </ul>
            ) : <p className="nota">Nessun incarico nei dati.</p>}
          </div>
        </div>
        <Metodo aggiornato={p.aggiornato_il}>
          <MethodNote
            titolo="Da dove viene il percorso" etichetta="Come leggerlo" ancora={ANCORE.parlamentarePercorso} periodo={periodoDati}
            cosaVedi={<p>Partiti, gruppi e incarichi dai dati ufficiali, con le loro date. Il partito è quello del gruppo o della componente nel giorno di ogni voto.</p>}
          />
        </Metodo>
      </section>

      <section className="tema-sezione" aria-labelledby="presenza">
        <SectionHead numero="02" titolo="Presenza e missioni" id="presenza" sottotitolo={`Presenze, assenze e missioni sulle votazioni ${DEL_RAMO[p.ramo]} durante il mandato.`} />
        {presidenza ? <p className="vuoto piccolo" data-presidenza="true">{nomePresidenza(p.ramo)}</p> : s && s.n_votazioni !== null ? (
          <>
            <div className="profilo-kpi" data-presenza-tre-valori="true">
              <div data-valore="presenza">
                {pct(s.pct_presenza)
                  ? <KpiNumber valore={s.pct_presenza} decimali={1} unita="%" etichetta={ETICHETTE_PRESENZA.presenza} confronto={(
                      <>Presenza mediana {DEL_RAMO[p.ramo]}: <span className="cifre">{percentuale(mediana)}</span>{nPersoneMediana ? <> su {numero(nPersoneMediana)} parlamentari</> : null}</>
                    )} />
                  : sempre
                    ? <Numero valore="In missione" etichetta={ETICHETTE_PRESENZA.presenza}>In missione in tutte le votazioni del mandato.</Numero>
                    : <Vuoto testo={mancante} etichetta={ETICHETTE_PRESENZA.presenza} />}
              </div>
              <div data-valore="presenza-su-tutte">
                {pct(s.pct_presenza_missioni_assenze)
                  ? <KpiNumber valore={s.pct_presenza_missioni_assenze} decimali={1} unita="%" etichetta={ETICHETTE_PRESENZA.suTutte} />
                  : <Vuoto testo={mancante} etichetta={ETICHETTE_PRESENZA.suTutte} />}
              </div>
              <div data-valore="missioni">
                {pct(s.pct_missioni)
                  ? <KpiNumber valore={s.pct_missioni} decimali={1} unita="%" etichetta={ETICHETTE_PRESENZA.missioni} />
                  : <Vuoto testo={mancante} etichetta={ETICHETTE_PRESENZA.missioni} />}
              </div>
            </div>
            <ul className="profilo-conteggi-kpi">
              <li data-conteggio="presenze"><Conteggio v={s.n_presenze} /> presenze su <span className="cifre">{numero(s.n_votazioni !== null && s.n_missioni !== null ? s.n_votazioni - s.n_missioni : null)}</span> votazioni senza missione</li>
              <li data-conteggio="assenze"><Conteggio v={s.n_assenze} /> assenze su <span className="cifre">{numero(s.n_votazioni)}</span> votazioni</li>
              <li data-conteggio="missioni"><Conteggio v={s.n_missioni} /> in missione su <span className="cifre">{numero(s.n_votazioni)}</span> votazioni</li>
            </ul>
            {p.incarichiGoverno.length > 0 && s.n_missioni !== null && s.n_missioni > 0 && (
              <p className="mt-6 max-w-[var(--read)]" data-incarico-governo="true">
                Nei dati ufficiali {DEL_RAMO[p.ramo]} risulta in missione in <span className="cifre">{numero(s.n_missioni)}</span> delle <span className="cifre">{numero(s.n_votazioni)}</span> votazioni del mandato.
                {" "}Nello stesso periodo ricopre {p.incarichiGoverno.length === 1 ? "l’incarico" : "gli incarichi"} di {p.incarichiGoverno.map((x, i) => (
                  <span key={i}>{i > 0 ? "; " : ""}{testoIncarico(x)} ({periodo(x.data_inizio, x.data_fine)})</span>
                ))}.
              </p>
            )}
          </>
        ) : <p className="vuoto piccolo">{mancante}</p>}
        <Metodo aggiornato={p.aggiornato_il}>
          <MethodNote
            titolo="Come contiamo presenze e missioni" ancora={ANCORE.parlamentarePresenza} periodo={periodoDati}
            cosaVedi={<p>Tre valori sulle votazioni del mandato. Sotto il primo, la presenza mediana del ramo, calcolata nello stesso modo.</p>} formula={<><p>Presenza (missioni escluse dal calcolo) = presenze ÷ (votazioni − missioni)</p><p>Presenza su tutte le votazioni = presenze ÷ votazioni</p><p>Votazioni in missione = missioni ÷ votazioni</p></>}
            
          />
        </Metodo>
      </section>

      <section className="tema-sezione" aria-labelledby="attivita">
        <SectionHead numero="03" titolo="Numeri dell’attività" id="attivita" sottotitolo="Voti come il proprio gruppo e progetti di legge presentati nel mandato." />
        <div className="profilo-attivita">
          <div data-valore="allineamento">
            {presidenza
              ? <p className="vuoto piccolo" data-presidenza="true">{nomePresidenza(p.ramo)}</p>
              : pct(s?.pct_allineamento_gruppo)
                ? <KpiNumber valore={s!.pct_allineamento_gruppo} decimali={1} unita="%" etichetta="voti come il proprio gruppo"
                    confronto={<>{numero(s!.n_voti_diversi_gruppo)} voti diversi dal proprio gruppo su {numero(s!.n_votazioni_allineamento)} votazioni</>} />
                : <Vuoto testo={mancante} etichetta="voti come il proprio gruppo" />}
            <Metodo aggiornato={p.aggiornato_il}>
              <MethodNote
                titolo="Come contiamo i voti come il proprio gruppo" ancora={ANCORE.parlamentare} periodo={periodoDati}
                cosaVedi={<p>I voti favorevoli, contrari o astenuti nelle votazioni in cui il gruppo ha una di queste posizioni. Sotto, i voti diversi dal proprio gruppo.</p>} formula={<p>voti come il gruppo ÷ voti confrontabili</p>}
                
              />
            </Metodo>
          </div>
          <section className="profilo-atti" aria-labelledby="atti" data-atti="true">
            <h3 className="membri-titolo" id="atti">Atti presentati</h3>
            <p className="nota mt-1">Progetti di legge di iniziativa parlamentare, ordinari e costituzionali, del ramo del mandato nella XIX legislatura.</p>
            <div className="profilo-atti-kpi">
              <div data-conteggio="atti-primo"><KpiNumber valore={p.atti.primo} etichetta={`${p.atti.primo === 1 ? "progetto di legge" : "progetti di legge"} come primo firmatario`} /></div>
              <div data-conteggio="atti-cofirmatario"><KpiNumber valore={p.atti.cofirmatario} etichetta={`${p.atti.cofirmatario === 1 ? "progetto di legge" : "progetti di legge"} come cofirmatario`} /></div>
            </div>
            <Metodo aggiornato={p.aggiornato_il}>
              <MethodNote
                titolo="Come contiamo gli atti presentati" ancora={ANCORE.parlamentareAtti} periodo={<>XIX legislatura, Camera e Senato</>}
                cosaVedi={<p>I progetti di legge del ramo del mandato in cui è primo firmatario o cofirmatario, con le firme in vigore. Ogni atto conta una volta per ruolo.</p>}
                
              />
            </Metodo>
          </section>
        </div>
      </section>

      <section className="tema-sezione" aria-labelledby="votazioni">
        <SectionHead numero="04" titolo="Votazioni principali" id="votazioni"
          sottotitolo={`Il voto nelle ${numero(p.voti.ids.length)} votazioni principali del mandato e la posizione del gruppo, dalla più recente.`} />
        {p.voti.ids.length ? (
          <VotiPrincipaliProfilo ids={p.voti.ids.join(",")} codici={p.voti.codici} diversi={p.voti.diversi} gruppi={p.gruppiVoti}
            gruppoAttuale={p.gruppo?.gruppo.breve ?? null} testi={p.testi} nome={`${p.nome} ${p.cognome}`}
            temi={p.temi} temiVoti={p.temiVoti} profiliTema={p.profiliTema} sogliaPochiDati={p.sogliaPochiDati} />
        ) : <p className="nota">Nessuna votazione principale con un voto registrato nel mandato.</p>}
        <Metodo aggiornato={p.aggiornato_il}>
          <MethodNote
            titolo="Come leggiamo i voti" etichetta="Come leggerlo" ancora={ANCORE.parlamentareVotazioni} periodo={periodoDati}
            altriLink={[{ ancora: ANCORE.votazioniPrincipaliTutte, testo: "Votazioni principali e tutte le votazioni →" }]}
            cosaVedi={(
              <>
                <p>Per ogni votazione principale: il voto registrato dalla fonte (anche «In missione» e «Assente») e la posizione del gruppo a cui apparteneva in quel giorno, con le regole della Metodologia.</p>
                <p>«Voto diverso dal gruppo» indica un voto favorevole, contrario o astenuto diverso dalla posizione del gruppo; la riga ha anche lo sfondo e il bordo evidenziati.</p>
                <p>Il margine sinistro della riga e, al passaggio del cursore, la sua ombra hanno questi colori:</p>
                <ul className="legenda-ombre" data-legenda-ombre="true">
                  <li><span className="legenda-ombra" data-ombra="favorevole" aria-hidden="true" />Verde: voto favorevole, come la posizione del gruppo.</li>
                  <li><span className="legenda-ombra" data-ombra="contrario" aria-hidden="true" />Rosso: voto contrario, come la posizione del gruppo.</li>
                  <li><span className="legenda-ombra" data-ombra="astenuto" aria-hidden="true" />Giallo scuro, il colore dell’astenuto: astenuto, come la posizione del gruppo.</li>
                  <li><span className="legenda-ombra" data-ombra="diverso" aria-hidden="true" />Ocra: voto diverso dal gruppo.</li>
                  <li><span className="legenda-ombra" data-ombra="neutra" aria-hidden="true" />Nessun margine e ombra nera: gli altri casi (per esempio assenza, missione o voto segreto).</li>
                </ul>
                <p>I bottoni sopra l’elenco, con il numero di votazioni, mostrano solo le votazioni con quel voto; «Tutti» le mostra tutte.</p>
                <p>Il menu dei temi mostra solo le votazioni principali del tema scelto e, sopra l’elenco, il profilo per tema: la quota di voti favorevoli, contrari e astenuti, di presenze senza voto e di assenze sulle votazioni principali del tema e su tutte le votazioni del tema. Con meno di {numero(p.sogliaPochiDati)} votazioni compare «Pochi dati».</p>
              </>
            )}
          />
        </Metodo>
      </section>
    </div>
  );
}
