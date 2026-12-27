"use client";
// Sezione «Votazioni» della pagina del gruppo (U2b): votazioni principali (vista iniziale, nei dati della pagina) o tutte
// le votazioni (file a blocchi caricati solo su richiesta da /dati/), filtro per tema nell'URL (?tema=) e interruttore
// ?voti=tutte. Ogni riga nel formato unico (D-92 (c)) con la posizione del gruppo e, se diverso da quello di oggi, il nome
// del gruppo alla data del voto. Il numero di votazioni è sempre scritto (D-67). Nessuna metrica ricalcolata (B10).
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import type { BloccoCatalogo, DenominazioneAllaData, Posizione, PosizioniGruppoTutte } from "@/types/data";
import type { VotazioneGruppo } from "@/lib/gruppi";
import { RigaVotazione } from "../votazioni/RigaVotazione";
import { LegendaPosizioni, SEGMENTI_VOTAZIONE, VoteBar } from "../data/PositionBar";
import { ControlloVoti } from "../Controlli";
import { SelettoreTema, useTemaUrl } from "../SelettoreTema";
import { EmptyState } from "../ui/EmptyState";
import { leggiVotiDaUrl } from "@/lib/ramo";
import { numero } from "@/lib/format";

/** Righe mostrate a ogni passo («Mostra altre») nella pagina del partito. */
export const PASSO = 50;
/** Pagine del gruppo e del partito: 7 votazioni alla volta, così si vedono le sezioni sotto (redazione, 17/11/2026, D-149). */
export const PASSO_GRUPPO = 7;
const CODICI: Record<string, Posizione> = { F: "favorevole", C: "contrario", A: "astenuto", D: "diviso", N: "non_votante", S: "assente" };
const ESITO = { a: "approvata", r: "respinta" } as const;

export interface DatiVotazioniGruppo {
  gruppoId: string;
  ramo: "camera" | "senato";
  oggi: string;
  oggiNome: string;
  /** Nome breve di oggi: il nome alla data non si ripete se coincide (D-110). */
  oggiBreve?: string;
  denominazioni: DenominazioneAllaData[];
  temi: { id: string; nome: string }[];
  principali: VotazioneGruppo[];
  nTutte: number;
  nTutteTema: Record<string, number>;
  filePosizioni: string | null;
  openpolis: string[];
  /** Righe mostrate all'inizio e a ogni «Mostra altre» (PASSO di default; PASSO_GRUPPO nella pagina del gruppo). */
  passo?: number;
  /** Soggetto delle posizioni (U4: la pagina del partito riusa il componente): «del gruppo» di default. */
  delSoggetto?: string;
}

/** Nome del gruppo alla data (lib/gruppi.ts → denominazioneAl, stessa regola dell'export). */
function nomeAl(den: DenominazioneAllaData[], d: string, oggi: string): DenominazioneAllaData | null {
  if (d >= oggi) return null;
  const dentro = den.filter((p) => p.data_inizio !== null && p.data_inizio <= d && (p.data_fine === null || p.data_fine >= d));
  return dentro.length ? dentro[dentro.length - 1] : null;
}

const plurale = (n: number, uno: string, molti: string) => `${numero(n)} ${n === 1 ? uno : molti}`;

interface StatoTutte { righe: VotazioneGruppo[]; caricati: number; totaleBlocchi: number | null; errore: string | null; inCorso: boolean }

