"use client";
// Parte interattiva della pagina della votazione (U3, D-92 (d); D-114 supera in parte D-107): emiciclo colorato per voto con
// accanto (o sotto) la tabella dei dati sempre aperta; sotto l'emiciclo i bottoni dei gruppi, come nella home; il gruppo
// scelto resta acceso nell'emiciclo e sotto si apre il suo dettaglio (conteggi e parlamentari con il voto); barre per gruppo
// con i conteggi, il cui nome apre lo stesso dettaglio. Niente vista per partiti.
// Stato nell'URL: ?gruppo=<id>, &voto=<espressione>. L'HTML statico ha la vista iniziale completa (emiciclo, tabella,
// bottoni, barre): l'URL si legge dopo l'idratazione.
// Colori dei punti e delle barre: solo token di voto (--vote-*); nessun colore di gruppo o di partito (CLAUDE.md, regola 8).
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Angolari, TestoSelezione } from "@/components/ui/Angolari";
import { Suspense, useEffect, useMemo, useRef, useState, type PointerEvent as EventoPuntatore, type ReactNode } from "react";
import type { ConteggiSoggetto, SoggettoVoto, VotiCompatti } from "@/lib/votazioni";
import { disponiSeggi } from "@/lib/emiciclo";
import { numero } from "@/lib/format";
import { POSIZIONE } from "@/lib/etichette";
import { hrefParlamentare } from "@/lib/rotte";
import { movimentoRidotto } from "@/lib/useInVista";
import { LegendaPosizioni, PositionBar, SEGMENTI_VOTAZIONE } from "../data/PositionBar";
import { tracciaCambi } from "@/lib/analytics";

/** Espressioni nell'ordine dei punti dentro ogni gruppo e della legenda. Etichette come nel doc 04 (§Espressioni di voto). */
export const ESPRESSIONI: { codice: string; id: string; uno: string; molti: string; corto: string }[] = [
  { codice: "f", id: "favorevole", uno: "Favorevole", molti: "Favorevoli", corto: "Favorevoli" },
  { codice: "a", id: "astenuto", uno: "Astenuto", molti: "Astenuti", corto: "Astenuti" },
  { codice: "c", id: "contrario", uno: "Contrario", molti: "Contrari", corto: "Contrari" },
  { codice: "n", id: "non_votante", uno: "Presente, non ha votato", molti: "Presenti, non hanno votato", corto: "Non votanti" },
  { codice: "p", id: "presidente", uno: "Presiede la seduta, senza voto", molti: "Presiede la seduta, senza voto", corto: "Presiede" },
  { codice: "s", id: "assente", uno: "Assente", molti: "Assenti", corto: "Assenti" },
  { codice: "m", id: "missione", uno: "In missione", molti: "In missione", corto: "In missione" },
];
/** Conteggi del gruppo (posizioni_gruppi dell'export) nell'ordine del dettaglio (D-114), con il codice del bollino di voto. */
const CONTEGGI_DETTAGLIO: { campo: keyof ConteggiSoggetto; codice: string }[] = [
  { campo: "favorevoli", codice: "f" }, { campo: "contrari", codice: "c" }, { campo: "astenuti", codice: "a" },
  { campo: "non_votanti", codice: "n" }, { campo: "assenti", codice: "s" }, { campo: "missione", codice: "m" },
];
const PER_CODICE = new Map(ESPRESSIONI.map((e) => [e.codice, e]));
const PER_ID = new Map(ESPRESSIONI.map((e) => [e.id, e]));
/** Posizione del gruppo → codice del voto con cui si confronta (doc 04, §Allineamento al gruppo: solo F, C, A). */
const CODICE_POSIZIONE: Record<string, string> = { favorevole: "f", contrario: "c", astenuto: "a" };

/** Soggetto nelle props del componente: senza i campi che servono solo alla build. */
export type SoggettoClient = Omit<SoggettoVoto, "sigla" | "nMembri">;
/** Voto decodificato: espressione, indice del gruppo (-1 senza gruppo), indice della persona, presidente di turno. */
interface V { e: string; g: number; p: number; pt: boolean }

