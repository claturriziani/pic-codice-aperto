import type { Metadata } from "next";
import { KpiNumber } from "@/components/ui/KpiNumber";
import { MethodNote } from "@/components/ui/MethodNote";
import { SectionHead } from "@/components/ui/SectionHead";
import { SourceNote } from "@/components/ui/SourceNote";
import { PageHead } from "@/components/ui/PageHead";
import { TemaIcon } from "@/components/ui/TemaIcon";
import { metadati } from "@/lib/metadati";
import { VotoInterattivo, type SoggettoClient } from "@/components/votazioni/VotoInterattivo";
import { leggiDatiHome } from "@/lib/home";
import { elencaPagineVotazioni, leggiDatiVotazione, ordineEmiciclo, type SoggettoVoto } from "@/lib/votazioni";
import { CATEGORIA_VOTAZIONE } from "@/lib/etichette";
import { DATO_NON_DISPONIBILE, data, numero, testoEsito } from "@/lib/format";
import { NOME_RAMO_LUNGO } from "@/lib/gruppi";
import { ANCORE, hrefMetodologia } from "@/lib/metodologia";
import { attributiRicerca } from "@/lib/ricerca";

export const dynamicParams = false;
/** Una pagina per ogni votazione principale (793, D-92 (d)); le immunità e le altre votazioni non hanno pagina (D-96 D7). */
export const generateStaticParams = () => elencaPagineVotazioni().map((id) => ({ id }));

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  const v = leggiDatiVotazione(id);
  const nomeRamo = v.ramo === "camera" ? "alla Camera" : "al Senato";
  // seduta e numero della fonte nel titolo: più votazioni dello stesso atto nello stesso giorno hanno titoli diversi (S5-03)
  const numeroFonte = v.seduta !== null && v.numero !== null ? ` · seduta ${v.seduta}, votazione ${v.numero}` : "";
  return metadati(`${v.titolo ?? v.oggetto} · ${data(v.data)}${numeroFonte}`,
    `Votazione${v.seduta !== null && v.numero !== null ? ` n. ${v.numero} della seduta ${v.seduta}` : ""} del ${data(v.data)} ${nomeRamo}: ${testoEsito(v.esito).toLowerCase()}, con i totali, il voto dei parlamentari e dei gruppi dai dati ufficiali.`);
}

/** Solo i campi usati dal componente client (payload più leggero). */
const perClient = ({ sigla: _s, nMembri: _n, ...resto }: SoggettoVoto): SoggettoClient => resto;
/** Prefisso «S. n. - » dei titoli della Camera (D-27): nascosto solo nell'interfaccia, il titolo ufficiale resta per le tecnologie assistive. */
const PREFISSO_S = /^S\.\s*\d+\.\s*-\s*/;

