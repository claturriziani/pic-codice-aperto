import type { Metadata } from "next";
import { Hemicycle } from "@/components/data/Hemicycle";
import { SelezioneEmiciclo } from "@/components/data/SelezioneEmiciclo";
import { PASSO_GRUPPO, VotazioniGruppo } from "@/components/gruppi/VotazioniGruppo";
import { PageHead } from "@/components/ui/PageHead";
import { metadati } from "@/lib/metadati";
import { KpiNumber } from "@/components/ui/KpiNumber";
import { MethodNote } from "@/components/ui/MethodNote";
import { SectionHead } from "@/components/ui/SectionHead";
import { SourceNote } from "@/components/ui/SourceNote";
import { elencaGruppi, leggiGruppo, leggiMeta } from "@/lib/data";
import { chiaveDi } from "@/lib/emiciclo";
import { denominazioneAl, leggiDatiGruppo, NOME_RAMO_LUNGO, type Membro } from "@/lib/gruppi";
import { leggiDatiHome, testiStampa } from "@/lib/home";
import { stessoNome } from "@/lib/nomi";
import { DidascaliaFoto, FotoParlamentare } from "@/components/FotoParlamentare";
import { fotoDi } from "@/lib/foto";
import { DATO_NON_DISPONIBILE, data, numero } from "@/lib/format";
import { ANCORE } from "@/lib/metodologia";
import { leggiElencoPartiti } from "@/lib/partitiPagine";
import { attributiRicerca } from "@/lib/ricerca";

export const dynamicParams = false;
export const generateStaticParams = () => elencaGruppi().map((id) => ({ id }));

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  const g = leggiGruppo(id);
  const nome = g.nome_breve ?? g.nome;
  // il ramo nel titolo: gruppi con lo stesso nome alla Camera e al Senato hanno titoli diversi (S5-03)
  return metadati(`${nome} · ${g.ramo === "camera" ? "Camera" : "Senato"}`, `${nome}, gruppo parlamentare ${g.ramo === "camera" ? "della Camera" : "del Senato"} nella XIX legislatura: seggi, posizioni nelle votazioni e parlamentari dai dati ufficiali.`);
}

/** «Entrato/Entrata», «Uscito/Uscita» dal genere della fonte; senza genere la forma senza accordo. */
const accordo = (genere: string | null, m: string, f: string, neutro: string) => (genere === "M" ? m : genere === "F" ? f : neutro);

function NomeAltro({ g }: { g: NonNullable<Membro["provenienza"]> }) {
  const nome = g.href ? <a className="link" href={g.href}>{g.breve}</a> : <>{g.breve}</>;
  return g.nomeAllaData ? <>{nome} (alla data: «{g.nomeAllaData}»)</> : nome;
}

function RigaMembro({ m }: { m: Membro }) {
  const nome = `${m.nome} ${m.cognome}`;
  return (
    <li className="membro" data-blocco={m.blocco} data-persona={m.id}>
      <FotoParlamentare nome={m.nome} cognome={m.cognome} url={fotoDi(m.id)?.url ?? null} classeIniziali="membro-iniziali" classeFoto="membro-foto" lazy />
      <span className="membro-testo">
        <span className="membro-nome">{m.href ? <a className="link" href={m.href}>{nome}</a> : nome}</span>
        {m.blocco === "entrato_dopo" && (
          <span className="membro-nota">
            {accordo(m.genere, "Entrato", "Entrata", "Ingresso")} il <span className="cifre">{data(m.ingresso)}</span>
            {m.provenienza && <> · da <NomeAltro g={m.provenienza} /></>}
          </span>
        )}
        {m.blocco === "uscito" && (
          <span className="membro-nota" data-uscita={m.uscita ?? ""}>
            {m.mandatoCessato
              ? <>Mandato cessato il <span className="cifre">{data(m.mandatoCessato)}</span></>
              : <>{accordo(m.genere, "Uscito", "Uscita", "Uscita dal gruppo")} il <span className="cifre">{data(m.uscita)}</span>
                {m.destinazione && <> · poi in <NomeAltro g={m.destinazione} /></>}</>}
          </span>
        )}
      </span>
    </li>
  );
}

/**
 * Pagina del gruppo (U2b; A2 v3.1 §9.1): testata (nome, ramo, nome ufficiale, sigla, partiti associati, date), 01 Numeri
 * chiave (seggi oggi e alla costituzione, emiciclo del ramo con il gruppo evidenziato), 02 Come ha votato (posizione del
 * gruppo e barra dei voti dei membri; principali, tutte su richiesta, ?tema=), 03 Parlamentari in tre blocchi (D-100). I nomi dei parlamentari diventano collegamenti quando i profili esistono (B7).
 */