function Interna(p: DatiVotazioniGruppo) {
  const params = useSearchParams();
  const voti = p.filePosizioni ? leggiVotiDaUrl(params.get("voti")) : "principali";
  const [tema, cambiaTema] = useTemaUrl(p.temi, "votazioni");
  const passo = p.passo ?? PASSO;
  const [mostrate, setMostrate] = useState(passo);
  const [tutte, setTutte] = useState<StatoTutte>({ righe: [], caricati: 0, totaleBlocchi: null, errore: null, inCorso: false });
  const posizioni = useRef<PosizioniGruppoTutte | null>(null);
  // il caricamento di un blocco non si annulla quando cambia «inCorso» (che cambia proprio per il caricamento): solo all'uscita dalla pagina
  const montato = useRef(true);
  useEffect(() => () => { montato.current = false; }, []);

  useEffect(() => setMostrate(passo), [voti, tema, passo]);

  const filtrate = useMemo(() => {
    const base = voti === "tutte" ? tutte.righe : p.principali;
    return tema ? base.filter((v) => v.tema === tema) : base;
  }, [voti, tutte.righe, p.principali, tema]);

  // «Tutte»: carica i blocchi del catalogo uno alla volta finché ci sono righe da mostrare o i blocchi finiscono
  const servono = voti === "tutte" && !tutte.inCorso && !tutte.errore && (tutte.totaleBlocchi === null || tutte.caricati < tutte.totaleBlocchi) && filtrate.length < mostrate;
  useEffect(() => {
    if (!servono || !p.filePosizioni) return;
    setTutte((s) => ({ ...s, inCorso: true }));
    (async () => {
      try {
        if (!posizioni.current) {
          const r = await fetch(`/dati/${p.filePosizioni}`);
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          posizioni.current = (await r.json()) as PosizioniGruppoTutte;
        }
        const pos = posizioni.current;
        const n = tutte.caricati;
        const r = await fetch(`/dati/${pos.file_catalogo[n]}`);
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const b = (await r.json()) as BloccoCatalogo;
        const op = new Set(p.openpolis);
        const nuove: VotazioneGruppo[] = [];
        b.votazioni.forEach((v, j) => {
          const c = pos.posizioni[b.da_indice + j];
          const valore = CODICI[c];
          if (!valore) return; // «-» fuori dal periodo del gruppo, «M» posizione non calcolata: non sono votazioni con una posizione
          const alla = nomeAl(p.denominazioni, v.d, p.oggi);
          nuove.push({
            id: v.i, ramo: p.ramo, data: v.d, titolo: v.k === null ? null : b.titoli[v.k], oggetto: v.o, oggettoBreve: v.o,
            esito: v.e ? ESITO[v.e] : null, fonteUri: v.u, openpolis: op.has(v.i), conPagina: v.p, tema: v.t, posizione: valore,
            nomeAllaData: alla && alla.nome !== p.oggiNome && (alla.nome_breve ?? alla.nome) !== p.oggiBreve ? alla.nome_breve ?? alla.nome : null,
          });
        });
        if (montato.current) setTutte((s) => ({ righe: [...s.righe, ...nuove], caricati: s.caricati + 1, totaleBlocchi: pos.file_catalogo.length, errore: null, inCorso: false }));
      } catch (e) {
        if (montato.current) setTutte((s) => ({ ...s, inCorso: false, errore: (e as Error).message }));
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [servono]);

  const nomeTema = tema ? p.temi.find((t) => t.id === tema)!.nome : null;
  const totale = voti === "tutte"
    ? (tema ? p.nTutteTema[tema] ?? 0 : p.nTutte)
    : filtrate.length;
  const completo = voti === "principali" || (tutte.totaleBlocchi !== null && tutte.caricati >= tutte.totaleBlocchi);
  const visibili = filtrate.slice(0, mostrate);
  const quali = voti === "tutte" ? ["votazione", "votazioni"] : ["votazione principale", "votazioni principali"];

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-3" data-voti={voti} data-tema={tema ?? ""}>
        {p.filePosizioni && <ControlloVoti />}
        <SelettoreTema temi={p.temi} valore={tema} onCambia={cambiaTema} />
      </div>
      <LegendaVoti />
      {!p.filePosizioni && <p className="nota mb-4">Le posizioni {p.delSoggetto ?? "del gruppo"} su tutte le votazioni non sono nei dati di questa pagina.</p>}
      <p className="nota mb-3 cifre" aria-live="polite" data-totale={totale}>
        {plurale(totale, quali[0], quali[1])} con una posizione {p.delSoggetto ?? "del gruppo"}{nomeTema ? `, tema «${nomeTema}»` : ""}{tema === null ? ", tutti i temi e le votazioni senza tema" : ""}, dalla più recente.
      </p>
      {tutte.errore && voti === "tutte" && <EmptyState motivo={`Impossibile caricare le votazioni (${tutte.errore}). Riprova più tardi.`} />}
      {visibili.length === 0 && completo && !tutte.errore ? (
        <EmptyState motivo={`Nessuna ${quali[0]} con una posizione ${p.delSoggetto ?? "del gruppo"}${nomeTema ? ` nel tema «${nomeTema}»` : ""}.`} />
      ) : (
        <ol className="elenco-vot" data-righe={visibili.length}>
          {visibili.map((v) => (
            <li key={v.id}><Riga v={v} delSoggetto={p.delSoggetto} /></li>
          ))}
        </ol>
      )}
      {(tutte.inCorso && voti === "tutte") && <p className="nota mt-3" role="status">Caricamento delle votazioni…</p>}
      {(filtrate.length > mostrate || (!completo && !tutte.errore)) && (
        <p className="mt-4">
          <button type="button" className="btn-secondario" onClick={() => setMostrate((m) => m + passo)} disabled={tutte.inCorso && voti === "tutte"}>
            Mostra altre {numero(passo)}
          </button>
        </p>
      )}
    </>
  );
}

/** Riga con la posizione del soggetto e, per le votazioni principali, la barra dei voti dei suoi membri (A2). */
function Riga({ v, delSoggetto }: { v: VotazioneGruppo; delSoggetto?: string }) {
  const chi = delSoggetto ?? "del gruppo";
  return (
    <RigaVotazione v={v} posizione={{ valore: v.posizione, nomeAllaData: v.nomeAllaData, etichetta: delSoggetto ? `Posizione ${delSoggetto}` : undefined }}
      barra={v.conteggi ? <VoteBar conteggi={v.conteggi} etichetta={`Voti dei parlamentari ${chi}`} /> : null} />
  );
}

/** Legenda dei colori della barra dei voti (solo colori di voto, ognuno con l'etichetta). */
export function LegendaVoti() {
  return <LegendaPosizioni className="mt-2 mb-6" segmenti={SEGMENTI_VOTAZIONE} />;
}

/** Nell'HTML statico (Suspense) c'è la vista iniziale: votazioni principali di tutti i temi, prime righe. */
export function VotazioniGruppo(p: DatiVotazioniGruppo) {
  return <Suspense fallback={<Statico {...p} />}><Interna {...p} /></Suspense>;
}

function Statico(p: DatiVotazioniGruppo) {
  const visibili = p.principali.slice(0, p.passo ?? PASSO);
  return (
    <>
      <LegendaVoti />
      <p className="nota mb-3 cifre" data-totale={p.principali.length}>{plurale(p.principali.length, "votazione principale", "votazioni principali")} con una posizione {p.delSoggetto ?? "del gruppo"}, tutti i temi e le votazioni senza tema, dalla più recente.</p>
      <ol className="elenco-vot" data-righe={visibili.length}>
        {visibili.map((v) => <li key={v.id}><Riga v={v} delSoggetto={p.delSoggetto} /></li>)}
      </ol>
    </>
  );
}
