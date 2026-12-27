import type { Metadata } from "next";
import { RigaMembroPartito } from "@/components/partiti/RigaMembroPartito";
import { DidascaliaFoto } from "@/components/FotoParlamentare";
import { PASSO_GRUPPO, VotazioniGruppo } from "@/components/gruppi/VotazioniGruppo";
import { MethodNote } from "@/components/ui/MethodNote";
import { SectionHead } from "@/components/ui/SectionHead";
import { SezioniRamo } from "@/components/ui/SezioniRamo";
import { SourceNote } from "@/components/ui/SourceNote";
import { PageHead } from "@/components/ui/PageHead";
import { Counter } from "@/components/ui/Counter";
import { KpiNumber } from "@/components/ui/KpiNumber";
import { metadati } from "@/lib/metadati";
import { elencaPartiti, leggiMeta, leggiPartito } from "@/lib/data";
import { DATO_NON_DISPONIBILE, data, numero } from "@/lib/format";
import { ANCORE } from "@/lib/metodologia";
import { identitaPartito } from "@/lib/partiti";
import { leggiDatiPartito, RAMI_PAGINA, righePosizioni, temiOrdinati } from "@/lib/partitiPagine";
import type { Ramo } from "@/types/data";
import { attributiRicerca } from "@/lib/ricerca";

export const dynamicParams = false;
export const generateStaticParams = () => elencaPartiti().map((id) => ({ id }));

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  const p = leggiPartito(id);
  const nome = p.nome;
  return metadati(nome, `${nome} nella XIX legislatura: gruppi parlamentari collegati, parlamentari e posizioni nelle votazioni principali dai dati ufficiali di Camera e Senato.`);
}

const NOME_RAMO = { camera: "Camera dei deputati", senato: "Senato della Repubblica" } as const;
const IN_RAMO = { camera: "alla Camera", senato: "al Senato" } as const;

/**
 * Pagina del partito in versione ridotta (U4, D-96 D1; A2 v3.1 §9.1): testata (nome breve, coalizione 2022, nome ufficiale,
 * sigla, posizione rispetto al governo), 01 Gruppi parlamentari per ramo con i seggi, 02 Parlamentari per ramo (selettore
 * Camera / Senato, ?ramo=), 03 Come ha votato: posizione del partito e barra dei voti dei membri (componente del gruppo). Niente affinità né heatmap (D-92 (h)).
 */
