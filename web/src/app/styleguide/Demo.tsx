"use client";
// Parti interattive della /styleguide. Tutti i dati sono finti (esempio.ts) e marcati come esempio.
import { useState } from "react";
import { Hemicycle } from "@/components/data/Hemicycle";
import { LegendaPosizioni, PositionBar } from "@/components/data/PositionBar";
import { SelezioneEmiciclo } from "@/components/data/SelezioneEmiciclo";
import { CoalitionChip, PartyChip } from "@/components/ui/Chips";
import { DataTable, type Colonna } from "@/components/ui/DataTable";
import { Dialog } from "@/components/ui/Dialog";
import { Drawer } from "@/components/ui/Drawer";
import { FilterPills } from "@/components/ui/FilterPills";
import { MethodNote } from "@/components/ui/MethodNote";
import { Seg, SegmentedControl } from "@/components/ui/SegmentedControl";
import { Angolari, TestoSelezione } from "@/components/ui/Angolari";
import { ControlloSoggetti } from "@/components/Controlli";
import { Tooltip } from "@/components/ui/Tooltip";
import { VISTE_RAMO, type VistaRamo } from "@/lib/ramo";
import {
  CAMERA_ESEMPIO, PARTITO_DI_GRUPPO_ESEMPIO, POSIZIONI_ESEMPIO, QUOTE_ESEMPIO, RIGHE_TABELLA_ESEMPIO, SEGGI_CAMERA_ESEMPIO, SEGGI_SENATO_ESEMPIO, SENATO_ESEMPIO,
} from "./esempio";

export function Esempio({ children }: { children?: React.ReactNode }) {
  return <span className="esempio-badge">Esempio · dati finti{children}</span>;
}

export function DemoEmicicli() {
  return (
    <SelezioneEmiciclo>
      <div className="grid gap-10 md:grid-cols-2">
        <Hemicycle titolo="Camera (esempio)" composizione={CAMERA_ESEMPIO} seggiTotali={SEGGI_CAMERA_ESEMPIO} partitoDiGruppo={PARTITO_DI_GRUPPO_ESEMPIO} />
        <Hemicycle titolo="Senato (esempio)" composizione={SENATO_ESEMPIO} seggiTotali={SEGGI_SENATO_ESEMPIO} partitoDiGruppo={PARTITO_DI_GRUPPO_ESEMPIO} />
      </div>
    </SelezioneEmiciclo>
  );
}

export function DemoPosizioni() {
  return (
    <div className="grid gap-6">
      <LegendaPosizioni />
      {POSIZIONI_ESEMPIO.map((p) => <PositionBar key={p.nome} nome={p.nome} conteggi={p.conteggi} />)}
      <PositionBar nome={QUOTE_ESEMPIO.nome} nomeCompleto={QUOTE_ESEMPIO.nomeCompleto} valori={QUOTE_ESEMPIO.quote} tipo="quote" nota={`su ${QUOTE_ESEMPIO.n} votazioni principali del tema`} />
      <PositionBar nome="Gruppo D" conteggi={null} motivo="Esempio: nessuna posizione calcolata per questo gruppo." />
    </div>
  );
}

export function DemoControlli() {
  const [ramo, setRamo] = useState<VistaRamo>("parlamento");
  const [filtri, setFiltri] = useState<string[]>(["tutti"]);
  const [multi, setMulti] = useState<string[]>(["a"]);
  return (
    <div className="grid gap-6">
      <div>
        <p className="nota mb-2">Controllo di ramo (locale nella home e nelle pagine dei temi; agisce su <code>?ramo=</code>)</p>
        <SegmentedControl etichetta="Parlamento / Camera / Senato" voci={VISTE_RAMO} valore={ramo} onCambia={setRamo} />
      </div>
      <div>
        <p className="nota mb-2">Controllo locale «Partiti / Gruppi» delle posizioni del tema (agisce su <code>?soggetti=</code>; «Gruppi» solo con Camera o Senato, D-102)</p>
        <ControlloSoggetti />
      </div>
      <div data-stati-selezione="true">
        <p className="nota mb-2">Stati dei bottoni di selezione (D-119): normale, passaggio del mouse, focus da tastiera (angolari leggeri e contorno), selezionato (scuro in sovrimpressione, grassetto, angolari pieni), disabilitato. Passaggio e focus sono simulati con <code>data-demo</code>.</p>
        <div role="group" aria-label="Stati dei bottoni di selezione" className="flex flex-wrap gap-3">
          <button type="button" className="pillola" aria-pressed={false}><Angolari /><TestoSelezione testo="Normale" /></button>
          <button type="button" className="pillola" aria-pressed={false} data-demo="passaggio"><Angolari /><TestoSelezione testo="Passaggio" /></button>
          <button type="button" className="pillola" aria-pressed={false} data-demo="focus"><Angolari /><TestoSelezione testo="Focus" /></button>
          <button type="button" className="pillola" aria-pressed={true}><Angolari /><TestoSelezione testo="Selezionato" /></button>
          <button type="button" className="pillola" aria-pressed={false} disabled><Angolari /><TestoSelezione testo="Disabilitato" /></button>
        </div>
        <ul className="emiciclo-legenda mt-4" aria-label="Bottoni di legenda di esempio">
          <li><button type="button" className="legenda-voce" aria-pressed={false}><Angolari /><span className="legenda-spunta" aria-hidden="true">✓</span><TestoSelezione className="legenda-nome" testo="Gruppo con un nome molto lungo di esempio" /><TestoSelezione className="cifre" testo="118" /></button></li>
          <li><button type="button" className="legenda-voce" aria-pressed={true}><Angolari /><span className="legenda-spunta" aria-hidden="true">✓</span><TestoSelezione className="legenda-nome" testo="Gruppo B" /><TestoSelezione className="cifre" testo="64" /></button></li>
        </ul>
      </div>
      <div>
        <p className="nota mb-2">Bottoni filtro, scelta singola</p>
        <FilterPills etichetta="Filtro di esempio" voci={[{ id: "tutti", etichetta: "Tutti" }, { id: "camera", etichetta: "Camera" }, { id: "senato", etichetta: "Senato" }]} attive={filtri} onCambia={setFiltri} />
      </div>
      <div>
        <p className="nota mb-2">Bottoni filtro, scelta multipla</p>
        <FilterPills multipla etichetta="Filtro multiplo di esempio" voci={[{ id: "a", etichetta: "Tema A" }, { id: "b", etichetta: "Tema B" }, { id: "c", etichetta: "Tema C" }]} attive={multi} onCambia={setMulti} />
      </div>
    </div>
  );
}

