import type { Metadata } from "next";
import { MethodNote } from "@/components/ui/MethodNote";
import { PageHead } from "@/components/ui/PageHead";
import { SourceNote } from "@/components/ui/SourceNote";
import { leggiMeta } from "@/lib/data";
import { leggiElencoGruppi } from "@/lib/gruppi";
import { leggiDatiHome, testiStampa } from "@/lib/home";
import { identitaGruppo } from "@/lib/partiti";
import { data } from "@/lib/format";
import { metadati } from "@/lib/metadati";
import { ElencoGruppiRamo } from "@/components/gruppi/ElencoGruppiRamo";
import { ANCORE } from "@/lib/metodologia";

export const metadata: Metadata = metadati("Gruppi",
  "I gruppi parlamentari della XIX legislatura alla Camera e al Senato, con i seggi di oggi, i parlamentari e le posizioni nelle votazioni.");

/** Elenco dei gruppi parlamentari (U2b, D-96 D3; A2 v3.1): testata, selettore Camera / Senato e una lista alla volta (D-114,
 * ?ramo=, Camera di default); per ogni gruppo pallino del colore del partito associato (con il nome accanto, regola 8),
 * nome breve, nome ufficiale, sigla, seggi oggi. */
export default function Page() {
  const elenco = leggiElencoGruppi();
  const m = leggiMeta();
  const { partitoDiGruppo } = leggiDatiHome();
  const colori = Object.fromEntries([...elenco.camera, ...elenco.senato].map((g) => [g.id, identitaGruppo(g.sigla, partitoDiGruppo[g.id]).colore]));
  return (
    <div className="contenitore pb-12">
      <PageHead occhiello="Sezione / Gruppi" titolo="Gruppi" stampa={testiStampa()}
        intro="I gruppi parlamentari della XIX legislatura alla Camera e al Senato, con i seggi alla data di oggi. Ogni gruppo ha una pagina con i suoi parlamentari e le sue posizioni nelle votazioni." />
      <ElencoGruppiRamo elenco={elenco} colori={colori} />
      <div className="come-lo-calcoliamo">
        <MethodNote
          titolo="Come contiamo i seggi dei gruppi" etichetta="Come leggerlo" ancora={ANCORE.homeComposizione}
          periodo={<>Gruppi alla data dei dati, <span className="cifre">{data(m.aggiornato_il)}</span></>}
          cosaVedi={<p>I seggi di oggi: i parlamentari in carica iscritti a ogni gruppo, dalle adesioni ufficiali. Il nome breve è della redazione; accanto, il nome ufficiale e la sigla.</p>}
          
        />
        <SourceNote aggiornatoIl={m.aggiornato_il} />
      </div>
    </div>
  );
}
