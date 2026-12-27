"use client";
// «Chi siede in Parlamento» (D-92 (b)): emicicli di Camera e Senato con i gruppi alla data dei dati (home.json →
// composizione, B6). Solo «Gruppi oggi», sempre selezionato e non cliccabile: la vista «Gruppi dopo le elezioni 2022» è
// stata tolta (D-145, richiesta della redazione del 17/11/2026; i dati restano nell'export). La selezione di un gruppo è
// condivisa tra i due emicicli e le legende (SelezioneEmiciclo).
import type { EmicicloVista } from "@/lib/home";
import { Hemicycle } from "../data/Hemicycle";
import { SelezioneEmiciclo } from "../data/SelezioneEmiciclo";
import { Angolari } from "../ui/Angolari";
import { data } from "@/lib/format";

const NOME_RAMO = { camera: "Camera dei deputati", senato: "Senato della Repubblica" } as const;

export function ChiSiede({ oggi, aggiornatoIl, partitoDiGruppo }: {
  oggi: EmicicloVista[];
  aggiornatoIl: string;
  partitoDiGruppo: Record<string, string | null>;
}) {
  return (
    <>
      {/* etichetta con l'aspetto del bottone selezionato (D-119), non interattiva */}
      <div className="segmentato" data-chi-siede-vista="oggi">
        <span className="seg-fisso"><Angolari />Gruppi oggi</span>
      </div>
      <p className="nota chi-siede-data">Aggiornato al <span className="cifre">{data(aggiornatoIl)}</span></p>
      <SelezioneEmiciclo>
        <div className="mt-6 grid gap-12 md:grid-cols-2" data-composizione="oggi">
          {oggi.map((e) => (
            <Hemicycle
              key={e.ramo} titolo={NOME_RAMO[e.ramo]}
              composizione={{ ramo: e.ramo, alla_data: e.alla_data, in_carica: e.in_carica, gruppi: e.gruppi }}
              seggiTotali={e.seggiTotali} senzaGruppo={e.senzaGruppo} vacantiDal={e.vacanti_dal} partitoDiGruppo={partitoDiGruppo}
            />
          ))}
        </div>
      </SelezioneEmiciclo>
    </>
  );
}
