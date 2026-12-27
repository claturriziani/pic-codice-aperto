import type { Metadata } from "next";
import { metadati } from "@/lib/metadati";
import { SectionHead } from "@/components/ui/SectionHead";
import { PageHead } from "@/components/ui/PageHead";
import { MethodNote } from "@/components/ui/MethodNote";
import { ANCORE } from "@/lib/metodologia";
import { testiStampa } from "@/lib/home";
import { SourceNote } from "@/components/ui/SourceNote";
import { ElencoParlamentari, type RigaParlamentare, type VoceFiltro } from "@/components/data/ElencoParlamentari";
import { leggiGruppo, leggiIndiceParlamentari, leggiParlamentare, leggiPartito } from "@/lib/data";
import { data, sempreInMissione } from "@/lib/format";
import type { Ramo } from "@/types/data";
import { DidascaliaFoto } from "@/components/FotoParlamentare";
import { fotoDi } from "@/lib/foto";

const DESCRIZIONE = "Deputati e senatori della XIX legislatura, in carica e cessati, con gruppo, partito e presenza dai dati ufficiali di Camera e Senato.";
export const metadata: Metadata = metadati("Parlamentari", DESCRIZIONE);

/** Elenco dei parlamentari (T3.2, U4): da parlamentari/index.json, selettore Camera / Senato e filtri per gruppo, partito e mandato. */
export default function Page() {
  const indice = leggiIndiceParlamentari();
  const gruppi = new Map<string, { breve: string; nome: string; ramo: Ramo }>();
  const partiti = new Map<string, string>();
  const righe: RigaParlamentare[] = indice.parlamentari.map((p) => {
    if (p.gruppo_id && !gruppi.has(p.gruppo_id)) { const g = leggiGruppo(p.gruppo_id); gruppi.set(p.gruppo_id, { breve: g.nome_breve ?? g.nome, nome: g.nome, ramo: g.ramo }); }
    if (p.partito_id && !partiti.has(p.partito_id)) { const x = leggiPartito(p.partito_id); partiti.set(p.partito_id, x.nome_breve ?? x.nome); }
    // L'indice non ha i conteggi delle missioni: per chi ha la presenza nulla si legge il file della persona.
    const sempre_in_missione = p.pct_presenza === null && leggiParlamentare(p.id).statistiche.some((s) => s.ramo === "parlamento" && sempreInMissione(s));
    const g = p.gruppo_id ? gruppi.get(p.gruppo_id)! : null;
    return {
      id: p.id, nome: `${p.nome} ${p.cognome}`, cognome: p.cognome, nome_proprio: p.nome, foto: fotoDi(p.id)?.url ?? null, rami: p.rami, in_carica: p.in_carica, data_fine_mandato: p.data_fine_mandato,
      gruppo_id: p.gruppo_id, gruppo: g ? g.breve : null, gruppo_nome: g ? g.nome : null,
      partito_id: p.partito_id, partito: p.partito_id ? partiti.get(p.partito_id)! : null, pct_presenza: p.pct_presenza, motivo: p.motivo, sempre_in_missione,
    };
  });
  const vociGruppi: VoceFiltro[] = [...gruppi].map(([id, g]) => ({ id, nome: g.breve, ramo: g.ramo })).sort((a, b) => a.nome.localeCompare(b.nome, "it"));
  const vociPartiti: VoceFiltro[] = [...partiti].map(([id, nome]) => ({ id, nome })).sort((a, b) => a.nome.localeCompare(b.nome, "it"));
  return (
    <div className="contenitore pb-12">
      <PageHead occhiello="Sezione / Parlamentari" titolo="Parlamentari" stampa={testiStampa()}
        intro="Deputati e senatori della XIX legislatura, in carica e cessati. Ogni nome porta al profilo." />
      <section aria-labelledby="elenco">
        <SectionHead numero="01" titolo="Elenco" id="elenco" />
        <ElencoParlamentari righe={righe} gruppi={vociGruppi} partiti={vociPartiti} />
        <p className="nota didascalia-foto"><DidascaliaFoto rami={["camera", "senato"]} /></p>
        <div className="come-lo-calcoliamo">
          <MethodNote
            titolo="Come leggiamo l’elenco" etichetta="Come leggerlo" ancora={ANCORE.parlamentarePresenza}
            periodo={<>XIX legislatura, dati al <span className="cifre">{data(indice.aggiornato_il)}</span></>}
            cosaVedi={<p>Deputati e senatori della XIX legislatura, in carica e cessati, con l’ultimo gruppo e partito registrati. La presenza è calcolata con le missioni escluse.</p>} formula={<p>presenze ÷ (votazioni del mandato − missioni)</p>}
            
          />
          <SourceNote aggiornatoIl={indice.aggiornato_il} />
        </div>
      </section>
    </div>
  );
}
