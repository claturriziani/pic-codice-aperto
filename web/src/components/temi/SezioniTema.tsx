"use client";
// Sezioni della pagina di un tema (T3.3, U2, U2b) che cambiano con i controlli nell'URL: ramo (controllo locale
// nell'intestazione, D-96 D12), «Partiti / Gruppi» e «Votazioni principali / Tutte le votazioni» (D-102, D-67).
// «Chi vota con chi» (affinità), la striscia delle posizioni, le coalizioni e l'ordinamento sono tolti (D-92 (h), D-96 D9,
// D-102). Nessun tema, partito o gruppo è nominato nel codice: tutto viene da lib/temi.ts, cioè dall'export.
import type { RamoMetrica } from "@/types/data";
import type { DatiTema, ProvvedimentoPagina, RigaPosizioni } from "@/lib/temi";
import { ControlloSoggetti, ControlloVoti } from "../Controlli";
import { LegendaPosizioni, PositionBar, RigaPochiDati } from "../data/PositionBar";
import { RigaVotazione } from "../votazioni/RigaVotazione";
import { EmptyState } from "../ui/EmptyState";
import { MethodNote } from "../ui/MethodNote";
import { SectionHead } from "../ui/SectionHead";
import { SourceNote } from "../ui/SourceNote";
import { NumeriDelTema } from "./CardTemi";
import { conVista, ultimaVotazione, type Vista } from "../vista";
import { data, numero } from "@/lib/format";
import { IN_VISTA, TIPO_VOTAZIONE_PLURALE } from "@/lib/etichette";
import { ANCORE } from "@/lib/metodologia";
import { soggettiPerRamo, type VistaSoggetti } from "@/lib/ramo";

type Date = Pick<DatiTema, "aggiornato_il" | "ultimo_dato">;
const plurale = (n: number, uno: string, molti: string) => `${numero(n)} ${n === 1 ? uno : molti}`;
const periodo = (u: DatiTema["ultimo_dato"], ramo: RamoMetrica) => <>XIX legislatura, fino al <span className="cifre">{data(ultimaVotazione(u, ramo))}</span></>;

const SOGGETTI: Record<VistaSoggetti, { plurale: string; uno: string }> = {
  partiti: { plurale: "partiti", uno: "partito" },
  gruppi: { plurale: "gruppi parlamentari", uno: "gruppo" },
};

/** Motivo di un tema senza votazioni (principali o tutte) nella vista, dai conteggi dell'export. */
function motivoSenzaVotazioni(n: DatiTema["numeri"][RamoMetrica], ramo: RamoMetrica, tutte: boolean): string | null {
  if (tutte) return n.tutte === 0 ? `Nessuna votazione del tema ${IN_VISTA[ramo]}.` : null;
  if (n.principali > 0) return null;
  return `Nessuna votazione principale sul tema ${IN_VISTA[ramo]}: ${n.tutte === 0 ? "il tema non ha votazioni" : `${plurale(n.tutte, "votazione", "votazioni")} del tema in tutto, nessuna tra le principali`}.`;
}

/* ---------- intestazione: i tre numeri ---------- */

type DatiNumeri = Date & Pick<DatiTema, "numeri"> & { temaId: string };

function NumeriInterni({ numeri, temaId, aggiornato_il, ultimo_dato, ramo }: DatiNumeri & Vista) {
  return (
    <>
      <SectionHead numero="01" titolo="In numeri" id="numeri"
        sottotitolo={`Le votazioni del tema ${IN_VISTA[ramo]}: il ramo si sceglie con il controllo in alto e vale per tutta la pagina.`} />
      <NumeriDelTema n={numeri[ramo]} piccolo={false} temaId={temaId} />
      <div className="come-lo-calcoliamo" data-vista={ramo}>
        <MethodNote
          titolo="Come contiamo i numeri del tema" ancora={ANCORE.homeTemi} periodo={periodo(ultimo_dato, ramo)}
          cosaVedi={<p>Le votazioni del tema, quelle principali e i provvedimenti con almeno una votazione principale, nel ramo scelto. Conta il tema principale del provvedimento.</p>}
          
        />
        <SourceNote aggiornatoIl={aggiornato_il} />
      </div>
    </>
  );
}
export const NumeriTesta = conVista<DatiNumeri>(NumeriInterni);

