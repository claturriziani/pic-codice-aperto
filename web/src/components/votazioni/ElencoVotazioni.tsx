"use client";
// Elenco /votazioni (U3): vista iniziale con le votazioni principali dalla più recente, in pagine statiche da 20 righe
// (`children`: righe e navigazione generate in build, leggibili anche senza JavaScript). Filtri nell'URL (tema, ramo,
// tipo, esito, anno) e «Tutte le votazioni»: lavorano nel browser su /dati/votazioni/elenco.json (una riga per votazione,
// soli campi dei filtri) e caricano dai blocchi /dati/votazioni/archivio/NNN.json solo il testo delle righe mostrate
// (mai tutti i blocchi all'apertura). La ricerca per parole cerca nei blocchi già caricati; il testo cercato non va
// nell'URL né ad analytics (doc 12). Righe nel formato unico (RigaVotazione); solo le principali hanno una pagina.
import { SelectBottone } from "../ui/SelectBottone";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState, type ReactNode } from "react";
import { RigaVotazione, type DatiRigaVotazione } from "./RigaVotazione";
import { SegmentedControl } from "../ui/SegmentedControl";
import { MOTIVO, TIPO_VOTAZIONE } from "@/lib/etichette";
import { numero } from "@/lib/format";
import { tracciaCambi } from "@/lib/analytics";

export const NOTA_MOZIONE = "Atto di indirizzo al Governo, non è una legge";
const PASSO = 20;

/** Tipi del filtro «Tipo». Mozioni e immunità sono sezioni dell'export (D-96 D7); gli altri sono `tipo` della votazione. */
const TIPI_PRINCIPALI = [
  { id: "finale", etichetta: "Voti finali" },
  { id: "fiducia", etichetta: "Questioni di fiducia" },
  { id: "sfiducia", etichetta: "Mozioni di sfiducia" },
];
const TIPI_TUTTE = [
  ...TIPI_PRINCIPALI,
  { id: "mozioni", etichetta: "Mozioni" },
  { id: "immunita", etichetta: "Immunità parlamentari" },
  { id: "emendamento", etichetta: "Emendamenti" },
  { id: "articolo", etichetta: "Articoli" },
  { id: "odg", etichetta: "Ordini del giorno" },
  { id: "risoluzione", etichetta: "Risoluzioni" },
  { id: "pregiudiziale", etichetta: "Questioni pregiudiziali" },
  { id: "procedurale", etichetta: "Votazioni procedurali" },
  { id: "altro", etichetta: "Altre votazioni" },
  { id: "verifica_numero_legale", etichetta: "Verifiche del numero legale" },
  { id: "controprova", etichetta: "Controprove" },
];

type Riga = [number, number, string, number, number, number, number, number, number];
interface Elenco { blocchi: { file: string; ramo: "camera" | "senato" }[]; tipi: string[]; temi: string[]; righe: Riga[] }
interface VotazioneArchivio {
  id: string; ramo: "camera" | "senato"; data: string; oggetto: string; oggetto_breve: string; titolo_breve: string | null;
  esito: string | null; fonte: string; fonte_uri: string; voto_segreto: boolean; sezione: string | null; is_principale: boolean;
}

interface Filtri { voti: "principali" | "tutte"; tema: string | null; ramo: string | null; tipo: string | null; esito: string | null; anno: string | null }
const CHIAVI: (keyof Filtri)[] = ["voti", "tema", "ramo", "tipo", "esito", "anno"];

export interface PropsElenco {
  temi: { id: string; nome: string }[];
  anni: string[];
  nPrincipali: number;
  nTutte: number;
  /** Riga di contesto con i conteggi per tipo dell'export (meta.json), mostrata con «Tutte». */
  contesto: string;
  children: ReactNode;
}

