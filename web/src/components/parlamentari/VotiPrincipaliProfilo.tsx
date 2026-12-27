"use client";
// Votazioni principali del profilo (U4, docs/15 D8; S4-01 punto 6 e requisito (d); U4c, D-117): il voto della persona, la
// posizione del suo gruppo alla data del voto (bollino del token di voto più etichetta, mai solo colore) e l'evidenza
// «Voto diverso dal gruppo» (tinta e bordo --evidenza-diverso più il badge). Sopra l'elenco, i conteggi per voto sono
// bottoni-filtro (schema .legenda-voce di D-114, aria-pressed) con lo stato nell'URL (?voto=<espressione>); i conteggi
// sono quelli di prima (primo carattere dei codici, nessuna formula nuova). Le righe più recenti sono nell'HTML statico;
// le altre si caricano su richiesta da /dati/votazioni/principali.json (un solo file per tutto il sito, U4), così la pagina
// resta leggera. Codici compatti: espressione (lib/votazioni.ts → CODICE_ESPRESSIONE) e posizione (lib/parlamentari.ts).
// Filtro per tema (C, D-138): stesso controllo `?tema=` della pagina del gruppo (components/SelettoreTema.tsx); con un tema
// scelto, sopra l'elenco il profilo per tema della persona (quote dell'export, regola «Pochi dati» di D-76 e D-85) e
// l'elenco ridotto alle votazioni principali del tema. I conteggi per voto sono quelli delle votazioni mostrate.
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { hrefVotazione } from "@/lib/rotte";
import { data, numero, testoEsito } from "@/lib/format";
import { POSIZIONE, VOCI_ESPRESSIONE } from "@/lib/etichette";
import { caricaPrincipali } from "@/lib/principaliClient";
import { Angolari, TestoSelezione } from "@/components/ui/Angolari";
import { LegendaPosizioni, PositionBar, RigaPochiDati, SEGMENTI } from "@/components/data/PositionBar";
import { SelettoreTema, useTemaUrl } from "@/components/SelettoreTema";
import type { ProfiloTemaPersona, QuoteTemaPersona } from "@/lib/parlamentari";
import type { Posizione } from "@/types/data";
import { tracciaFiltro } from "@/lib/analytics";

export interface TestoVotoClient { d: string; t: string | null; o: string; e: "approvata" | "respinta" | null }

const ESPRESSIONE = new Map(VOCI_ESPRESSIONE.map((v) => [v.codice, v.etichetta]));
const POS: Record<string, Posizione> = { f: "favorevole", c: "contrario", a: "astenuto", d: "diviso", n: "non_votante", s: "assente" };
/** Codice compatto → valore di `espressione` dell'export, usato nell'URL (?voto=). */
const VOTO_URL: Record<string, string> = {
  f: "favorevole", c: "contrario", a: "astenuto", n: "non_votante", s: "assente", m: "missione", x: "voto_segreto", p: "presidente",
};
const CODICE_URL = new Map(Object.entries(VOTO_URL).map(([k, v]) => [v, k]));
/** Codice compatto → data-posizione dei quadratini dei token di voto (componenti.css, .posizione-quadrato). */
const QUADRATO: Record<string, string> = {
  f: "favorevole", c: "contrario", a: "astenuto", n: "non_votante", s: "assente", m: "missione", d: "diviso",
};
/** Righe mostrate prima di «Mostra tutte», con e senza filtro (come le righe statiche di lib/parlamentari.ts). */
const BLOCCO = 10;

export interface PropsVotiProfilo {
  /** Id delle votazioni principali, dalla più recente, separati da virgole (una stringa pesa meno di un array nel payload). */
  ids: string;
  /** 3 caratteri per votazione: espressione, posizione del gruppo ("-" nessuna, "x" voto segreto), gruppo (base 36, "-" nessuno). */
  codici: string;
  /** Voti diversi dal gruppo (indici in `ids`). */
  diversi: number[];
  gruppi: { breve: string; nome: string }[];
  /** Nome breve del gruppo attuale: il nome del gruppo nella riga compare solo se è un altro. */
  gruppoAttuale: string | null;
  /** Testo delle prime righe, già nell'HTML. */
  testi: Record<string, TestoVotoClient>;
  /** Nome della persona, per la riga del profilo per tema. */
  nome: string;
  /** Temi dell'export (ordine alfabetico) e tema di ogni votazione: un carattere per voto, indice in base 36 o «-». */
  temi: { id: string; nome: string }[];
  temiVoti: string;
  profiliTema: Record<string, ProfiloTemaPersona>;
  sogliaPochiDati: number;
}