/** Decodifica la stringa compatta dei voti (lib/votazioni.ts, VotiCompatti). */
export function decodificaVoti(v: VotiCompatti): V[] {
  const pt = new Set(v.presidentiTurno);
  const out: V[] = [];
  for (let k = 0, i = 0; k < v.codici.length; k += 4, i++) {
    out.push({ e: v.codici[k], g: v.codici[k + 1] === "-" ? -1 : v.codici.charCodeAt(k + 1) - 48, p: parseInt(v.codici.slice(k + 2, k + 4), 36), pt: pt.has(i) });
  }
  return out;
}

interface Nomi { ids: string[]; nomi: string[] }
let nomiPromessa: Promise<Nomi> | null = null;
/** Id e nomi dei parlamentari (stesso ordine di parlamentari/index.json), caricati una volta quando si apre un elenco. */
function useNomi(attivo: boolean): Nomi | null | "errore" {
  const [nomi, setNomi] = useState<Nomi | null | "errore">(null);
  useEffect(() => {
    if (!attivo || nomi) return;
    nomiPromessa ??= fetch("/dati/parlamentari/nomi.json").then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); }).then((x) => ({ ids: x.ids, nomi: x.nomi }));
    nomiPromessa.then(setNomi, () => { nomiPromessa = null; setNomi("errore"); });
  }, [attivo, nomi]);
  return nomi;
}

export interface PropsVoto {
  ramo: "camera" | "senato";
  gruppi: SoggettoClient[];
  voti: VotiCompatti | null;
  /** Indici di `gruppi` nell'ordine dell'emiciclo (come nella home). */
  ordine: number[];
  /**
   * Sezioni della pagina (A2, v3.1 §9.1): se ci sono, il componente scrive due <section>: «02 Come hanno votato» (testa,
   * emiciclo, «Scegli un gruppo», dettaglio, `nota02`) e «03 Per gruppo» (testa, barre, `nota03`). Lo stato condiviso
   * (gruppo scelto) resta in un solo componente.
   */
  sezioni?: { testa02: ReactNode; nota02?: ReactNode; testa03: ReactNode; nota03?: ReactNode };
}

interface Stato { gruppo: string | null; voto: string | null }
const PREDEFINITO: Stato = { gruppo: null, voto: null };

/** Il voto della persona è diverso dalla posizione del gruppo (stesse regole dell'allineamento, doc 04). */
export function votoDiverso(codice: string, posizione: string | null): boolean {
  const g = posizione ? CODICE_POSIZIONE[posizione] : undefined;
  return g !== undefined && CODICE_POSIZIONE[PER_CODICE.get(codice)?.id ?? ""] !== undefined && codice !== g;
}

export function VotoInterattivo(props: PropsVoto) {
  return (
    <Suspense fallback={<Vista {...props} stato={PREDEFINITO} imposta={() => {}} />}>
      <VistaConUrl {...props} />
    </Suspense>
  );
}

function VistaConUrl(props: PropsVoto) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const gruppo = params.get("gruppo");
  const stato: Stato = {
    gruppo: gruppo && props.gruppi.some((g) => g.id === gruppo) ? gruppo : null,
    voto: PER_ID.has(params.get("voto") ?? "") ? params.get("voto") : null,
  };
  const imposta = (cambi: Partial<Stato>) => {
    tracciaCambi(cambi);
    const p = new URLSearchParams(params.toString());
    const nuovo = { ...stato, ...cambi };
    if (nuovo.gruppo) p.set("gruppo", nuovo.gruppo); else p.delete("gruppo");
    if (nuovo.gruppo && nuovo.voto) p.set("voto", nuovo.voto); else p.delete("voto");
    p.delete("soggetti"); // vista per partiti tolta (D-114): un vecchio indirizzo resta valido e mostra i gruppi
    const q = p.toString();
    router.replace(q ? `${pathname}?${q}` : pathname, { scroll: false });
  };
  return <Vista {...props} stato={stato} imposta={imposta} />;
}