/** Testo con gli indirizzi web resi come collegamenti (note di anomalia dell'export: testo invariato). */
function ConLink({ testo }: { testo: string }) {
  const parti = testo.split(/(https?:\/\/[^\s)]+)/g);
  return <>{parti.map((p, i) => (/^https?:\/\//.test(p)
    ? <a key={i} className="link" href={p.replace(/[.,;]$/, "")} target="_blank" rel="noopener noreferrer">{p.replace(/[.,;]$/, "")} ↗</a>
    : <span key={i}>{p}</span>))}</>;
}

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const v = leggiDatiVotazione(id);
  const home = leggiDatiHome();
  const titolo = v.titolo ?? v.oggetto;
  const titoloVisibile = titolo.replace(PREFISSO_S, "");
  const fiducia = v.tipo === "fiducia";
  const nomeRamo = v.ramo === "camera" ? "Camera" : "Senato";
  const ordine = v.voti ? ordineEmiciclo(v.gruppi, home.partitoDiGruppo, v.voti) : [];
  const t = v.totali;
  const notaVoti = (
    <>
      <MethodNote
        titolo="Come leggiamo i voti della votazione" etichetta="Come leggerlo" ancora={ANCORE.emicicli}
        periodo={<>Votazione del <span className="cifre">{data(v.data)}</span>, {nomeRamo}</>}
        cosaVedi={<><p>Un punto per ogni parlamentare con un voto registrato, nel colore del voto e raggruppato per gruppo. Per ogni gruppo: favorevoli, contrari, astenuti, presenti che non hanno votato, chi presiede la seduta senza voto, assenti e in missione.</p>{v.ramo === "senato" ? <p>Al Senato l’assenza si ricava: un senatore in carica senza alcun voto registrato è assente.</p> : null}</>}
        
      />
      <SourceNote aggiornatoIl={v.aggiornato_il} />
    </>
  );
  return (
    <div className="contenitore pb-12">
      <div data-votazione={v.id} data-titolo-lungo={titoloVisibile.length > 90 || undefined} {...attributiRicerca("votazione", titoloVisibile, v.ramo, data(v.data))}>
        <PageHead
          occhiello={<>Votazioni · {NOME_RAMO_LUNGO[v.ramo]}{v.categoria && CATEGORIA_VOTAZIONE[v.categoria] ? <> · {CATEGORIA_VOTAZIONE[v.categoria]}</> : null}</>}
          titolo={titoloVisibile !== titolo ? <><span aria-hidden="true">{titoloVisibile}</span><span className="sr-solo">{titolo}</span></> : titolo}
          intro={(
            <>
              {fiducia && <p className="mb-3"><span className="etichetta-fiducia" data-fiducia="true">Fiducia</span></p>}
              {/* testo breve (oggetto_breve); l'oggetto ufficiale intero sotto, in nota */}
              <p className="votazione-breve">{v.oggettoBreve}</p>
              {v.oggettoBreve !== v.oggetto && <p className="nota mt-2 votazione-oggetto"><span className="sr-solo">Oggetto ufficiale: </span>{v.oggetto}</p>}
            </>
          )}
          controlli={(
            <div className="votazione-testa-dati">
              <p className="votazione-quando">
                <span className="cifre">{data(v.data)}</span><span aria-hidden="true"> · </span>
                <span>{nomeRamo}</span><span aria-hidden="true"> · </span>
                <span>Seduta <span className="cifre">{v.seduta ?? DATO_NON_DISPONIBILE}</span>{v.numero !== null && <>, votazione n. <span className="cifre">{v.numero}</span></>}</span>
                {" "}<strong className="riga-vot-esito" data-esito={v.esito ?? ""}>{testoEsito(v.esito)}</strong>
              </p>
              {v.provvedimento?.scheda && (
                <div className="mt-4 met-testo" data-scheda="true">
                  <p><strong>{v.provvedimento.scheda.titolo_chiaro}</strong></p>
                  <p>{v.provvedimento.scheda.cosa_prevede}</p>
                  {v.provvedimento.scheda.contesto && <p>{v.provvedimento.scheda.contesto}</p>}
                </div>
              )}
              <div className="mt-3 votazione-link">
                <p className="votazione-tema">
                  {v.provvedimento?.tema
                    ? <><TemaIcon tema={v.provvedimento.tema.id} size={28} /><span>Tema: <a className="link" href={`/temi/${v.provvedimento.tema.id}/`}>{v.provvedimento.tema.nome}</a></span><span aria-hidden="true"> · </span></>
                    : v.provvedimento ? <><span>Provvedimento senza tema.</span><span aria-hidden="true"> · </span></> : null}
                  <a className="link" href={v.fonteUri} target="_blank" rel="noopener noreferrer">Fonte ↗<span className="sr-solo"> (si apre in una nuova scheda)</span></a>
                  {v.link.map((l) => <span key={l.href}><span aria-hidden="true"> · </span><a className="link" href={l.href} target="_blank" rel="noopener noreferrer">{l.etichetta} ↗<span className="sr-solo"> (si apre in una nuova scheda)</span></a></span>)}
                </p>
                {v.altroRamo.length > 0 && (
                  <p className="nota mt-2" data-navetta="true">Stesso provvedimento {v.ramo === "camera" ? "al Senato" : "alla Camera"}: {v.altroRamo.map((x, i) => (
                    <span key={x.id}>{i > 0 ? " · " : ""}<a className="link" href={x.href}>{x.titolo}, <span className="cifre">{data(x.data)}</span></a></span>
                  ))}</p>
                )}
              </div>
              {fiducia && (
                <div className="mt-3">
                  <MethodNote
                    titolo="Questione di fiducia" etichetta="Cos’è una questione di fiducia" ancora={ANCORE.fiducia}
                    cosaVedi={<p>La votazione sulla fiducia posta dal Governo, anche su un articolo o su un emendamento: è un voto sul Governo oltre che sul testo.</p>}
                  />
                </div>
              )}
            </div>
          )}
        />
      </div>

      <section className="tema-sezione" aria-labelledby="numeri">
        <SectionHead numero="01" titolo="I numeri" id="numeri" sottotitolo="Totali pubblicati dalla fonte per questa votazione." />
        <div className="votazione-numeri" data-totali="true">
          <KpiNumber valore={t.favorevoli} etichetta="favorevoli" />
          <KpiNumber valore={t.contrari} etichetta="contrari" />
          <KpiNumber valore={t.astenuti} etichetta="astenuti" />
          <KpiNumber valore={t.presenti} etichetta="presenti" />
          <KpiNumber valore={t.votanti} etichetta="votanti" />
        </div>
        {v.openpolis && (
          <p className="nota mt-4" data-openpolis="true">
            Fonte: Openpolis, dato assente nei dati ufficiali {v.ramo === "camera" ? "della Camera" : "del Senato"}. <a className="link" href={hrefMetodologia(ANCORE.fonti)}>Le fonti →</a>
          </p>
        )}
        {v.notaAnomalia && <p className="nota mt-2 nota-anomalia" data-nota-anomalia="true"><ConLink testo={v.notaAnomalia} /></p>}
        <div className="come-lo-calcoliamo">
          <MethodNote
            titolo="Da dove vengono i totali" etichetta="Come leggerlo" ancora={ANCORE.votazione}
            periodo={<>Votazione del <span className="cifre">{data(v.data)}</span>, {nomeRamo}</>}
            cosaVedi={<p>Favorevoli, contrari, astenuti, presenti e votanti come li pubblica la fonte ufficiale per questa votazione.</p>}
          />
          <SourceNote aggiornatoIl={v.aggiornato_il} />
        </div>
      </section>

      {v.votoSegreto || !v.voti ? (
        <section className="tema-sezione" aria-labelledby="voti">
          <SectionHead numero="02" titolo="Come hanno votato" id="voti" />
          <p className="vuoto piccolo" data-voto-segreto="true">{v.testoVotoSegreto ?? DATO_NON_DISPONIBILE}</p>
          <div className="come-lo-calcoliamo">{notaVoti}</div>
        </section>
      ) : (
        <>
          <VotoInterattivo ramo={v.ramo} gruppi={v.gruppi.map(perClient)} voti={v.voti} ordine={ordine} sezioni={{
            testa02: <SectionHead numero="02" titolo="Come hanno votato" id="voti"
              sottotitolo="Un punto per ogni parlamentare con un voto registrato: il colore indica il voto, non il gruppo. Scegli un gruppo sotto l’emiciclo o nelle barre per vedere i suoi conteggi e i suoi parlamentari con il voto." />,
            nota02: (
              <>
                <noscript>
                  <p className="nota mt-4">L’elenco dei parlamentari con il loro voto si apre con JavaScript attivo; i voti individuali sono anche nella fonte (collegamento «Fonte ↗» in alto).</p>
                </noscript>
                <div className="come-lo-calcoliamo">{notaVoti}</div>
              </>
            ),
            testa03: <SectionHead numero="03" titolo="Per gruppo" id="per-gruppo"
              sottotitolo="I voti dei parlamentari di ogni gruppo: favorevoli, astenuti, contrari, presenti che non hanno votato, assenti e in missione." />,
            nota03: <div className="come-lo-calcoliamo">{notaVoti}</div>,
          }} />
        </>
      )}
    </div>
  );
}
