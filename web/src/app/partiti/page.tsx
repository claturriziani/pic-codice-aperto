import type { Metadata } from "next";
import { MethodNote } from "@/components/ui/MethodNote";
import { PageHead } from "@/components/ui/PageHead";
import { SectionHead } from "@/components/ui/SectionHead";
import { SourceNote } from "@/components/ui/SourceNote";
import { Counter } from "@/components/ui/Counter";
import { leggiMeta } from "@/lib/data";
import { data } from "@/lib/format";
import { metadati } from "@/lib/metadati";
import { ANCORE } from "@/lib/metodologia";
import { identitaPartito } from "@/lib/partiti";
import { leggiElencoPartiti } from "@/lib/partitiPagine";

export const metadata: Metadata = metadati("Partiti",
  "I partiti associati ai gruppi parlamentari e alle componenti del gruppo Misto nella XIX legislatura, con i loro parlamentari e le posizioni nelle votazioni.");

/** Elenco dei partiti (U4, D-96 D1; A2 v3.1 §9.1): fuori dal menu, si raggiunge dai gruppi e dai profili. Righe come /gruppi:
 * pallino del colore del partito (sempre con il nome accanto, regola 8), nome intero serif, parlamentari in nota, raggruppamento 2022 a destra; ordine alfabetico del nome. */
export default function Page() {
  // nome intero del partito come titolo della riga, in ordine alfabetico del nome (scelta della redazione del 17/11, D-147)
  const partiti = [...leggiElencoPartiti()].sort((a, b) => a.nome.localeCompare(b.nome, "it", { sensitivity: "base" }));
  const m = leggiMeta();
  return (
    <div className="contenitore pb-12">
      <PageHead occhiello="Sezione / Partiti" titolo="Partiti"
        intro="I partiti associati ai gruppi parlamentari e alle componenti del gruppo Misto nella XIX legislatura, in ordine alfabetico. Ogni partito ha una pagina con i suoi parlamentari e le sue posizioni nelle votazioni principali." />
      <section aria-labelledby="elenco-partiti">
        <SectionHead numero="01" titolo="Elenco" id="elenco-partiti" sottotitolo={`${partiti.length} partiti, in ordine alfabetico del nome.`} />
        <ul className="elenco-gruppi">
          {partiti.map((p) => (
            <li key={p.id} data-partito={p.id}>
              <div className="voce-gruppo voce-partito" data-con-collegamento={p.href ? "true" : "false"}>
                <span className="voce-gruppo-pallino" style={{ background: identitaPartito(p.id).colore }} aria-hidden="true" />
                <h3 className="voce-gruppo-nome">{p.href ? <a className="voce-gruppo-link" href={p.href}>{p.nome}</a> : p.nome}</h3>
                <p className="nota voce-gruppo-esteso">
                  {/* nessuna sigla del partito (scelta della redazione del 17/11, D-149) */}Camera <Counter valore={p.attuali.camera} /> · Senato <Counter valore={p.attuali.senato} /> parlamentari nell’ultima votazione
                </p>
              </div>
            </li>
          ))}
        </ul>
        <div className="come-lo-calcoliamo">
          <MethodNote
            titolo="Come associamo i parlamentari ai partiti" etichetta="Come leggerlo" ancora={ANCORE.partito}
            periodo={<>Dati al <span className="cifre">{data(m.aggiornato_il)}</span></>}
            cosaVedi={<p>Il partito è quello del gruppo o della componente del Misto nel giorno di ogni voto. I numeri contano chi ha il partito nell’ultima votazione di ciascun ramo.</p>}
            
          />
          <SourceNote aggiornatoIl={m.aggiornato_il} />
        </div>
      </section>
    </div>
  );
}