export function ElencoVotazioni(props: PropsElenco) {
  const vuoti: Filtri = { voti: "principali", tema: null, ramo: null, tipo: null, esito: null, anno: null };
  return (
    <Suspense fallback={<Vista {...props} filtri={vuoti} imposta={() => {}} />}>
      <ConUrl {...props} />
    </Suspense>
  );
}

function ConUrl(props: PropsElenco) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const filtri: Filtri = {
    voti: params.get("voti") === "tutte" ? "tutte" : "principali",
    tema: params.get("tema"), ramo: ["camera", "senato"].includes(params.get("ramo") ?? "") ? params.get("ramo") : null,
    tipo: params.get("tipo"), esito: ["approvata", "respinta"].includes(params.get("esito") ?? "") ? params.get("esito") : null,
    anno: params.get("anno"),
  };
  const imposta = (cambi: Partial<Filtri>) => {
    tracciaCambi(cambi);
    const nuovo = { ...filtri, ...cambi };
    // un tipo che non esiste tra le principali si toglie tornando alle principali
    if (nuovo.voti === "principali" && nuovo.tipo && !TIPI_PRINCIPALI.some((t) => t.id === nuovo.tipo)) nuovo.tipo = null;
    const p = new URLSearchParams();
    for (const k of CHIAVI) { const v = nuovo[k]; if (v && !(k === "voti" && v === "principali")) p.set(k, v); }
    const q = p.toString();
    // i filtri valgono sull'elenco intero: dalla pagina n si torna a /votazioni/
    const base = pathname.replace(/\/pagina\/\d+\/?$/, "/");
    router.replace(q ? `${base}?${q}` : base, { scroll: false });
  };
  return <Vista {...props} filtri={filtri} imposta={imposta} />;
}

function Select({ id, etichetta, valore, voci, onCambia }: {
  id: string; etichetta: string; valore: string | null; voci: { id: string; etichetta: string }[]; onCambia: (v: string | null) => void;
}) {
  return (
    <label className="filtro" htmlFor={id}>
      <span className="nota">{etichetta}</span>
      <SelectBottone id={id} valore={valore} onCambia={(v) => onCambia(v || null)}>
        <option value="">Tutti</option>
        {voci.map((v) => <option key={v.id} value={v.id}>{v.etichetta}</option>)}
      </SelectBottone>
    </label>
  );
}

function Vista({ temi, anni, nPrincipali, nTutte, contesto, children, filtri, imposta }: PropsElenco & { filtri: Filtri; imposta: (c: Partial<Filtri>) => void }) {
  const attivi = filtri.tema || filtri.ramo || filtri.tipo || filtri.esito || filtri.anno;
  const [cerca, setCerca] = useState("");
  const statica = filtri.voti === "principali" && !attivi && !cerca.trim();
  const tipi = filtri.voti === "tutte" ? TIPI_TUTTE : TIPI_PRINCIPALI;
  return (
    <>
      <div className="flex flex-wrap items-center gap-3" data-controllo-voti="votazioni">
        <SegmentedControl
          etichetta="Votazioni principali o tutte"
          voci={[{ id: "principali", etichetta: `Principali (${numero(nPrincipali)})` }, { id: "tutte", etichetta: `Tutte le votazioni (${numero(nTutte)})` }]}
          valore={filtri.voti} onCambia={(id) => imposta({ voti: id as Filtri["voti"] })}
        />
      </div>
      {filtri.voti === "tutte" && <p className="nota mt-3" data-contesto="true">{contesto}</p>}
      <div className="filtri-votazioni mt-4" role="group" aria-label="Filtri">
        <Select id="f-tema" etichetta="Tema" valore={filtri.tema} onCambia={(v) => imposta({ tema: v })}
          voci={[...temi.map((t) => ({ id: t.id, etichetta: t.nome })), { id: "senza", etichetta: "Senza tema" }]} />
        <Select id="f-ramo" etichetta="Ramo" valore={filtri.ramo} onCambia={(v) => imposta({ ramo: v })}
          voci={[{ id: "camera", etichetta: "Camera" }, { id: "senato", etichetta: "Senato" }]} />
        <Select id="f-tipo" etichetta="Tipo" valore={filtri.tipo} onCambia={(v) => imposta({ tipo: v })} voci={tipi} />
        <Select id="f-esito" etichetta="Esito" valore={filtri.esito} onCambia={(v) => imposta({ esito: v })}
          voci={[{ id: "approvata", etichetta: "Approvata" }, { id: "respinta", etichetta: "Respinta" }]} />
        <Select id="f-anno" etichetta="Anno" valore={filtri.anno} onCambia={(v) => imposta({ anno: v })} voci={anni.map((a) => ({ id: a, etichetta: a }))} />
        <label className="filtro" htmlFor="f-cerca">
          <span className="nota">Cerca nel titolo e nell’oggetto</span>
          <input id="f-cerca" type="search" className="campo-v3" value={cerca} onChange={(e) => setCerca(e.target.value)} autoComplete="off" />
        </label>
      </div>
      {attivi && <p className="mt-3"><button type="button" className="link nota nota-bottone" onClick={() => imposta({ tema: null, ramo: null, tipo: null, esito: null, anno: null })}>Togli i filtri</button></p>}
      {statica ? <div className="mt-6" data-elenco="statico">{children}</div> : <Filtrato filtri={filtri} cerca={cerca} temi={temi} />}
    </>
  );
}