/** Segmenti delle quote di una persona: le cinque categorie di doc 04 §Profilo per tema, senza «diviso». */
const SEGMENTI_PERSONA = SEGMENTI.filter((x) => x.chiave !== "diviso");
const contaTema = (n: number, tutte: boolean) => `${numero(n)} ${tutte ? (n === 1 ? "votazione del tema" : "votazioni del tema") : (n === 1 ? "votazione principale del tema" : "votazioni principali del tema")}`;

function RigaProfiloTema({ q, nome, tema, tutte, soglia }: { q: QuoteTemaPersona | null; nome: string; tema: string; tutte: boolean; soglia: number }) {
  const chiave = tutte ? "tutte" : "principali";
  const titolo = tutte ? "Tutte le votazioni del tema" : "Votazioni principali del tema";
  if (!q) return <div data-profilo-tema={chiave} data-n="0"><PositionBar nome={titolo} valori={null} motivo={`Nessuna ${tutte ? "votazione" : "votazione principale"} del tema «${tema}» con un voto contato per ${nome}.`} /></div>;
  if (q.n < soglia) return <div data-profilo-tema={chiave}><RigaPochiDati id={chiave} nome={titolo} n={q.n} soglia={soglia} conteggio={contaTema(q.n, tutte)} /></div>;
  return (
    <div data-profilo-tema={chiave} data-n={q.n}>
      <PositionBar nome={titolo} valori={{ favorevoli: q.favorevoli, contrari: q.contrari, astenuti: q.astenuti, assenti: q.assenti, non_votanti: q.non_votanti }}
        tipo="quote" segmenti={SEGMENTI_PERSONA} nota={`su ${contaTema(q.n, tutte)}`} />
    </div>
  );
}

/** Profilo per tema della persona (C, D-138): due righe, votazioni principali del tema e tutte le votazioni del tema. */
function ProfiloTema({ p, nome, tema, soglia }: { p: ProfiloTemaPersona; nome: string; tema: string; soglia: number }) {
  return (
    <div className="mt-4" data-profilo-tema-blocco="true">
      <p className="nota mb-3">Voti di {nome} sulle votazioni del tema «{tema}», dai profili per tema dei dati (missioni e voti segreti esclusi).</p>
      <LegendaPosizioni className="mb-4" segmenti={SEGMENTI_PERSONA} />
      <div className="posizioni-elenco">
        <RigaProfiloTema q={p.principali} nome={nome} tema={tema} tutte={false} soglia={soglia} />
        <RigaProfiloTema q={p.tutte} nome={nome} tema={tema} tutte soglia={soglia} />
      </div>
    </div>
  );
}

function caricaTesti(): Promise<Map<string, TestoVotoClient>> {
  return caricaPrincipali().then((m) => new Map([...m].map(([id, v]) => [id, { d: v.data, t: v.titolo, o: v.oggettoBreve, e: v.esito }])));
}

const Quadrato = ({ codice }: { codice: string }) =>
  QUADRATO[codice] ? <span className="posizione-quadrato" data-posizione={QUADRATO[codice]} aria-hidden="true" /> : null;

/**
 * Colore dell'ombra della riga al passaggio (D-143): ocra (--evidenza-diverso) se il voto è diverso dal gruppo; il colore
 * del voto se è uguale alla posizione del gruppo (favorevole, contrario, astenuto); altrimenti inchiostro. Il voto e la
 * posizione sono sempre scritti nella riga: il colore non è mai l'unica informazione.
 */
function ombraVoto(e: string, g: string, diverso: boolean): string {
  if (diverso) return "diverso";
  if (e === g && (e === "f" || e === "c" || e === "a")) return POS[e];
  return "neutra";
}

/** Riga come in 07_profilo (A2, D-140): data mono · titolo serif con oggetto ed esito · voto con il quadratino e, sotto, il gruppo. */
function Riga({ id, testo, e, g, k, diverso, gruppi, gruppoAttuale }: {
  id: string; testo: TestoVotoClient; e: string; g: string; k: number; diverso: boolean; gruppi: PropsVotiProfilo["gruppi"]; gruppoAttuale: string | null;
}) {
  const href = hrefVotazione(id);
  const gruppo = k >= 0 ? gruppi[k] : null;
  const titolo = testo.t ?? testo.o;
  return (
    <li className="voto-profilo" data-votazione={id} data-voto={e} data-diverso={diverso || undefined} data-ombra={ombraVoto(e, g, diverso)} data-con-collegamento={href ? "true" : "false"}>
      <p className="voto-profilo-data cifre">{data(testo.d)}</p>
      <div className="min-w-0">
        <p className="voto-profilo-titolo">{href ? <a className="riga-vot-link" href={href}>{titolo}</a> : titolo}</p>
        {/* esito come nelle righe delle votazioni (D-103, D-142): verde «Approvata», rosso «Respinta», sempre scritto */}
        <p className="nota voto-profilo-meta">{testo.t ? <>{testo.o} · </> : null}<strong className="riga-vot-esito" data-esito={testo.e ?? ""}>{testoEsito(testo.e)}</strong></p>
      </div>
      <p className="voto-profilo-voti">
        <span className="voto-profilo-voto"><span className="sr-solo">Voto: </span><Quadrato codice={e} /><strong>{ESPRESSIONE.get(e) ?? e}</strong></span>
        <span className="voto-profilo-gruppo">
          <span>Gruppo{gruppo && gruppo.breve !== gruppoAttuale ? <> ({<span title={gruppo.nome}>{gruppo.breve}</span>})</> : null}:</span>
          {g === "x" ? "Voto segreto" : g === "-" ? (k < 0 ? "Nessun gruppo registrato" : "Nessuna posizione") : <><Quadrato codice={g} />{POSIZIONE[POS[g]]}</>}
        </span>
        {diverso && <span className="etichetta-piccola" data-voto-diverso="true">Voto diverso dal gruppo</span>}
      </p>
    </li>
  );
}

