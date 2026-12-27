"use client";
import Link from "next/link";
import { Angolari, TestoSelezione } from "@/components/ui/Angolari";
import { useMemo, useRef } from "react";
import type { Composizione } from "@/types/data";
import { hrefGruppo as hrefGruppoPredefinito } from "@/lib/rotte";
import { adattaTesto, chiaveDi, disponiSeggi } from "@/lib/emiciclo";
import { stessoNome } from "@/lib/nomi";
import { identitaGruppo, ordinePartito } from "@/lib/partiti";
import { data, numero } from "@/lib/format";
import { SelezioneEmiciclo, useSelezione } from "./SelezioneEmiciclo";

/** Gruppo con i seggi; `nome_breve` è il nome breve leggibile (D-97 (5)), il nome completo resta per title e tecnologie assistive. */
type GruppoSeggi = Composizione["gruppi"][number] & { nome_breve?: string | null };
type DatiComposizione = { ramo: Composizione["ramo"]; gruppi: GruppoSeggi[] } & Partial<Pick<Composizione, "alla_data" | "in_carica">>;

interface Blocco {
  chiave: string;
  gruppoIds: string[];
  nome: string;
  breve: string;
  sigla: string | null;
  seggi: number;
  colore: string;
  coloreProprio: boolean;
}

const NOME_RAMO = { camera: "Camera", senato: "Senato" } as const;

/**
 * Emiciclo: ogni punto è un seggio. Comunica la composizione, mai posizioni di voto (addendum v2 §7).
 * Base neutra; al passaggio del cursore o al focus della legenda il gruppo prende il proprio colore e mostra nome breve
 * e seggi. Il clic su un seggio o sulla voce di legenda seleziona il gruppo e mostra «Pagina del gruppo →» quando la
 * pagina esiste (B7, U2b); con il mouse un nuovo clic annulla la selezione (§7); con tocco e tastiera la seconda
 * attivazione apre la pagina (§13.1). La legenda è fatta di bottoni (nome breve e seggi) che si evidenziano anche quando il
 * gruppo è acceso dall'emiciclo; il nome nell'etichetta e «Pagina del gruppo →» sono i collegamenti alla pagina (D-114).
 * Il numero di seggi e di vacanti viene dai dati (`seggiTotali` e `composizione`), mai dal codice.
 * La disposizione è illustrativa: non è la pianta dell'aula.
 * Senza `SelezioneEmiciclo` attorno ha una selezione propria; con il provider la selezione è condivisa tra più emicicli.
 */
export function Hemicycle(props: HemicycleProps) {
  const esterna = useSelezione();
  if (esterna) return <EmiciclioInterno {...props} />;
  return <SelezioneEmiciclo><EmiciclioInterno {...props} /></SelezioneEmiciclo>;
}

export interface HemicycleProps {
  composizione: DatiComposizione;
  /** Seggi totali del ramo, dai dati (Camera: 400; Senato: elettivi più a vita e di diritto in carica). */
  seggiTotali: number;
  /** gruppo_id → partito_id (lib/partiti.ts), dai dati. Un gruppo senza partito non ha corrispondente nell'altro ramo. */
  partitoDiGruppo: Record<string, string | null | undefined>;
  /** Data dalla quale i seggi vacanti sono tali (dai dati). Senza vacanti non si mostra. */
  vacantiDal?: string | null;
  /** Pagina del gruppo: null finché non esiste (B7, lib/rotte.ts); senza pagina il clic fissa la selezione e basta. */
  hrefGruppo?: (gruppoId: string) => string | null;
  /** Parlamentari in carica senza gruppo alla data (periodi documentati di D-35): seggi pieni e neutri, dichiarati nel testo. */
  senzaGruppo?: number;
  titolo?: string;
}

/** Nome breve leggibile del gruppo; senza, la sigla, poi il nome (B9). */
const breveDi = (g: GruppoSeggi) => g.nome_breve ?? g.sigla ?? g.nome;