let elencoPromessa: Promise<Elenco> | null = null;
const caricaElenco = () => (elencoPromessa ??= fetch("/dati/votazioni/elenco.json").then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); }));
const blocchiCache = new Map<number, Promise<VotazioneArchivio[]>>();
const caricaBlocco = (b: number, file: string) => {
  if (!blocchiCache.has(b)) blocchiCache.set(b, fetch(file).then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); }).then((x) => x.votazioni));
  return blocchiCache.get(b)!;
};

function rigaDa(v: VotazioneArchivio, tema: string | null, temaNome: string | null, tipo: string | null): DatiRigaVotazione {
  return {
    id: v.id, ramo: v.ramo, data: v.data, titolo: v.titolo_breve, oggetto: v.oggetto, oggettoBreve: v.oggetto_breve,
    esito: v.esito === "approvata" || v.esito === "respinta" ? v.esito : null, fonteUri: v.fonte_uri, openpolis: v.fonte === "openpolis",
    testoVotoSegreto: v.voto_segreto ? MOTIVO.voto_segreto ?? null : null, conPagina: v.is_principale,
    notaTipo: v.sezione === "mozione" ? NOTA_MOZIONE : null,
    tema, temaNome, tipo: tipo ? TIPO_VOTAZIONE[tipo] ?? null : null,
  };
}