export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const p = leggiDatiPartito(id);
  const pagina = leggiPartito(id);
  const meta = leggiMeta();
  const { colore } = identitaPartito(id);
  const inizio = p.gruppi.map((g) => g.dal).filter((d): d is string => d !== null).sort()[0] ?? null;
  const principali = righePosizioni(pagina.posizioni_principali, id);
  const sezioni = Object.fromEntries(RAMI_PAGINA.map((r) => {
    const del = p.membri.filter((m) => m.ramo === r);
    const att = del.filter((m) => m.attuale), prec = del.filter((m) => !m.attuale);
    return [r, (
      <section key={r} className="tema-sezione" aria-labelledby={`parlamentari-${r}`}>
        <h3 className="membri-titolo" id={`parlamentari-${r}`}>{NOME_RAMO[r]}</h3>
        <div className="membri-blocco" data-blocco="attuali">
          <h4 className="membri-titolo">Con il partito nell’ultima votazione <span className="nota cifre">({numero(att.length)})</span></h4>
          <p className="nota">Ultima votazione {IN_RAMO[r]} nei dati: {data(p.ultimoDato[r])}.</p>
          {att.length ? <ul className="membri-elenco">{att.map((m) => <RigaMembroPartito key={m.id} m={m} />)}</ul> : <p className="nota mt-2">Nessuno.</p>}
        </div>
        <div className="membri-blocco" data-blocco="precedenti">
          <h4 className="membri-titolo">In precedenza <span className="nota cifre">({numero(prec.length)})</span></h4>
          {prec.length ? <ul className="membri-elenco">{prec.map((m) => <RigaMembroPartito key={m.id} m={m} />)}</ul> : <p className="nota mt-2">Nessuno.</p>}
        </div>
      </section>
    )];
  })) as Record<Ramo, React.ReactNode>;
  return (
    <div className="contenitore pb-12" data-partito={id}>
      <div {...attributiRicerca("partito", p.nome)}>
        <PageHead occhiello="Partito"
          titolo={<span className="partito-titolo">{/* il colore del partito sta sempre accanto al nome (regola 8) */}<span aria-hidden="true" className="partito-pallino" style={{ background: colore }} />{p.nome}</span>}
          intro={(
            <>
              {/* nessuna sigla del partito (scelta della redazione del 17/11, D-149): il titolo è il nome intero */}
              {/* periodi di maggioranza e opposizione tolti dalla testata (richiesta della redazione del 17/11): resta solo la data
                  del primo gruppo o della prima componente del Misto associati al partito nei dati ufficiali */}
              <p className="nota mt-3" data-inizio-partito={inizio ?? ""}>
                Primo gruppo o componente nei dati ufficiali: <span className="cifre">{inizio ? data(inizio) : DATO_NON_DISPONIBILE}</span>
              </p>
            </>
          )} />
      </div>

      <section className="tema-sezione" aria-labelledby="gruppi">
        <SectionHead numero="01" titolo="Gruppi parlamentari" id="gruppi" sottotitolo="I gruppi parlamentari e le componenti del gruppo Misto associati al partito, per ramo, con le date; a destra i seggi di oggi dei gruppi associati per intero." />
        <div className="gruppo-numeri">
          {RAMI_PAGINA.map((r) => (
            <KpiNumber key={r} valore={p.attuali[r]} etichetta={`parlamentari ${IN_RAMO[r]}`} confronto="con il partito nell’ultima votazione" />
          ))}
        </div>
        {RAMI_PAGINA.map((r) => {
          const del = p.gruppi.filter((g) => g.ramo === r);
          return (
            <div key={r} className="mt-10" data-ramo-gruppi={r}>
              <h3 className="membri-titolo">{NOME_RAMO[r]}</h3>
              {del.length ? (
                <ul className="elenco-gruppi mt-3">
                  {del.map((g, i) => (
                    <li key={i} data-gruppo={g.id}>
                      <div className="voce-gruppo voce-gruppo-partito" data-con-collegamento={g.href ? "true" : "false"}>
                        <h4 className="voce-gruppo-nome">{g.href ? <a className="voce-gruppo-link" href={g.href}>{g.breve}</a> : g.breve}{g.componente ? <span className="nota"> · componente {g.componente}</span> : null}</h4>
                        <p className="voce-gruppo-seggi">
                          {g.seggi !== null
                            ? <><Counter valore={g.seggi} className="voce-gruppo-numero" /><span className="nota"> seggi</span></>
                            : g.al === null ? <span className="nota" data-seggi-mancanti="true">Seggi della componente: {DATO_NON_DISPONIBILE}</span> : null}
                        </p>
                        <p className="nota voce-gruppo-esteso">dal <span className="cifre">{data(g.dal)}</span>{g.al ? <> al <span className="cifre">{data(g.al)}</span></> : null}</p>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : <p className="nota mt-2">Nessun gruppo o componente associato al partito {IN_RAMO[r]} nei dati.</p>}
            </div>
          );
        })}
        <div className="come-lo-calcoliamo">
          <MethodNote
            titolo="Come colleghiamo gruppi e partito" etichetta="Come leggerlo" ancora={ANCORE.partito}
            periodo={<>Dati al <span className="cifre">{data(p.aggiornato_il)}</span></>}
            cosaVedi={<p>I gruppi e le componenti del Misto associati al partito, con le date. I seggi sono quelli di oggi dei gruppi associati per intero.</p>}
          />
          <SourceNote aggiornatoIl={p.aggiornato_il} />
        </div>
      </section>

      <section className="tema-sezione" aria-labelledby="parlamentari">
        <SectionHead numero="02" titolo="Parlamentari" id="parlamentari"
          sottotitolo={`${numero(p.membri.length)} parlamentari che hanno votato con il partito nella legislatura, in ordine alfabetico per cognome e nome.`} />
        <SezioniRamo nome="partito" sezioni={sezioni} />
        <p className="nota didascalia-foto"><DidascaliaFoto rami={["camera", "senato"]} /></p>
        <div className="come-lo-calcoliamo">
          <MethodNote
            titolo="Come associamo i parlamentari al partito" etichetta="Come leggerlo" ancora={ANCORE.partito}
            periodo={<>XIX legislatura, fino al <span className="cifre">{data(p.ultimoDato.camera && p.ultimoDato.senato ? (p.ultimoDato.camera > p.ultimoDato.senato ? p.ultimoDato.camera : p.ultimoDato.senato) : null)}</span></>}
            cosaVedi={<p>Chi ha votato con il partito nella legislatura, con la prima data; prima chi ha il partito nell’ultima votazione del ramo, poi chi lo ha avuto in precedenza.</p>}
            
          />
          <SourceNote aggiornatoIl={p.aggiornato_il} />
        </div>
      </section>

      <section className="tema-sezione" aria-labelledby="votazioni">
        <SectionHead numero="03" titolo="Come ha votato" id="votazioni" sottotitolo="Le votazioni principali di Camera e Senato con la posizione del partito e la barra dei voti dei suoi parlamentari, dalla più recente." />
        <VotazioniGruppo
          passo={PASSO_GRUPPO} gruppoId={id} ramo="camera" oggi={meta.aggiornato_il} oggiNome={p.nome} denominazioni={[]} temi={temiOrdinati()}
          principali={principali} nTutte={0} nTutteTema={{}} filePosizioni={null} openpolis={meta.votazioni_openpolis.map((v) => v.votazione_id)}
          delSoggetto="del partito"
        />
        <div className="come-lo-calcoliamo">
          <MethodNote
            titolo="Come calcoliamo la posizione del partito" ancora={ANCORE.temaPosizioni}
            cosaVedi={<p>La scelta della maggioranza dei parlamentari presenti del partito, con le regole e le soglie dei gruppi. Sotto, la barra con i loro voti.</p>}
            
          />
          <SourceNote aggiornatoIl={p.aggiornato_il} />
        </div>
      </section>
    </div>
  );
}
