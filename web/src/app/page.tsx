import { ChiSiede } from "@/components/home/ChiSiede";
import { SezioneKpi, SezioneTemi, SezioneUltime } from "@/components/home/SezioniHome";
import { HomeTitle } from "@/components/ui/HomeTitle";
import { Reveal } from "@/components/ui/Reveal";
import { SectionHead } from "@/components/ui/SectionHead";
import { MethodNote } from "@/components/ui/MethodNote";
import { SourceNote } from "@/components/ui/SourceNote";
import { NavLink } from "@/components/Controlli";
import { leggiDatiHome } from "@/lib/home";
import { data, numero } from "@/lib/format";
import { ANCORE, hrefMetodologia } from "@/lib/metodologia";
import { PUNTI_CARDINE } from "@/content/faq";
import { datiSito, JsonLd } from "@/components/DatiStrutturati";

const NOME_RAMO = { camera: "Camera dei deputati", senato: "Senato della Repubblica" } as const;

/**
 * Home (D-92 (b); v3.1 §1.3, A2, D-139): apertura con texture e riga dei dati (senza bottoni, scelta della redazione del 16/11) · 01 La legislatura in numeri (con il controllo di ramo, D-96 D12) · 02 Chi siede in
 * Parlamento · 03 I temi · 04 Ultime votazioni · 05 La metodologia in breve (domande frequenti tolte il 18/11/2026, doc 18 J4).
 */
export default function Page() {
  const d = leggiDatiHome();
  return (
    <div className="contenitore">
      <JsonLd dati={datiSito()} />
      <section className="hero-home" aria-labelledby="titolo-home">
        {/* texture del quotidiano (§6): solo decorazione, nascosta alle tecnologie assistive; il testo delle colonne sono
            titoli e oggetti ufficiali delle ultime votazioni principali dell'export (nessun testo inventato) */}
        <div className="ghost-photo" aria-hidden="true" />
        <div className="ghost-print" aria-hidden="true">
          {[0, 1, 2].flatMap((k) => d.ultime.map((v) => <p key={`${k}-${v.id}`}>{v.titolo ? `${v.titolo}. ` : ""}{v.oggetto}</p>))}
        </div>
        {/* nessun bottone nell'apertura: scelta della redazione del 16/11/2026 (A2), anche se il §1.3 li elenca */}
        <HomeTitle />
        <p className="home-legislatura hero-dati slide-in d4">
          Dati aggiornati al <span className="cifre">{data(d.aggiornato_il)}</span>
          {" "}· ultima votazione: Camera <span className="cifre">{data(d.ultimo_dato.camera)}</span>, Senato <span className="cifre">{data(d.ultimo_dato.senato)}</span>
        </p>
      </section>

      <section className="home-sezione"><SezioneKpi kpi={d.kpi} aggiornato_il={d.aggiornato_il} ultimo_dato={d.ultimo_dato} /></section>

      <section className="home-sezione">
        <SectionHead numero="02" titolo="Chi siede in Parlamento" id="composizione"
          sottotitolo="Un punto per seggio. Passando sui seggi il gruppo prende il suo colore e ne compaiono nome e seggi; un clic su un seggio o nella legenda seleziona il gruppo. Sul bottone scuro della legenda un nuovo clic apre la pagina del gruppo." />
        <Reveal>
          <ChiSiede oggi={d.emicicliOggi} aggiornatoIl={d.aggiornato_il} partitoDiGruppo={d.partitoDiGruppo} />
        </Reveal>
        <div className="mt-6 flex flex-wrap items-baseline gap-x-6 gap-y-2">
          <MethodNote
            titolo="Come contiamo i seggi" etichetta="Come leggerlo" ancora={ANCORE.homeComposizione}
            periodo={<>XIX legislatura: gruppi al <span className="cifre">{data(d.emicicliOggi[0]?.alla_data)}</span></>}
            cosaVedi={<p>Un punto per seggio, nel colore del gruppo di chi lo occupa alla data dei dati. Un seggio vacante è un seggio elettivo senza un parlamentare in carica. Al Senato contano anche i senatori a vita e di diritto.</p>}
          />
          <SourceNote aggiornatoIl={d.aggiornato_il}>
            {d.composizione.map(({ composizione: c }) => `${NOME_RAMO[c.ramo]}: ${numero(c.in_carica)} in carica`).join(" · ")}
          </SourceNote>
        </div>
      </section>

      <section className="home-sezione">
        <SezioneTemi temi={d.temi} aggiornato_il={d.aggiornato_il} ultimo_dato={d.ultimo_dato} />
      </section>

      <section className="home-sezione">
        <SezioneUltime ultime={d.ultime} aggiornato_il={d.aggiornato_il} ultimo_dato={d.ultimo_dato} />
      </section>

      <section className="home-sezione">
        <SectionHead numero="05" titolo="La metodologia in breve" id="metodologia-in-breve"
          sottotitolo="Le regole che seguiamo, in breve." />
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

        <p className="mt-6"><NavLink className="link" href="/cos-e-pic/">Cos’è PIC →</NavLink></p>
      </section>
    </div>
  );
}
