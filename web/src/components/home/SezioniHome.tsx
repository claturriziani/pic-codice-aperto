"use client";
// Sezioni della home che cambiano con il controllo di ramo (?ramo=), che sta nella sezione «La legislatura in numeri»
// (D-96, D12) e vale anche per i numeri delle card dei temi. Nell'HTML statico c'è la vista predefinita (Parlamento):
// i valori sono nel markup anche senza JavaScript.
import type { DatiHome } from "@/lib/home";
import { ControlloRamo } from "../Controlli";
import { GrigliaTemi } from "../temi/CardTemi";
import { RigaVotazione } from "../votazioni/RigaVotazione";
import { KpiNumber } from "../ui/KpiNumber";
import { MethodNote } from "../ui/MethodNote";
import { SectionHead } from "../ui/SectionHead";
import { SourceNote } from "../ui/SourceNote";
import { conVista, ultimaVotazione, type Vista } from "../vista";
import { data, numero } from "@/lib/format";
import { IN_VISTA, MOTIVO, NOME_VISTA } from "@/lib/etichette";
import { ANCORE } from "@/lib/metodologia";

/** «alla Camera», «al Senato» per le righe di dettaglio della vista di un ramo (D-114). */
const IN_RAMO = { camera: "alla Camera", senato: "al Senato", parlamento: "" } as const;
const plurale = (n: number, uno: string, molti: string) => `${numero(n)} ${n === 1 ? uno : molti}`;

/* ---------- 01 / La legislatura in numeri ---------- */

type DatiKpi = Pick<DatiHome, "kpi" | "aggiornato_il" | "ultimo_dato">;

function KpiInterna({ kpi, aggiornato_il, ultimo_dato, ramo }: DatiKpi & Vista) {
  const k = kpi[ramo];
  const parl = ramo === "parlamento";
  const Maiusc = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);
  const et = (chiave: string) => {
    const e = k.etichette[chiave];
    if (!e) throw new Error(`home.json: etichetta KPI mancante per ${chiave}`);
    return e;
  };
  return (
    <>
      <SectionHead numero="01" titolo="La legislatura in numeri" id="numeri" sottotitolo={`XIX legislatura, ${NOME_VISTA[ramo]}${parl ? " (Camera e Senato insieme)" : ""}.`} />
      {/* controllo di ramo della home (D-96, D12): cambia questi numeri e quelli delle card dei temi */}
      <div className="mb-8" data-controllo-ramo="home"><ControlloRamo /></div>
      <div className="griglia-kpi" data-vista={ramo}>
        {/* vista Parlamento senza righe di dettaglio per ramo: il dettaglio compare scegliendo Camera o Senato (D-114) */}
        <KpiNumber valore={k.n_votazioni_aula} etichetta={et("n_votazioni_aula")} />
        <KpiNumber valore={k.n_leggi} etichetta={et("n_leggi")} confronto={parl ? "ogni legge contata una volta" : "passate anche dall’altro ramo: i numeri dei due rami non si sommano"} />
        <KpiNumber valore={k.n_leggi_conversione} etichetta={et("n_leggi_conversione")} confronto="tra le leggi approvate" />
        <KpiNumber valore={k.n_fiducie} etichetta={et("n_fiducie")} />
        <KpiNumber
          valore={k.presenza_mediana} motivo={k.motivo ? MOTIVO[k.motivo] : null} decimali={1} unita="%" etichetta={et("presenza_mediana")}
          confronto={`su ${plurale(k.n_persone_presenza, "parlamentare", "parlamentari")}${parl ? "" : ` ${IN_RAMO[ramo]}`}`}
        />
      </div>
      <div className="mt-8 flex flex-wrap items-baseline gap-x-6 gap-y-2">
        <MethodNote
          titolo="Come calcoliamo questi numeri" ancora={ANCORE.homeNumeri}
          periodo={<>XIX legislatura, fino al <span className="cifre">{data(ultimaVotazione(ultimo_dato, ramo))}</span></>}
          cosaVedi={(
            <ul>
              <li><strong>{Maiusc(et("n_votazioni_aula"))}:</strong> le votazioni elettroniche in aula, senza verifiche del numero legale e controprove.</li>
              <li><strong>{Maiusc(et("n_leggi"))}:</strong> quelle con un numero ufficiale, contate una volta; nella vista di un ramo, quelle con un atto in quel ramo.</li>
              {/* fatto verificato sul DB il 09/11/2026 (D-116): la legge 175/2022 è solo tra gli atti del Senato (S.311) */}
              {ramo === "camera" && <li data-nota-c5="true">La legge 175/2022 (atto C.5) è solo nei dati del Senato.</li>}
              <li><strong>{Maiusc(et("n_leggi_conversione"))}:</strong> le leggi di conversione di un decreto-legge.</li>
              <li><strong>Questioni di fiducia:</strong> le votazioni sulla fiducia posta dal Governo.</li>
              <li><strong>{Maiusc(et("presenza_mediana"))}:</strong> la presenza di chi sta a metà, con le missioni escluse dal calcolo.</li>
            </ul>
          )}
        />
        <SourceNote aggiornatoIl={aggiornato_il} />
      </div>
    </>
  );
}

