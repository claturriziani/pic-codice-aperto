import type { Metadata } from "next";
import { ElencoTemi } from "@/components/temi/CardTemi";
import { ControlloRamo } from "@/components/Controlli";
import { PageHead } from "@/components/ui/PageHead";
import { leggiMeta } from "@/lib/data";
import { leggiCarteTemi } from "@/lib/temi";
import { numero } from "@/lib/format";
import { metadati } from "@/lib/metadati";
import { testiStampa } from "@/lib/home";

export const metadata: Metadata = metadati("Temi",
  "Le votazioni della XIX legislatura divise per tema: per ognuno le votazioni, le votazioni principali e i provvedimenti, con le posizioni di partiti e gruppi.");

/** Indice dei temi (T3.3; A2 v3.1 §9.1): testata con il controllo di ramo (D-96, D12) e una riga per ogni tema dell'export. */
export default function Page() {
  const temi = leggiCarteTemi();
  const m = leggiMeta();
  return (
    <div className="contenitore pb-12">
      <PageHead occhiello="Sezione / Temi" titolo="I temi" stampa={testiStampa()}
        intro={`Le votazioni con un tema, divise in ${numero(temi.length)} temi. Per ogni tema: le votazioni, le votazioni principali e i provvedimenti con almeno una votazione principale. Ogni tema porta alle sue votazioni principali.`}
        controlli={<div data-controllo-ramo="temi"><ControlloRamo /></div>} />
      <ElencoTemi temi={temi} aggiornato_il={m.aggiornato_il} ultimo_dato={m.ultimo_dato} titoloLista="Elenco dei temi" />
    </div>
  );
}