function EmiciclioInterno({ composizione, seggiTotali, partitoDiGruppo, vacantiDal, titolo, senzaGruppo = 0, hrefGruppo = hrefGruppoPredefinito }: HemicycleProps) {
  const sel = useSelezione()!;
  const ramo = NOME_RAMO[composizione.ramo];
  // tipo dell'ultimo puntatore: con il mouse il clic su un seggio segue il collegamento; con tocco e tastiera la prima
  // attivazione seleziona e mostra «Pagina del gruppo →», la seconda lo segue (addendum v2 §13)
  const ultimoPuntatore = useRef<string>("mouse");

  const blocchi = useMemo<Blocco[]>(() => {
    const perChiave = new Map<string, Blocco>();
    for (const g of composizione.gruppi) {
      const partito = partitoDiGruppo[g.gruppo_id];
      const chiave = chiaveDi(g.gruppo_id, partito);
      const id = identitaGruppo(g.sigla, partito);
      const b = perChiave.get(chiave);
      if (b) { b.gruppoIds.push(g.gruppo_id); b.seggi += g.seggi; b.nome += ` · ${g.nome}`; b.breve += ` · ${breveDi(g)}`; }
      else perChiave.set(chiave, { chiave, gruppoIds: [g.gruppo_id], nome: g.nome, breve: breveDi(g), sigla: g.sigla, seggi: g.seggi, colore: id.colore, coloreProprio: id.coloreProprio });
    }
    return [...perChiave.values()].sort((a, b) => {
      const pa = a.chiave.startsWith("partito:") ? ordinePartito(a.chiave.slice(8)) : 99;
      const pb = b.chiave.startsWith("partito:") ? ordinePartito(b.chiave.slice(8)) : 99;
      return pa - pb || b.seggi - a.seggi;
    });
  }, [composizione.gruppi, partitoDiGruppo]);

  const occupati = blocchi.reduce((s, b) => s + b.seggi, 0);
  const vacanti = seggiTotali - occupati - senzaGruppo;
  const disposizione = useMemo(() => disponiSeggi(seggiTotali), [seggiTotali]);
  if (vacanti < 0) throw new Error(`[Hemicycle] seggi totali (${seggiTotali}) inferiori ai seggi attribuiti ai gruppi (${occupati}) più quelli senza gruppo (${senzaGruppo}) nel ${ramo}`);

  // un seggio per punto: i gruppi in ordine, poi i seggi senza gruppo, poi i vacanti (illustrativo)
  const SENZA = "__senza_gruppo__";
  const assegnazione = useMemo(() => {
    const chiavi: (string | null)[] = [];
    for (const b of blocchi) for (let i = 0; i < b.seggi; i++) chiavi.push(b.chiave);
    for (let i = 0; i < senzaGruppo; i++) chiavi.push(SENZA);
    for (let i = 0; i < vacanti; i++) chiavi.push(null);
    return chiavi;
  }, [blocchi, vacanti, senzaGruppo]);
  const hrefDi = (b: Blocco) => (b.gruppoIds.length === 1 ? hrefGruppo(b.gruppoIds[0]) : null);
  const vai = (href: string) => { window.location.assign(href); };
  /** Clic, tocco o tastiera su un seggio o su una voce di legenda: seleziona; con tocco e tastiera la seconda volta apre. */
  const attiva_ = (b: Blocco) => {
    const href = hrefDi(b);
    if (href && sel.fissata === b.chiave && ultimoPuntatore.current !== "mouse") { vai(href); return; }
    sel.alterna(b.chiave);
  };
  /**
   * Voce della legenda (A2, richiesta della redazione del 16/11/2026): il primo clic seleziona il gruppo e scurisce il bottone;
   * sul bottone scuro un nuovo clic (mouse, tocco o tastiera) apre la pagina del gruppo. «Togli la selezione» la annulla.
   */
  const attivaVoce = (b: Blocco) => {
    const href = hrefDi(b);
    if (href && sel.fissata === b.chiave) { vai(href); return; }
    sel.alterna(b.chiave);
  };

  const attiva = sel.attiva;
  const bloccoAttivo = attiva ? blocchi.find((b) => b.chiave === attiva) ?? null : null;
  const senzaCorrispondente = attiva !== null && !bloccoAttivo;
  const { centro, raggio, raggioInterno } = disposizione;
  // numero e nome nello spazio libero al centro (U2b): il numero nel semicerchio interno, «seggi» e il nome sotto la
  // linea di base, larghi al più quanto il vuoto interno (il viewBox scala in modo uniforme: vale a ogni larghezza)
  const libero = 2 * raggioInterno * 0.92;
  const fsNumero = Math.min(30, raggioInterno * 0.75);
  const yNumero = centro.y - raggio - 2;
  const yTesto = centro.y + raggio + 7;
  const testoCentro = bloccoAttivo
    ? adattaTesto(`seggi · ${bloccoAttivo.breve}`, libero, 7.5, 5, 3)
    : { righe: [senzaCorrispondente ? "nessun gruppo" : "seggi"], fs: 7.5, troncato: false };
  const altezzaVista = disposizione.altezza + 16;

  return (
    <figure style={{ margin: 0 }}>
      {titolo && <figcaption className="piccolo mb-2" style={{ fontWeight: 600 }}>{titolo}</figcaption>}
      <svg
        viewBox={`0 0 ${disposizione.larghezza} ${altezzaVista}`}
        role="img" aria-label={`${ramo}${composizione.alla_data ? ` al ${data(composizione.alla_data)}` : ""}: ${seggiTotali} seggi, di cui ${occupati} attribuiti a ${blocchi.length} gruppi${senzaGruppo ? `, ${senzaGruppo} di parlamentari senza gruppo` : ""}${vacanti ? ` e ${vacanti} ${vacanti === 1 ? "vacante" : "vacanti"}` : ""}. Il dettaglio è nella legenda e nella tabella.`}
        style={{ width: "100%", height: "auto", display: "block" }}
        data-ramo={composizione.ramo}
      >
        {disposizione.seggi.map((p, i) => {
          const chiave = assegnazione[i];
          if (chiave === null) return <circle key={i} className="emiciclo-seggio" data-stato="vacante" cx={p.x} cy={p.y} r={raggio} />;
          if (chiave === SENZA) return <circle key={i} className="emiciclo-seggio" data-stato="senza-gruppo" cx={p.x} cy={p.y} r={raggio} />;
          const b = blocchi.find((x) => x.chiave === chiave)!;
          const colorato = attiva === chiave;
          return (
            <circle
              key={i} className="emiciclo-seggio" data-stato="occupato" data-gruppo={chiave} data-colorato={colorato}
              cx={p.x} cy={p.y} r={raggio} style={colorato ? { fill: b.colore } : undefined}
              onPointerDown={(e) => { ultimoPuntatore.current = e.pointerType; }}
              onPointerEnter={(e) => { if (e.pointerType !== "touch") sel.mostraAnteprima(chiave); }}
              onPointerLeave={() => sel.mostraAnteprima(null)}
              onClick={() => attiva_(b)}
            />
          );
        })}
        <text className="emiciclo-numero" x={centro.x} y={yNumero} textAnchor="middle" fontSize={fsNumero} aria-hidden="true">
          {senzaCorrispondente ? "–" : numero(bloccoAttivo ? bloccoAttivo.seggi : seggiTotali)}
        </text>
        {testoCentro.righe.map((r, i) => (
          <text key={i} className="emiciclo-testo" x={centro.x} y={yTesto + i * testoCentro.fs * 1.2} textAnchor="middle" fontSize={testoCentro.fs} aria-hidden="true">{r}</text>
        ))}
      </svg>

      <div className="etichetta-gruppo" aria-live="polite">
        {bloccoAttivo ? (
          <p>
            <span className="chip"><span className="chip-segno" data-forma="pieno" style={{ ["--segno" as string]: bloccoAttivo.colore }} aria-hidden="true" /></span>{" "}
            {hrefDi(bloccoAttivo)
              ? <Link className="link" href={hrefDi(bloccoAttivo)!} title={bloccoAttivo.nome} style={{ fontWeight: 600 }}>{bloccoAttivo.breve}</Link>
              : <strong style={{ fontWeight: 600 }} title={bloccoAttivo.nome}>{bloccoAttivo.breve}</strong>}
            <span className="cifre"> · {numero(bloccoAttivo.seggi)} seggi · {ramo}</span>
            {/* il nome ufficiale solo se dice qualcosa in più del nome breve (non la stessa sigla in maiuscolo) */}
            {stessoNome(bloccoAttivo.breve, bloccoAttivo.nome) ? null : <span className="nota"> · {bloccoAttivo.nome}</span>}
            {hrefDi(bloccoAttivo) && sel.fissata === bloccoAttivo.chiave && <> · <Link className="link" href={hrefDi(bloccoAttivo)!} data-pagina-gruppo="true">Pagina del gruppo →</Link></>}
            {sel.fissata === bloccoAttivo.chiave && <> · <button type="button" className="link nota-bottone" onClick={() => sel.alterna(bloccoAttivo.chiave)} data-togli-selezione="true">Togli la selezione</button></>}
          </p>
        ) : senzaCorrispondente ? (
          <p className="text-gray-1">Nessun gruppo corrispondente alla formazione scelta nel {ramo}: i seggi restano neutri.</p>
        ) : (
          <p className="text-gray-2">Passa il cursore, tocca o scegli un gruppo nella legenda per evidenziarne i seggi e leggerne nome e seggi.</p>
        )}
      </div>

      {/* legenda (D-114): ogni gruppo è un bottone con segno, nome breve e seggi. Si evidenzia quando il gruppo è acceso
          dall'emiciclo (passaggio del mouse) o dal focus; selezionato resta con bordo spesso, nome in grassetto e segno di
          spunta (non solo colore). Il collegamento alla pagina del gruppo è nell'etichetta sopra, con la selezione. */}
      <ul className="emiciclo-legenda mt-3" aria-label={`Gruppi del ${ramo}`}>
        {blocchi.map((b) => {
          const premuto = sel.fissata === b.chiave;
          return (
            <li key={b.chiave} className="legenda-riga">
              <button
                type="button" className="legenda-voce" aria-pressed={premuto}
                title={premuto && hrefDi(b) ? `Apri la pagina del gruppo ${b.nome}` : b.nome} data-apre-pagina={premuto && hrefDi(b) ? "true" : undefined}
                data-evidenziato={attiva === b.chiave ? "true" : undefined} data-legenda-gruppo={b.chiave}
                onPointerDown={(e) => { ultimoPuntatore.current = e.pointerType; }}
                onKeyDown={() => { ultimoPuntatore.current = "tastiera"; }}
                onClick={() => attivaVoce(b)}
                onPointerEnter={(e) => { if (e.pointerType !== "touch") sel.mostraAnteprima(b.chiave); }}
                onPointerLeave={() => sel.mostraAnteprima(null)}
                onFocus={() => sel.mostraAnteprima(b.chiave)}
                onBlur={() => sel.mostraAnteprima(null)}
              >
                <span className="chip-segno" data-forma="pieno" style={{ ["--segno" as string]: b.colore }} aria-hidden="true" />
                <Angolari />
                <TestoSelezione className="legenda-nome" testo={b.breve} nascosto />
                <TestoSelezione className="cifre" testo={numero(b.seggi)} nascosto />
                <span className="legenda-spunta" aria-hidden="true">{premuto && hrefDi(b) ? "→" : "✓"}</span>
                <span className="sr-solo">{`${b.nome}: ${numero(b.seggi)} seggi${premuto && hrefDi(b) ? ". Di nuovo per aprire la pagina del gruppo" : ""}`}</span>
              </button>
            </li>
          );
        })}
      </ul>

      {/* tabella alternativa per le tecnologie assistive: nome, seggi, ramo, data */}
      <div className="sr-solo">
        <table>
          <caption>Seggi per gruppo, {ramo}{composizione.alla_data ? `, al ${data(composizione.alla_data)}` : ""}</caption>
          <thead><tr><th scope="col">Gruppo</th><th scope="col">Seggi</th><th scope="col">Ramo</th><th scope="col">Data</th></tr></thead>
          <tbody>
            {blocchi.map((b) => <tr key={b.chiave}><th scope="row">{b.nome}</th><td>{numero(b.seggi)}</td><td>{ramo}</td><td>{data(composizione.alla_data)}</td></tr>)}
            {senzaGruppo > 0 && <tr><th scope="row">Senza gruppo</th><td>{numero(senzaGruppo)}</td><td>{ramo}</td><td>{data(composizione.alla_data)}</td></tr>}
            {vacanti > 0 && <tr><th scope="row">Seggi vacanti</th><td>{numero(vacanti)}</td><td>{ramo}</td><td>{data(composizione.alla_data)}</td></tr>}
          </tbody>
        </table>
      </div>

      <p className="nota mt-3">
        {numero(seggiTotali)} seggi{composizione.alla_data ? ` al ${data(composizione.alla_data)}` : ""}
        {senzaGruppo > 0 ? <> · <span data-senza-gruppo={senzaGruppo}>{senzaGruppo === 1 ? "1 parlamentare senza gruppo" : `${numero(senzaGruppo)} parlamentari senza gruppo`}</span></> : null}
        {vacanti > 0 ? <> · <span data-vacanti={vacanti}>{vacanti === 1 ? "1 seggio vacante" : `${numero(vacanti)} seggi vacanti`}{vacantiDal ? ` dal ${data(vacantiDal)}` : ""}</span></> : null}
        {" · "}Disposizione illustrativa, non la pianta dell’aula. Il colore indica il gruppo, non una posizione di voto.
      </p>
    </figure>
  );
}