export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const g = leggiDatiGruppo(id);
  const home = leggiDatiHome();
  const meta = leggiMeta();
  const emiciclo = home.emicicliOggi.find((e) => e.ramo === g.ramo)!;
  const blocchi = {
    dall_inizio: g.membri.filter((m) => m.blocco === "dall_inizio"),
    entrato_dopo: g.membri.filter((m) => m.blocco === "entrato_dopo"),
    uscito: g.membri.filter((m) => m.blocco === "uscito"),
  };
  const oggiNome = denominazioneAl(g.denominazioni, g.seggi_alla_data, g.seggi_alla_data)?.nome ?? g.nome;
  const ultimo = g.ultimo_dato[g.ramo];
  const nomiPrecedenti = g.denominazioni.filter((x) => x.nome !== oggiNome);
  // Partiti associati al gruppo o a una sua componente (partiti/<id>.json → gruppi), con collegamento alla pagina (D-117).
  const partiti = leggiElencoPartiti().flatMap((pt) => pt.gruppi.filter((x) => x.id === id).map((x) => ({ ...x, partito: pt })))
    .sort((a, b) => (a.componente ?? "").localeCompare(b.componente ?? "", "it") || a.partito.breve.localeCompare(b.partito.breve, "it"));
  return (
    <div className="contenitore pb-12">
      <div {...attributiRicerca("gruppo", g.breve, g.ramo)}>
        <PageHead occhiello={<>Gruppo · {NOME_RAMO_LUNGO[g.ramo]}</>} titolo={g.breve} stampa={testiStampa()}
          intro={(
            <>
              <p className="gruppo-esteso">{stessoNome(g.breve, g.nome) ? null : <>{g.nome} · </>}Sigla {g.sigla ?? DATO_NON_DISPONIBILE}</p>
              <p className="nota mt-3">Inizio del gruppo nei dati ufficiali: <span className="cifre">{data(g.data_inizio)}</span></p>
              {partiti.length > 0 && (
                <p className="nota mt-4" data-partiti-gruppo={partiti.length}>
                  {partiti.length === 1 && !partiti[0].componente ? "Partito associato al gruppo" : "Partiti associati al gruppo"}: {partiti.map((x, i) => (
                    <span key={`${x.partito.id}-${i}`}>{i > 0 ? "; " : ""}{x.partito.href ? <a className="link" href={x.partito.href}>{x.partito.breve}</a> : x.partito.breve}{x.componente ? <> (componente {x.componente})</> : null}{x.dal && x.al ? <> dal <span className="cifre">{data(x.dal)}</span> al <span className="cifre">{data(x.al)}</span></> : null}</span>
                  ))}.
                </p>
              )}
              {nomiPrecedenti.length > 0 && (
                <p className="nota mt-4" data-nomi-precedenti={nomiPrecedenti.length}>
                  Nomi precedenti: {nomiPrecedenti.map((x, i) => (
                    <span key={i}>{i > 0 ? "; " : ""}«{x.nome}»{x.data_inizio ? <> dal <span className="cifre">{data(x.data_inizio)}</span></> : null}{x.data_fine ? <> al <span className="cifre">{data(x.data_fine)}</span></> : null}</span>
                  ))}.
                </p>
              )}
            </>
          )} />
      </div>

      <section className="tema-sezione" aria-labelledby="numeri">
        <SectionHead numero="01" titolo="Numeri chiave" id="numeri"
          sottotitolo={`I seggi del gruppo ${g.ramo === "camera" ? "alla Camera" : "al Senato"}, oggi e dopo la costituzione dei gruppi; nell’emiciclo il gruppo è già evidenziato, gli altri si scelgono nella legenda.`} />
        <div className="gruppo-numeri">
          <KpiNumber valore={g.seggi} etichetta="Seggi oggi" confronto={<>al <span className="cifre">{data(g.seggi_alla_data)}</span></>} />
          <KpiNumber valore={g.seggi_costituzione} etichetta={g.costituito_dopo ? "seggi all’inizio del gruppo" : "seggi dopo la costituzione dei gruppi"} confronto={<>al <span className="cifre">{data(g.seggi_costituzione_alla_data)}</span></>} />
        </div>
        <div className="mt-10" id="seggi">
          <SelezioneEmiciclo iniziale={chiaveDi(g.id, home.partitoDiGruppo[g.id])}>
            <div className="max-w-[640px]">
              <Hemicycle
                titolo={NOME_RAMO_LUNGO[g.ramo]}
                composizione={{ ramo: emiciclo.ramo, alla_data: emiciclo.alla_data, in_carica: emiciclo.in_carica, gruppi: emiciclo.gruppi }}
                seggiTotali={emiciclo.seggiTotali} senzaGruppo={emiciclo.senzaGruppo} vacantiDal={emiciclo.vacanti_dal} partitoDiGruppo={home.partitoDiGruppo}
              />
            </div>
          </SelezioneEmiciclo>
        </div>
        <div className="come-lo-calcoliamo">
          <MethodNote
            titolo="Come contiamo i seggi del gruppo" ancora={ANCORE.homeComposizione}
            periodo={<>Seggi al <span className="cifre">{data(g.seggi_alla_data)}</span></>}
            cosaVedi={<p>Seggi oggi e seggi dopo la costituzione dei gruppi (27/10/2022) o alla nascita del gruppo, dalle adesioni ufficiali. Nell’emiciclo il colore indica il gruppo.</p>}
          />
          <SourceNote aggiornatoIl={g.aggiornato_il} />
        </div>
      </section>

      <section className="tema-sezione" aria-labelledby="votazioni">
        <SectionHead numero="02" titolo="Come ha votato" id="votazioni"
          sottotitolo="Le votazioni con la posizione del gruppo, dalla più recente: le principali, con la barra dei voti dei suoi parlamentari, e a richiesta tutte." />
        <VotazioniGruppo
          passo={PASSO_GRUPPO} gruppoId={g.id} ramo={g.ramo} oggi={g.seggi_alla_data} oggiNome={oggiNome} oggiBreve={g.breve} denominazioni={g.denominazioni} temi={g.temi}
          principali={g.principali} nTutte={g.nTutte} nTutteTema={g.nTutteTema} filePosizioni={g.filePosizioni}
          openpolis={meta.votazioni_openpolis.map((v) => v.votazione_id)}
        />
        <div className="come-lo-calcoliamo">
          <MethodNote
            titolo="Come calcoliamo la posizione del gruppo" ancora={ANCORE.temaPosizioni}
            periodo={<>XIX legislatura, fino al <span className="cifre">{data(ultimo)}</span></>}
            altriLink={[{ ancora: ANCORE.votazioniPrincipaliTutte, testo: "Votazioni principali e tutte le votazioni →" }]}
            cosaVedi={<p>Per ogni votazione, la scelta della maggioranza dei presenti del gruppo, oppure «Diviso», «Presenti, non hanno votato» o «Assente». Sotto ogni votazione principale, la barra con i voti dei suoi parlamentari.</p>}
            
          />
          <SourceNote aggiornatoIl={g.aggiornato_il} />
        </div>
      </section>

      <section className="tema-sezione" aria-labelledby="parlamentari">
        <SectionHead numero="03" titolo="Parlamentari" id="parlamentari"
          sottotitolo={`${numero(g.membri.length)} parlamentari passati dal gruppo nella legislatura, in tre elenchi in ordine alfabetico per cognome e nome.`} />
        <div className="membri-blocco" data-blocco="dall_inizio">
          <h3 className="membri-titolo">Nel gruppo dall’inizio <span className="nota cifre">({numero(blocchi.dall_inizio.length)})</span></h3>
          <p className="nota">In carica nel gruppo dal {data(g.seggi_costituzione_alla_data)} o da prima, senza interruzioni.</p>
          {blocchi.dall_inizio.length ? <ul className="membri-elenco">{blocchi.dall_inizio.map((m) => <RigaMembro key={m.id} m={m} />)}</ul> : <p className="nota mt-2">Nessuno.</p>}
        </div>
        <div className="membri-blocco" data-blocco="entrato_dopo">
          <h3 className="membri-titolo">Entrati dopo <span className="nota cifre">({numero(blocchi.entrato_dopo.length)})</span></h3>
          <p className="nota">In carica nel gruppo, entrati dopo il {data(g.seggi_costituzione_alla_data)}: data di ingresso e, se c’è nei dati, il gruppo da cui arrivano.</p>
          {blocchi.entrato_dopo.length ? <ul className="membri-elenco">{blocchi.entrato_dopo.map((m) => <RigaMembro key={m.id} m={m} />)}</ul> : <p className="nota mt-2">Nessuno.</p>}
        </div>
        <div className="membri-blocco" data-blocco="uscito">
          <h3 className="membri-titolo">Usciti <span className="nota cifre">({numero(blocchi.uscito.length)})</span></h3>
          <p className="nota">Non più nel gruppo alla data dei dati: data di uscita e il gruppo a cui hanno aderito dopo, oppure la fine del mandato.</p>
          {blocchi.uscito.length ? <ul className="membri-elenco">{blocchi.uscito.map((m) => <RigaMembro key={m.id} m={m} />)}</ul> : <p className="nota mt-2">Nessuno.</p>}
        </div>
        <p className="nota didascalia-foto"><DidascaliaFoto rami={[g.ramo]} /></p>
        <div className="come-lo-calcoliamo">
          <MethodNote
            titolo="Come dividiamo i parlamentari del gruppo" etichetta="Come leggerlo" ancora={ANCORE.gruppoMembri}
            periodo={<>XIX legislatura, fino al <span className="cifre">{data(g.seggi_alla_data)}</span></>}
            cosaVedi={<p>Tre elenchi dalle adesioni ufficiali: nel gruppo dall’inizio, entrati dopo, usciti, con le date e, quando la fonte lo permette, il gruppo di provenienza o di destinazione.</p>}
            
          />
          <SourceNote aggiornatoIl={g.aggiornato_il} />
        </div>
      </section>
    </div>
  );
}