const ID_DETTAGLIO = "dettaglio-gruppo";

function Vista({ ramo, gruppi, voti: compatti, ordine, sezioni, stato, imposta }: PropsVoto & { stato: Stato; imposta: (c: Partial<Stato>) => void }) {
  const voti = useMemo(() => (compatti ? decodificaVoti(compatti) : null), [compatti]);
  const scelto = stato.gruppo ? gruppi.findIndex((g) => g.id === stato.gruppo) : -1;
  // anteprima: gruppo acceso dal passaggio del mouse o dal focus (emiciclo o bottone), come nella home (addendum v2 §7)
  const [anteprima, setAnteprima] = useState(-1);
  const acceso = anteprima !== -1 ? anteprima : scelto;
  const alterna = (i: number) => imposta({ gruppo: stato.gruppo === gruppi[i].id ? null : gruppi[i].id, voto: null });
  // il nome nella barra apre il dettaglio (non lo chiude) e lo porta in vista con il focus
  const daBarra = useRef(false);
  const apriDaBarra = (i: number) => {
    daBarra.current = true;
    if (scelto === i) vaiAlDettaglio(); else imposta({ gruppo: gruppi[i].id, voto: null });
  };
  useEffect(() => {
    if (daBarra.current && scelto !== -1) { daBarra.current = false; vaiAlDettaglio(); }
  }, [scelto]);
  const parteVoti = voti && (
    <>
      <div className="voto-griglia">
        <EmicicloVoto ramo={ramo} gruppi={gruppi} voti={voti} ordine={ordine} acceso={acceso} scelto={scelto} onScegli={alterna} onAnteprima={setAnteprima} />
        <TabellaVoti ramo={ramo} gruppi={gruppi} voti={voti} ordine={ordine} />
      </div>
      <BottoniGruppi gruppi={gruppi} voti={voti} ordine={ordine} scelto={scelto} acceso={acceso} onScegli={alterna} onAnteprima={setAnteprima} />
      {scelto !== -1 && (
        <DettaglioGruppo gruppo={gruppi[scelto]} indice={scelto} voti={voti} voto={stato.voto}
          onVoto={(v) => imposta({ voto: v })} onChiudi={() => alterna(scelto)} />
      )}
    </>
  );
  const barre = (
    <>
      <LegendaPosizioni className="mt-4" segmenti={SEGMENTI_VOTAZIONE} />
      <div className="mt-4" data-soggetti="gruppi">
        {gruppi.map((g, i) => (
          <div key={g.id} data-gruppo={g.id} data-scelto={i === scelto}>
            <PositionBar
              nome={g.breve} nomeCompleto={g.nome} conteggi={g.conteggi} segmenti={SEGMENTI_VOTAZIONE} conNumeri
              motivo={g.motivo === "tutti_in_missione" ? POSIZIONE_MOTIVO : null}
              nota={g.breveOggi ? `oggi «${g.breveOggi}»` : undefined}
              azioneNome={voti ? { onClick: () => apriDaBarra(i), premuto: i === scelto, controlla: ID_DETTAGLIO, attributi: { "data-apri-gruppo": g.id } } : undefined}
            />
          </div>
        ))}
      </div>
    </>
  );
  if (sezioni) {
    return (
      <>
        <section className="tema-sezione" aria-labelledby="voti">
          {sezioni.testa02}
          {parteVoti}
          {sezioni.nota02}
        </section>
        <section className="tema-sezione" aria-labelledby="per-gruppo" id="per-soggetto">
          {sezioni.testa03}
          {barre}
          {sezioni.nota03}
        </section>
      </>
    );
  }
  return (
    <>
      {parteVoti}
      <div className="mt-10" id="per-soggetto">
        <h3 className="membri-titolo">Come hanno votato i gruppi</h3>
        {barre}
      </div>
    </>
  );
}