export function VotiPrincipaliProfilo(props: PropsVotiProfilo) {
  return <Suspense fallback={<ElencoVotiProfilo {...props} filtro={null} onFiltro={() => {}} tema={null} onTema={() => {}} />}><ConUrl {...props} /></Suspense>;
}

function ConUrl(props: PropsVotiProfilo) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const filtro = CODICE_URL.get(params.get("voto") ?? "") ?? null;
  const onFiltro = (c: string | null) => {
    tracciaFiltro("voto", c ? VOTO_URL[c] : null);
    const p = new URLSearchParams(params.toString());
    if (c) p.set("voto", VOTO_URL[c]); else p.delete("voto");
    const q = p.toString();
    router.replace(q ? `${pathname}?${q}` : pathname, { scroll: false });
  };
  const [tema, onTema] = useTemaUrl(props.temi, "votazioni");
  return <ElencoVotiProfilo {...props} filtro={filtro} onFiltro={onFiltro} tema={tema} onTema={onTema} />;
}

/** Elenco con il filtro già scelto (esportato per i test). */
export function ElencoVotiProfilo({ ids: elencoIds, codici, diversi, gruppi, gruppoAttuale, testi, filtro, onFiltro, nome, temi, temiVoti, profiliTema, sogliaPochiDati, tema, onTema }: PropsVotiProfilo & {
  filtro: string | null; onFiltro: (c: string | null) => void; tema: string | null; onTema: (id: string) => void;
}) {
  const tutteIds = elencoIds ? elencoIds.split(",") : [];
  const codiceTema = tema ? temi.findIndex((t) => t.id === tema).toString(36) : null;
  const nomeTema = tema ? temi.find((t) => t.id === tema)!.nome : null;
  // con un tema, solo le votazioni di quel tema (stesso indice in `codici`)
  const ids = codiceTema ? tutteIds.filter((_, j) => temiVoti[j] === codiceTema) : tutteIds;
  const posizioneDi = new Map(tutteIds.map((id, j) => [id, j]));
  const [tutti, setTutti] = useState<Map<string, TestoVotoClient> | null>(null);
  const [stato, setStato] = useState<"pronto" | "carica" | "errore">("pronto");
  /** Chiave (filtro) per cui l'utente ha chiesto tutte le righe; cambia filtro → si torna al primo blocco. */
  const [aperto, setAperto] = useState<string | null>(null);
  const montato = useRef(true);
  useEffect(() => () => { montato.current = false; }, []);
  const div = new Set(diversi);
  // Conteggi per voto: come prima (U4), sul primo carattere del codice di ogni votazione.
  const conteggi = new Map<string, number>();
  const codiceDi = (id: string) => codici[3 * posizioneDi.get(id)!];
  for (const id of ids) conteggi.set(codiceDi(id), (conteggi.get(codiceDi(id)) ?? 0) + 1);
  const scelti = filtro ? ids.filter((id) => codiceDi(id) === filtro) : ids;
  const chiave = `${tema ?? ""}|${filtro ?? ""}`;
  const tutteAperte = aperto === chiave;
  const blocco = tutteAperte ? scelti : scelti.slice(0, BLOCCO);
  const mancano = blocco.some((id) => !testi[id]) && !tutti;
  const carica = () => {
    if (tutti || stato === "carica") return;
    setStato("carica");
    caricaTesti().then((m) => { if (montato.current) { setTutti(m); setStato("pronto"); } }, () => { if (montato.current) setStato("errore"); });
  };
  // Con un filtro, le righe del primo blocco possono non essere nell'HTML: si carica il file una volta sola.
  useEffect(() => { if (mancano && stato === "pronto") carica(); });
  const etichettaFiltro = filtro ? ESPRESSIONE.get(filtro) ?? filtro : null;
  return (
    <div data-voti-profilo={ids.length} data-filtro-voto={filtro ? VOTO_URL[filtro] : undefined} data-tema={tema ?? ""}>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <SelettoreTema temi={temi} valore={tema} onCambia={(id) => { onTema(id); setAperto(null); }} />
      </div>
      {tema && nomeTema && <ProfiloTema p={profiliTema[tema]} nome={nome} tema={nomeTema} soglia={sogliaPochiDati} />}
      {tema && nomeTema && (
        <p className="nota mt-4 mb-3 cifre" aria-live="polite" data-totale-tema={ids.length}>
          {ids.length
            ? <>{numero(ids.length)} {ids.length === 1 ? "votazione principale" : "votazioni principali"} del mandato nel tema «{nomeTema}», dalla più recente.</>
            : <>Nessuna votazione principale del mandato nel tema «{nomeTema}».</>}
        </p>
      )}
      {/* Seg dei voti con i conteggi (07_profilo; A2, D-140): «Tutti» e un bottone per ogni voto presente, stato nell'URL (?voto=) */}
      <ul className="profilo-filtri-voto" aria-label="Filtra le votazioni principali per voto">
        <li data-espressione="tutti">
          <button type="button" className="legenda-voce" aria-pressed={filtro === null} onClick={() => { onFiltro(null); setAperto(null); }}>
            <Angolari />
            <TestoSelezione testo="Tutti" />
            <TestoSelezione className="cifre" testo={numero(ids.length)} />
          </button>
        </li>
        {VOCI_ESPRESSIONE.filter((v) => conteggi.has(v.codice)).map((v) => {
          const premuto = filtro === v.codice;
          return (
            <li key={v.codice} data-espressione={v.codice}>
              <button type="button" className="legenda-voce" aria-pressed={premuto}
                onClick={() => { onFiltro(premuto ? null : v.codice); setAperto(null); }}>
                <Angolari />
                <span className="legenda-spunta" aria-hidden="true">✓</span>
                <Quadrato codice={v.codice} />
                <TestoSelezione testo={v.etichetta} />
                <TestoSelezione className="cifre" testo={numero(conteggi.get(v.codice))} />
              </button>
            </li>
          );
        })}
      </ul>
      {filtro && (
        <p className="nota mt-3" role="status" data-totale-filtro={scelti.length}>
          {scelti.length
            ? <>{numero(scelti.length)} {scelti.length === 1 ? "votazione principale" : "votazioni principali"} con voto «{etichettaFiltro}»{nomeTema ? ` nel tema «${nomeTema}»` : ""}.</>
            : <>Nessuna votazione principale con voto «{etichettaFiltro}»{nomeTema ? ` nel tema «${nomeTema}»` : ""}.</>}
          {" "}<button type="button" className="link nota nota-bottone" onClick={() => { onFiltro(null); setAperto(null); }}>Togli il filtro</button>
        </p>
      )}
      {scelti.length > 0 && (
        <ol className="elenco-voti-profilo mt-6" aria-label={filtro ? `Votazioni principali con voto «${etichettaFiltro}», dalla più recente` : "Votazioni principali, dalla più recente"}>
          {blocco.map((id) => {
            const j = posizioneDi.get(id)!;
            const testo = tutti?.get(id) ?? testi[id];
            if (!testo) return null;
            const k = codici[3 * j + 2];
            return <Riga key={id} id={id} testo={testo} e={codici[3 * j]} g={codici[3 * j + 1]} k={k === "-" ? -1 : parseInt(k, 36)} diverso={div.has(j)} gruppi={gruppi} gruppoAttuale={gruppoAttuale} />;
          })}
        </ol>
      )}
      {mancano && stato === "carica" && <p className="nota mt-3" role="status">Caricamento…</p>}
      {!tutteAperte && scelti.length > blocco.length && (
        <p className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-2">
          <button type="button" className="btn-v3" data-variante="secondario" onClick={() => { setAperto(chiave); carica(); }} disabled={stato === "carica"} aria-describedby="voti-profilo-nota">
            {stato === "carica" ? "Caricamento…" : `Mostra tutte le ${numero(scelti.length)} votazioni${filtro ? ` con voto «${etichettaFiltro}»` : " principali"}${nomeTema ? ` del tema «${nomeTema}»` : ""}`}
          </button>
          <span id="voti-profilo-nota" className="nota">{numero(blocco.length)} più recenti su {numero(scelti.length)}</span>
        </p>
      )}
      {stato === "errore" && <p className="vuoto piccolo mt-3" role="status">Non è stato possibile caricare le votazioni. Riprova più tardi.</p>}
      {tutteAperte && !filtro && tutti && <p className="nota mt-3" role="status">{numero(ids.length)} votazioni principali{nomeTema ? ` del tema «${nomeTema}»` : ""}.</p>}
    </div>
  );
}