export const SezioneKpi = conVista<DatiKpi>(KpiInterna);

/* ---------- 03 / I temi (card come collegamento, D-101) ---------- */

type DatiTemi = Pick<DatiHome, "temi" | "aggiornato_il" | "ultimo_dato">;

function TemiInterna({ temi, aggiornato_il, ultimo_dato, ramo }: DatiTemi & Vista) {
  return (
    <>
      <SectionHead numero="03" titolo="I temi" id="temi" sottotitolo={`Per ogni tema: le votazioni, le votazioni principali e i provvedimenti con almeno una votazione principale, ${IN_VISTA[ramo]}. Ogni card porta alle votazioni principali del tema.`} />
      {/* il menu «Temi» porta qui (/#temi, D-114); l'indice /temi resta raggiungibile da «Tutti i temi →» */}
      <GrigliaTemi temi={temi} aggiornato_il={aggiornato_il} ultimo_dato={ultimo_dato} titoloLista="I temi" conTuttiITemi />
    </>
  );
}

export const SezioneTemi = conVista<DatiTemi>(TemiInterna);

/* ---------- 04 / Ultime votazioni ---------- */

type DatiUltime = Pick<DatiHome, "ultime" | "aggiornato_il" | "ultimo_dato">;

/** Le 4 votazioni principali più recenti (home.json → ultime_principali), nel formato unico (D-92 (c), D-156). */
export function SezioneUltime({ ultime, aggiornato_il, ultimo_dato }: DatiUltime) {
  return (
    <>
      <SectionHead numero="04" titolo="Ultime votazioni" id="ultime"
        sottotitolo={`Le ${plurale(ultime.length, "votazione principale", "votazioni principali")} più recenti di Camera e Senato.`} />
      <ol className="elenco-vot" data-ultime={ultime.length}>
        {ultime.map((v) => <li key={v.id}><RigaVotazione v={v} variante="elenco" /></li>)}
      </ol>
      <div className="mt-4 flex flex-wrap items-baseline gap-x-6 gap-y-2">
        <MethodNote
          titolo="Come scegliamo le ultime votazioni" etichetta="Come leggerlo" ancora={ANCORE.homeUltime}
          periodo={<>XIX legislatura, fino al <span className="cifre">{data(ultimaVotazione(ultimo_dato, "parlamento"))}</span></>}
          cosaVedi={<p>Le quattro votazioni principali più recenti di Camera e Senato. Sotto il titolo, l’oggetto ufficiale accorciato: passandoci sopra compare intero. «Fonte ↗» apre la votazione sul sito ufficiale.</p>}
          
        />
        <SourceNote aggiornatoIl={aggiornato_il} />
      </div>
    </>
  );
}