/** Porta il dettaglio del gruppo in vista e gli dà il focus (senza animazione con movimento ridotto). */
function vaiAlDettaglio() {
  const el = document.getElementById(ID_DETTAGLIO);
  if (!el) return;
  el.focus({ preventScroll: true });
  el.scrollIntoView({ behavior: movimentoRidotto() ? "auto" : "smooth", block: "start" });
}

const POSIZIONE_MOTIVO = "Tutti i membri in missione: la posizione non si calcola.";

/** Bollino di un'espressione di voto (token --vote-*, sempre con l'etichetta accanto). */
function Bollino({ codice, lato = 10 }: { codice: string; lato?: number }) {
  return <svg width={lato} height={lato} viewBox="0 0 12 12" aria-hidden="true" className="bollino-voto"><circle className="voto-punto" data-voto={codice} cx="6" cy="6" r={codice === "m" ? 2.6 : 4.6} /></svg>;
}

/* ---------- emiciclo per voto ---------- */

function EmicicloVoto({ ramo, gruppi, voti, ordine, acceso, scelto, onScegli, onAnteprima }: {
  ramo: "camera" | "senato"; gruppi: SoggettoClient[]; voti: V[]; ordine: number[]; acceso: number; scelto: number;
  onScegli: (i: number) => void; onAnteprima: (i: number) => void;
}) {
  const nomeRamo = ramo === "camera" ? "Camera" : "Senato";
  // un punto per voto del file: gruppi nell'ordine della home, dentro il gruppo per espressione; senza gruppo in fondo
  const punti = useMemo(() => {
    const pos = new Map(ordine.map((g, k) => [g, k]));
    const rango = new Map(ESPRESSIONI.map((e, k) => [e.codice, k]));
    return voti.map((v, k) => ({ k, e: v.e, g: v.g }))
      .sort((a, b) => (a.g === -1 ? 999 : pos.get(a.g)!) - (b.g === -1 ? 999 : pos.get(b.g)!) || rango.get(a.e)! - rango.get(b.e)! || a.k - b.k);
  }, [voti, ordine]);
  const disp = useMemo(() => disponiSeggi(voti.length), [voti.length]);
  const conta = useMemo(() => {
    const c = new Map<string, number>();
    for (const v of voti) c.set(v.e, (c.get(v.e) ?? 0) + 1);
    return c;
  }, [voti]);
  const presenti = ESPRESSIONI.filter((e) => conta.get(e.codice));
  const { centro, raggio } = disp;
  const r = +raggio.toFixed(2), rm = +(raggio * 0.55).toFixed(2);
  // gestori sul gruppo dei punti (nessun attributo in più sui 400 cerchi, D-109): l'indice del cerchio dà il gruppo
  const gruppoDi = (e: { target: EventTarget }) => {
    const t = e.target as Element;
    if (t.tagName !== "circle" || !t.parentElement) return -1;
    return punti[Array.prototype.indexOf.call(t.parentElement.children, t)]?.g ?? -1;
  };
  const ultimo = useRef(-1);
  const suPassaggio = (e: EventoPuntatore<SVGGElement>) => {
    if (e.pointerType === "touch") return;
    const g = gruppoDi(e);
    if (g !== ultimo.current) { ultimo.current = g; onAnteprima(g); }
  };
  return (
    <figure className="voto-emiciclo" style={{ margin: 0 }} data-emiciclo-voto={ramo} data-punti={voti.length}>
      <svg
        viewBox={`0 0 ${disp.larghezza} ${disp.altezza}`} role="img" style={{ width: "100%", height: "auto", display: "block" }}
        aria-label={`${nomeRamo}: un punto per ciascuno dei ${numero(voti.length)} parlamentari con un voto registrato in questa votazione, colorato secondo il voto. ${presenti.map((e) => `${e.molti}: ${numero(conta.get(e.codice))}`).join("; ")}. Il dettaglio per gruppo è nella tabella dei dati.`}
      >
        {/* classe sul gruppo e raggio arrotondato: 400 punti per pagina, l'HTML resta leggero (D-109) */}
        <g
          className="voti-punti"
          onPointerOver={suPassaggio}
          onPointerLeave={() => { ultimo.current = -1; onAnteprima(-1); }}
          onClick={(e) => { const g = gruppoDi(e); if (g !== -1) onScegli(g); }}
        >
          {punti.map((p, i) => {
            const s = disp.seggi[i];
            return (
              <circle
                key={p.k} data-voto={p.e} data-gruppo-scelto={acceso === -1 ? undefined : p.g === acceso}
                cx={s.x} cy={s.y} r={p.e === "m" ? rm : r}
              />
            );
          })}
        </g>
        <text className="emiciclo-numero" x={centro.x} y={centro.y - raggio - 2} textAnchor="middle" fontSize={22} aria-hidden="true">{numero(acceso === -1 ? voti.length : voti.filter((v) => v.g === acceso).length)}</text>
        <text className="emiciclo-testo" x={centro.x} y={centro.y + raggio + 7} textAnchor="middle" fontSize={7} aria-hidden="true">{acceso === -1 ? "voti registrati" : `voti · ${gruppi[acceso].breve}`}</text>
      </svg>
      <ul className="posizione-legenda mt-3" aria-label="Legenda dell’emiciclo">
        {presenti.map((e) => (
          <li key={e.codice} data-legenda-voto={e.codice}>
            <Bollino codice={e.codice} lato={12} />
            {e.molti} <span className="cifre">{numero(conta.get(e.codice))}</span>
          </li>
        ))}
      </ul>
      <p className="nota mt-2">Un punto per parlamentare con un voto registrato nel file della votazione, raggruppati per gruppo; la disposizione è illustrativa, non i posti in aula. Il colore indica il voto, non il gruppo.{scelto !== -1 && <> Contornato: {gruppi[scelto].breve}.</>}</p>
    </figure>
  );
}