type Riga = (typeof RIGHE_TABELLA_ESEMPIO)[number];
const COLONNE: Colonna<Riga>[] = [
  { id: "gruppo", intestazione: "Gruppo", valore: (r) => r.gruppo, cella: (r) => (r.partito ? <PartyChip partitoId={r.partito} sigla={r.sigla} nome={r.gruppo} /> : <span>{r.gruppo}</span>) },
  { id: "seggi", intestazione: "Seggi", valore: (r) => r.seggi, numerica: true },
  { id: "valore", intestazione: "Valore di esempio (%)", valore: (r) => r.valore, numerica: true, decimali: 1 },
];
export function DemoTabella() {
  return <DataTable colonne={COLONNE} righe={RIGHE_TABELLA_ESEMPIO} chiave={(r) => r.id} didascalia="Tabella di esempio (dati finti): ordinabile e con ricerca" />;
}

export function DemoChip() {
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
      <PartyChip partitoId="fdi" sigla="A" nome="Gruppo A (esempio)" />
      <PartyChip partitoId="pd" sigla="B" nome="Gruppo B (esempio)" />
      <PartyChip partitoId="azione-iv" sigla="D" nome="Gruppo D (esempio, colore di azione-iv)" />
      <PartyChip partitoId="altri" sigla="Altri" nome="Colore comune «altri» (esempio)" />
      <CoalitionChip coalizioneId="cdx_2022" sigla="Coalizione 1" nome="Coalizione 1 (esempio)" />
      <CoalitionChip coalizioneId="nuovi" sigla="Nuovi" nome="Formazioni nate dopo il 2022 (colore con tratteggio)" />
      <CoalitionChip coalizioneId="maggioranza" sigla="Maggioranza" nome="Maggioranza (pieno, senza colore)" />
      <CoalitionChip coalizioneId="opposizione" sigla="Opposizione" nome="Opposizione (contorno, senza colore)" />
    </div>
  );
}

export function DemoOverlay() {
  return (
    <div className="flex flex-wrap items-center gap-6">
      <Tooltip contenuto="Testo di esempio del tooltip. Fonte: da indicare."><button type="button" className="pillola">Passa qui o usa il focus</button></Tooltip>
      <MethodNote
        titolo="Esempio: come calcoliamo questi numeri" ancora="home-numeri" periodo="Esempio: XIX legislatura, fino alla data dell’ultima votazione"
        cosaVedi={<p>Testo di esempio del blocco «Cosa vedi». Nelle pagine vere descrive il numero in linguaggio semplice.</p>}
        formula={<p>Testo di esempio del blocco «Come leggerlo», presente solo dove serve a leggere bene il dato.</p>}
      />
      <Dialog titolo="Finestra di esempio" sottotitolo="Esempio" trigger={<button type="button" className="pillola">Apri una finestra</button>}>
        <p className="piccolo text-gray-1">Finestra modale: Esc, clic fuori o il pulsante la chiudono; il focus resta dentro e torna al pulsante.</p>
      </Dialog>
      <Drawer titolo="Dettaglio di esempio" trigger={<button type="button" className="pillola">Apri un drawer</button>}>
        <p className="piccolo text-gray-1">Pannello da destra con sfondo sfocato. Si chiude con Esc, clic fuori o il pulsante.</p>
      </Drawer>
    </div>
  );
}

/** Seg del design system v3.1 (§1.2): stesso componente dei controlli di ramo. */
export function DemoSeg() {
  const [v, setV] = useState<"a" | "b" | "c">("a");
  return <Seg etichetta="Selettore di esempio" voci={[{ id: "a", etichetta: "Voce A" }, { id: "b", etichetta: "Voce B" }, { id: "c", etichetta: "Voce C" }]} valore={v} onCambia={setV} />;
}