function Filtrato({ filtri, cerca, temi }: { filtri: Filtri; cerca: string; temi: { id: string; nome: string }[] }) {
  const [elenco, setElenco] = useState<Elenco | null>(null);
  const [errore, setErrore] = useState(false);
  const [limite, setLimite] = useState(PASSO);
  const [blocchi, setBlocchi] = useState<Map<number, VotazioneArchivio[]>>(new Map());
  useEffect(() => { caricaElenco().then(setElenco, () => setErrore(true)); }, []);
  useEffect(() => { setLimite(PASSO); }, [filtri.voti, filtri.tema, filtri.ramo, filtri.tipo, filtri.esito, filtri.anno, cerca]);

  const selezionate = useMemo(() => {
    if (!elenco) return [];
    const tipo = filtri.tipo;
    const iTipo = tipo ? elenco.tipi.indexOf(tipo) : -2;
    const iMozione = elenco.tipi.indexOf("mozione");
    const iTema = filtri.tema && filtri.tema !== "senza" ? elenco.temi.indexOf(filtri.tema) : -2;
    const esito = filtri.esito === "approvata" ? 1 : filtri.esito === "respinta" ? 2 : 0;
    return elenco.righe.filter((r) => {
      if (filtri.voti === "principali" && r[8] !== 1) return false;
      if (filtri.ramo && elenco.blocchi[r[0]].ramo !== filtri.ramo) return false;
      if (filtri.anno && !r[2].startsWith(filtri.anno)) return false;
      if (esito && r[4] !== esito) return false;
      if (filtri.tema === "senza" ? r[5] !== -1 : filtri.tema && r[5] !== iTema) return false;
      if (tipo === "mozioni") return r[6] === 1 || r[3] === iMozione;
      if (tipo === "immunita") return r[6] === 2;
      if (tipo && r[3] !== iTipo) return false;
      return true;
    }).sort((a, b) => b[2].localeCompare(a[2]) || a[0] - b[0] || b[1] - a[1]);
  }, [elenco, filtri.voti, filtri.ramo, filtri.anno, filtri.esito, filtri.tema, filtri.tipo]);

  const parole = cerca.trim().toLowerCase();
  const testo = (r: Riga) => { const v = blocchi.get(r[0])?.[r[1]]; return v ? `${v.titolo_breve ?? ""} ${v.oggetto}`.toLowerCase() : null; };
  const cercate = parole ? selezionate.filter((r) => testo(r)?.includes(parole)) : selezionate;
  const daCaricareRicerca = parole ? [...new Set(selezionate.filter((r) => !blocchi.has(r[0])).map((r) => r[0]))] : [];
  const mostrate = cercate.slice(0, limite);
  const servono = [...new Set(mostrate.map((r) => r[0]))].filter((b) => !blocchi.has(b));

  const carica = (lista: number[]) => {
    if (!elenco || !lista.length) return;
    Promise.all(lista.map((b) => caricaBlocco(b, elenco.blocchi[b].file).then((v) => [b, v] as const)))
      .then((coppie) => setBlocchi((m) => { const n = new Map(m); for (const [b, v] of coppie) n.set(b, v); return n; }), () => setErrore(true));
  };
  useEffect(() => { carica(servono); }, [servono.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps

  if (errore) return <p className="vuoto piccolo mt-6">Non è stato possibile caricare l’elenco delle votazioni. Riprova più tardi.</p>;
  if (!elenco) return <p className="nota mt-6" aria-live="polite">Caricamento dell’elenco…</p>;
  return (
    <div className="mt-6" data-elenco="filtrato" data-n={cercate.length}>
      <p className="piccolo" aria-live="polite">
        <strong className="cifre">{numero(cercate.length)}</strong> {cercate.length === 1 ? "votazione" : "votazioni"}{parole ? " trovate" : ""}, dalla più recente
        {parole && daCaricareRicerca.length > 0 && <> · la ricerca riguarda le votazioni già caricate: <button type="button" className="link nota-bottone" onClick={() => carica(daCaricareRicerca)}>cerca in tutte le {numero(selezionate.length)} votazioni del filtro</button></>}
      </p>
      {mostrate.length === 0 ? <p className="vuoto piccolo mt-4">Nessuna votazione con questi filtri.</p> : (
        <div className="elenco-righe mt-4">
          {mostrate.map((r) => {
            const v = blocchi.get(r[0])?.[r[1]];
            const tema = r[5] >= 0 ? elenco.temi[r[5]] ?? null : null;
            return v ? <RigaVotazione key={v.id} v={rigaDa(v, tema, temi.find((t) => t.id === tema)?.nome ?? null, elenco.tipi[r[3]] ?? null)} oggettoPrima={!v.is_principale} variante="elenco" /> : <p key={`${r[0]}-${r[1]}`} className="nota riga-vot">Caricamento…</p>;
          })}
        </div>
      )}
      {cercate.length > limite && (
        <p className="mt-4"><button type="button" className="pillola" onClick={() => setLimite((l) => l + PASSO)}>Mostra altre {numero(Math.min(PASSO, cercate.length - limite))}</button></p>
      )}
    </div>
  );
}