/* ---------- tabella dei dati (sempre aperta, D-114) ---------- */

function TabellaVoti({ ramo, gruppi, voti, ordine }: { ramo: "camera" | "senato"; gruppi: SoggettoClient[]; voti: V[]; ordine: number[] }) {
  const nomeRamo = ramo === "camera" ? "Camera" : "Senato";
  const presenti = ESPRESSIONI.filter((e) => voti.some((v) => v.e === e.codice));
  return (
    <div className="voto-tabella" data-tabella-voti="true">
      <h3 className="membri-titolo" id="dati-votazione">I dati</h3>
      {/* contenitore scorrevole raggiungibile da tastiera (axe scrollable-region-focusable) */}
      <div className="tabella-scorre mt-2" tabIndex={0} role="region" aria-labelledby="dati-votazione">
        <table className="tabella-dati tabella-voti">
          <caption className="sr-solo">Voti per gruppo e per espressione, {nomeRamo}</caption>
          <thead>
            <tr>
              <th scope="col">Gruppo</th>
              {presenti.map((e) => (
                <th key={e.codice} scope="col" title={e.molti} data-intestazione-voto={e.codice}>
                  <span className="intestazione-voto"><Bollino codice={e.codice} /><span aria-hidden="true">{e.corto}</span><span className="sr-solo">{e.molti}</span></span>
                </th>
              ))}
              <th scope="col">Totale</th>
            </tr>
          </thead>
          <tbody>
            {[...ordine, ...(voti.some((v) => v.g === -1) ? [-1] : [])].map((g) => {
              const del = voti.filter((v) => v.g === g);
              if (!del.length) return null;
              return (
                <tr key={g}>
                  <th scope="row" title={g === -1 ? undefined : gruppi[g].nome}>{g === -1 ? "Nessun gruppo registrato" : gruppi[g].breve}</th>
                  {presenti.map((e) => <td key={e.codice} className="cifre">{numero(del.filter((v) => v.e === e.codice).length)}</td>)}
                  <td className="cifre">{numero(del.length)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/* ---------- bottoni dei gruppi (come la legenda degli emicicli della home, D-114) ---------- */

function BottoniGruppi({ gruppi, voti, ordine, scelto, acceso, onScegli, onAnteprima }: {
  gruppi: SoggettoClient[]; voti: V[]; ordine: number[]; scelto: number; acceso: number;
  onScegli: (i: number) => void; onAnteprima: (i: number) => void;
}) {
  const n = (i: number) => voti.filter((v) => v.g === i).length;
  return (
    <div className="mt-6">
      <h3 className="membri-titolo" id="scegli-gruppo">Scegli un gruppo</h3>
      <ul className="emiciclo-legenda mt-3" aria-labelledby="scegli-gruppo" data-bottoni-gruppi="true">
        {ordine.filter((i) => n(i) > 0).map((i) => {
          const g = gruppi[i];
          const premuto = scelto === i;
          return (
            <li key={g.id}>
              <button
                type="button" className="legenda-voce" aria-pressed={premuto} aria-controls={premuto ? ID_DETTAGLIO : undefined}
                title={g.nome} data-bottone-gruppo={g.id} data-evidenziato={acceso === i ? "true" : undefined}
                onClick={() => onScegli(i)}
                onPointerEnter={(e) => { if (e.pointerType !== "touch") onAnteprima(i); }}
                onPointerLeave={() => onAnteprima(-1)}
                onFocus={() => onAnteprima(i)}
                onBlur={() => onAnteprima(-1)}
              >
                <Angolari />
                <TestoSelezione className="legenda-nome" testo={g.breve} nascosto />
                <TestoSelezione className="cifre" testo={numero(n(i))} nascosto />
                <span className="legenda-spunta" aria-hidden="true">✓</span>
                <span className="sr-solo">{`${g.nome}: ${numero(n(i))} voti registrati`}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/* ---------- dettaglio del gruppo scelto ---------- */

function DettaglioGruppo({ gruppo, indice, voti, voto, onVoto, onChiudi }: {
  gruppo: SoggettoClient; indice: number; voti: V[]; voto: string | null; onVoto: (v: string | null) => void; onChiudi: () => void;
}) {
  const del = voti.filter((v) => v.g === indice);
  const diversi = del.filter((v) => votoDiverso(v.e, gruppo.posizione)).length;
  return (
    <section id={ID_DETTAGLIO} tabIndex={-1} className="elenco-gruppo dettaglio-gruppo" aria-labelledby="dettaglio-gruppo-titolo" data-elenco-gruppo={gruppo.id}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id="dettaglio-gruppo-titolo" className="dettaglio-gruppo-nome" title={gruppo.nome}>
          {gruppo.breve}<span className="sr-solo"> ({gruppo.nome})</span>
        </h3>
        <button type="button" className="link nota nota-bottone" onClick={onChiudi}>Chiudi il dettaglio</button>
      </div>
      <p className="nota mt-1">
        <span className="cifre">{numero(del.length)}</span> parlamentari con un voto registrato
        {gruppo.posizione && <> · posizione del gruppo: <strong>{POSIZIONE[gruppo.posizione]}</strong></>}
        {diversi > 0 && <> · <span className="cifre">{numero(diversi)}</span> {diversi === 1 ? "voto diverso" : "voti diversi"} dal gruppo</>}
        {gruppo.breveOggi && <> · oggi «{gruppo.breveOggi}»</>}
        {gruppo.href && <> · <a className="link" href={gruppo.href} data-pagina-gruppo="true">Pagina del gruppo →</a></>}
      </p>
      <ul className="conteggi-gruppo mt-3" aria-label={`Conteggi del gruppo ${gruppo.nome}`}>
        {CONTEGGI_DETTAGLIO.map(({ campo, codice }) => (
          <li key={campo} data-conteggio-gruppo={codice}>
            <Bollino codice={codice} lato={12} />
            <span>{PER_CODICE.get(codice)!.molti}</span> <span className="cifre">{numero(gruppo.conteggi[campo] ?? 0)}</span>
          </li>
        ))}
      </ul>
      <ElencoGruppo gruppo={gruppo} indice={indice} voti={voti} voto={voto} onVoto={onVoto} />
    </section>
  );
}

/* ---------- elenco dei parlamentari del gruppo ---------- */

function ElencoGruppo({ gruppo, indice, voti, voto, onVoto }: {
  gruppo: SoggettoClient; indice: number; voti: V[]; voto: string | null; onVoto: (v: string | null) => void;
}) {
  const [cerca, setCerca] = useState("");
  const caricati = useNomi(true);
  const nomi = caricati && caricati !== "errore" ? caricati.nomi : null;
  const ids = caricati && caricati !== "errore" ? caricati.ids : null;
  const nome = (v: V) => nomi?.[v.p] ?? "";
  // il nome porta al profilo quando la pagina esiste (B7, U4)
  const href = (v: V) => (ids?.[v.p] ? hrefParlamentare(ids[v.p]) : null);
  const del = useMemo(() => voti.filter((v) => v.g === indice)
    .sort((a, b) => (nomi ? nomi[a.p].localeCompare(nomi[b.p], "it", { sensitivity: "base" }) : a.p - b.p)), [voti, indice, nomi]);
  const codice = voto ? PER_ID.get(voto)?.codice ?? null : null;
  const norm = (s: string) => s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
  const visibili = del.filter((v) => (!codice || v.e === codice) && (!cerca || norm(nome(v)).includes(norm(cerca))));
  const espressioni = ESPRESSIONI.filter((e) => del.some((v) => v.e === e.codice));
  return (
    <div className="mt-4" aria-label={`Parlamentari del gruppo ${gruppo.nome} e loro voto`} role="group" data-elenco-nominale={gruppo.id}>
      <h4 className="membri-titolo">Parlamentari e voti</h4>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <label className="nota" htmlFor="cerca-nome">Cerca un nome</label>
        <input id="cerca-nome" type="search" className="campo-v3" value={cerca} onChange={(e) => setCerca(e.target.value)} autoComplete="off" />
      </div>
      <div role="group" aria-label="Filtra per voto" className="mt-3 flex flex-wrap gap-2">
        <button type="button" className="pillola" aria-pressed={!codice} onClick={() => onVoto(null)}><Angolari /><TestoSelezione testo="Tutti" /></button>
        {espressioni.map((e) => (
          <button key={e.codice} type="button" className="pillola" aria-pressed={codice === e.codice} onClick={() => onVoto(codice === e.codice ? null : e.id)}>
            <Angolari /><TestoSelezione testo={e.molti} /> <TestoSelezione className="cifre" testo={numero(del.filter((v) => v.e === e.codice).length)} />
          </button>
        ))}
      </div>
      <p className="sr-solo" aria-live="polite">{numero(visibili.length)} parlamentari nell’elenco</p>
      {caricati === "errore" ? <p className="vuoto piccolo mt-3">Non è stato possibile caricare i nomi dei parlamentari. Riprova più tardi.</p> : !nomi ? <p className="nota mt-3" aria-live="polite">Caricamento dei nomi…</p> : visibili.length ? (
        // 32 px tra i bottoni dei voti e l'elenco (richiesta della redazione del 17/11, D-148): prima era troppo attaccato
        <ul className="elenco-voti mt-8">
          {visibili.map((v) => {
            const e = PER_CODICE.get(v.e)!;
            const diverso = votoDiverso(v.e, gruppo.posizione);
            return (
              <li key={v.p} data-voto={v.e} data-diverso={diverso || undefined}>
                <span className="elenco-voti-nome">{href(v) ? <a className="link" href={href(v)!}>{nome(v)}</a> : nome(v)}</span>
                <span className="elenco-voti-voto">
                  <Bollino codice={v.e} />
                  {e.uno}
                  {v.pt && <span className="etichetta-piccola">Presidente di turno</span>}
                  {diverso && <span className="etichetta-piccola" data-voto-diverso="true">Voto diverso dal gruppo</span>}
                </span>
              </li>
            );
          })}
        </ul>
      ) : <p className="nota mt-3">Nessun parlamentare con questi criteri.</p>}
    </div>
  );
}