/* ---------- 01 / Posizioni ---------- */

type DatiPosizioni = Date & Pick<DatiTema, "posizioni" | "perTipo" | "numeri" | "sogliaPochiDati">;

/** «1 votazione principale del tema», «19 votazioni principali del tema». */
const contaVotazioni = (n: number, tutte: boolean) => (tutte ? plurale(n, "votazione del tema", "votazioni del tema") : plurale(n, "votazione principale del tema", "votazioni principali del tema"));

function PochiDatiTema({ r, soglia, tutte }: { r: RigaPosizioni; soglia: number; tutte: boolean }) {
  return <RigaPochiDati id={r.id} nome={r.breve} completo={r.breve !== r.nome ? r.nome : null} href={r.href} n={r.n} soglia={soglia} conteggio={contaVotazioni(r.n, tutte)} periodo={r.periodo} />;
}

function PosizioniInterne({ posizioni, perTipo, numeri, sogliaPochiDati, aggiornato_il, ultimo_dato, ramo, voti, sogg }: DatiPosizioni & Vista) {
  const { vista, gruppiSenzaRamo } = soggettiPerRamo(sogg, ramo);
  const tutte = voti === "tutte";
  const quali = tutte ? "votazioni del tema" : "votazioni principali del tema";
  const v = posizioni[vista][ramo][tutte ? "tutte" : "principali"];
  const motivo = motivoSenzaVotazioni(numeri[ramo], ramo, tutte);
  // ordine alfabetico del nome breve (D-89), fissato in lib/temi.ts; nessun ordinamento a scelta (D-102)
  const righe = v.righe;
  const pt = perTipo[ramo];
  const tipo = (k: string) => `${numero(pt[k] ?? 0)} ${TIPO_VOTAZIONE_PLURALE[k]}`;
  const s = SOGGETTI[vista];
  return (
    <>
      <SectionHead numero="02" titolo="Posizioni" id="posizioni"
        sottotitolo={`Come hanno votato i ${s.plurale} sulle ${quali} ${IN_VISTA[ramo]}: una riga per ${s.uno}.`} />
      <div className="mb-4 flex flex-wrap items-center gap-3" data-voti={voti} data-soggetti={vista}>
        <ControlloVoti /><ControlloSoggetti />
      </div>
      {gruppiSenzaRamo && (
        <p className="nota mb-4" data-gruppi-senza-ramo="true">Un gruppo parlamentare appartiene a un solo ramo: per vedere i gruppi scegli Camera o Senato. In Parlamento la pagina mostra i partiti.</p>
      )}
      {motivo ? <EmptyState motivo={motivo} /> : (
        <>
          <LegendaPosizioni className="mb-6" />
          <div className="posizioni-elenco" data-vista={ramo} data-righe={righe.map((r) => r.id).join(" ")}>
            {righe.map((r) => (r.n < sogliaPochiDati
              ? <PochiDatiTema key={r.id} r={r} soglia={sogliaPochiDati} tutte={tutte} />
              : (
                <div key={r.id} data-soggetto={r.id} data-n={r.n}>
                  <PositionBar nome={r.breve} nomeCompleto={r.nome} href={r.href} valori={r.quote} tipo="quote" nota={`su ${contaVotazioni(r.n, tutte)}`} periodo={r.periodo} />
                </div>
              )))}
          </div>
          {v.righe.length === 0 && <EmptyState motivo={`Nessun soggetto della vista ha una posizione nelle ${quali} ${IN_VISTA[ramo]}.`} />}
          {v.senza.length > 0 && (
            <p className="nota mt-4" data-senza={v.senza.map((x) => x.id).join(" ")}>Senza votazioni in questa vista: {v.senza.map((x) => x.nome).join(", ")}.</p>
          )}
          {tutte && (
            <p className="nota mt-3 contesto-voti cifre" data-contesto-voti={ramo}>
              Comprende {numero(numeri[ramo].tutte)} votazioni, di cui {tipo("emendamento")} e {tipo("odg")}: la posizione su un emendamento non equivale alla posizione sulla legge.
            </p>
          )}
        </>
      )}
      <div className="come-lo-calcoliamo">
        <MethodNote
          titolo="Come calcoliamo le posizioni" ancora={ANCORE.temaPosizioni} periodo={periodo(ultimo_dato, ramo)}
          altriLink={[{ ancora: ANCORE.temaNumeroVotazioni, testo: "Perché il numero di votazioni cambia →" }, { ancora: ANCORE.votazioniPrincipaliTutte, testo: "Votazioni principali e tutte le votazioni →" }]}
          cosaVedi={<><p>Per ogni partito o gruppo, la barra divide le sue votazioni del tema in sei posizioni; accanto, il loro numero. La posizione è la scelta della maggioranza dei presenti, con le stesse soglie per tutti.</p><p>Sotto {numero(sogliaPochiDati)} votazioni: «Pochi dati».</p>{vista === "partiti" && <p>«In Parlamento dal» e «fino al»: le date in cui il partito risulta come gruppo parlamentare o componente del Misto nei dati di Camera e Senato, se non c'è per tutta la legislatura.</p>}</>}
          
        />
        <SourceNote aggiornatoIl={aggiornato_il} />
      </div>
    </>
  );
}
export const SezionePosizioni = conVista<DatiPosizioni>(PosizioniInterne);

/* ---------- 02 / Votazioni principali ---------- */

type DatiVotazioni = Date & Pick<DatiTema, "provvedimenti" | "numeri">;

function Provvedimento({ p, ramo }: { p: ProvvedimentoPagina; ramo: RamoMetrica }) {
  const votazioni = p.votazioni.filter((v) => ramo === "parlamento" || v.ramo === ramo);
  return (
    <article className="prov" data-provvedimento={p.id ?? ""}>
      <h3 className="prov-titolo">{p.titolo ?? "Titolo non disponibile"}</h3>
      <p className="nota mt-1">{p.titoloDaScheda ? "Titolo della scheda della redazione" : "Titolo ufficiale"} · {plurale(votazioni.length, "votazione principale", "votazioni principali")}</p>
      {/* formato unico (D-92 (c)): sotto il titolo del provvedimento ogni riga mostra il testo breve della votazione */}
      <ol className="elenco-vot mt-2">
        {votazioni.map((v) => <li key={v.id}><RigaVotazione v={v} livello={4} mostraTitolo={false} variante="elenco" /></li>)}
      </ol>
    </article>
  );
}

function VotazioniInterne({ provvedimenti, numeri, aggiornato_il, ultimo_dato, ramo }: DatiVotazioni & Vista) {
  // dal più recente: la data è quella dell'ultima votazione principale nel ramo scelto
  const ultima = (p: ProvvedimentoPagina) => p.votazioni.filter((v) => ramo === "parlamento" || v.ramo === ramo).at(-1)?.data ?? "";
  const lista = provvedimenti.filter((p) => ultima(p) !== "").sort((a, b) => ultima(b).localeCompare(ultima(a)));
  const motivo = motivoSenzaVotazioni(numeri[ramo], ramo, false);
  return (
    <>
      <SectionHead numero="03" titolo="Votazioni principali" id="votazioni"
        sottotitolo={`${plurale(numeri[ramo].principali, "votazione principale", "votazioni principali")} del tema ${IN_VISTA[ramo]}, raggruppate per provvedimento, dal più recente.`} />
      {motivo ? <EmptyState motivo={motivo} /> : (
        <div data-vista={ramo} data-provvedimenti={lista.length}>
          {lista.map((p) => <Provvedimento key={p.id ?? p.votazioni[0].id} p={p} ramo={ramo} />)}
        </div>
      )}
      <div className="come-lo-calcoliamo">
        <MethodNote
          titolo="Come leggiamo le votazioni principali" etichetta="Come leggerlo" ancora={ANCORE.temaVotazioni} periodo={periodo(ultimo_dato, ramo)}
          cosaVedi={<p>I provvedimenti del tema con almeno una votazione principale, dal più recente; per ognuno le sue votazioni, con data, ramo ed esito.</p>}
          
        />
        <SourceNote aggiornatoIl={aggiornato_il} />
      </div>
    </>
  );
}
export const SezioneVotazioni = conVista<DatiVotazioni>(VotazioniInterne);
