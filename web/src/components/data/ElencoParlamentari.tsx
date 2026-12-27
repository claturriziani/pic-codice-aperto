"use client";
// Elenco /parlamentari (T3.2, U4): selettore Camera / Senato come /gruppi (?ramo=senato, Camera di default, D-114), filtri
// per gruppo (?gruppo=, nomi brevi leggibili), partito (?partito=) e mandato (?stato=in-carica|cessati), ricerca nella
// tabella. Con ?gruppo= senza ?ramo= il ramo è quello del gruppo. Il nome porta al profilo se la pagina esiste (B7).
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState } from "react";
import type { Motivo, Ramo } from "@/types/data";
import { DataTable, type Colonna } from "../ui/DataTable";
import { SegmentedControl } from "../ui/SegmentedControl";
import { SelectBottone } from "../ui/SelectBottone";
import { hrefParlamentare } from "@/lib/rotte";
import { FotoParlamentare } from "../FotoParlamentare";
import { DATO_NON_DISPONIBILE, data, numero, percentuale } from "@/lib/format";
import { MOTIVO } from "@/lib/etichette";
import { tracciaCambi } from "@/lib/analytics";

export interface RigaParlamentare {
  id: string;
  nome: string;
  cognome: string;
  /** Nome proprio (per le iniziali al posto della foto). */
  nome_proprio: string;
  /** Foto ufficiale (D-150, lib/foto.ts); null = iniziali. */
  foto: string | null;
  rami: Ramo[];
  in_carica: boolean;
  data_fine_mandato: string | null;
  gruppo_id: string | null;
  /** Nome breve leggibile del gruppo (D-97 (5)); il nome ufficiale nel title. */
  gruppo: string | null;
  gruppo_nome: string | null;
  partito_id: string | null;
  partito: string | null;
  pct_presenza: number | null;
  motivo: Motivo | null;
  /** pct_presenza nullo perché tutte le votazioni del mandato sono in missione (letto dai conteggi). */
  sempre_in_missione: boolean;
}
export interface VoceFiltro { id: string; nome: string; ramo?: Ramo }

const VOCI_RAMO: { id: Ramo; etichetta: string }[] = [{ id: "camera", etichetta: "Camera" }, { id: "senato", etichetta: "Senato" }];
const STATI = [{ id: "in-carica", etichetta: "In carica" }, { id: "cessati", etichetta: "Cessati" }];

const COLONNE: Colonna<RigaParlamentare>[] = [
  // il nome diventa un collegamento solo quando il profilo esiste (B7, lib/rotte.ts)
  { id: "nome", intestazione: "Nome", valore: (r) => r.nome, cella: (r) => {
    const href = hrefParlamentare(r.id);
    return (
      <span className="elenco-persona">
        <FotoParlamentare nome={r.nome_proprio} cognome={r.cognome} url={r.foto} classeIniziali="membro-iniziali" classeFoto="membro-foto" lazy />
        <span className="elenco-persona-testo">
          {href ? <Link className="link" href={href}>{r.nome}</Link> : r.nome}
          {/* sotto i 768 px il gruppo va sotto il nome, che così usa tutta la larghezza (D-172); da 768 px ha la sua colonna */}
          <span className="elenco-persona-gruppo" title={r.gruppo_nome ?? undefined}>{r.gruppo ?? DATO_NON_DISPONIBILE}</span>
        </span>
      </span>
    );
  } },
  { id: "stato", intestazione: "Mandato", soloDesktop: true, valore: (r) => (r.in_carica ? "In carica" : `Cessato${r.data_fine_mandato ? ` il ${data(r.data_fine_mandato)}` : ""}`) },
  { id: "gruppo", intestazione: "Gruppo", soloDesktop: true, valore: (r) => r.gruppo, cella: (r) => (r.gruppo ? <span title={r.gruppo_nome ?? undefined}>{r.gruppo}</span> : <span className="vuoto">{DATO_NON_DISPONIBILE}</span>) },
  { id: "partito", intestazione: "Partito", soloDesktop: true, valore: (r) => r.partito },
  {
    id: "presenza", intestazione: "Presenza", numerica: true, valore: (r) => r.pct_presenza,
    cella: (r) => (r.pct_presenza === null
      ? r.sempre_in_missione
        ? <span className="relative"><span aria-hidden="true">In missione</span><span className="sr-solo">Sempre in missione nelle votazioni del mandato</span></span>
        : <span className="vuoto">{DATO_NON_DISPONIBILE}{r.motivo && MOTIVO[r.motivo] ? <span className="nota block">{MOTIVO[r.motivo]}</span> : null}</span>
      : <span className="num-font">{percentuale(r.pct_presenza)}</span>),
  },
];

interface Filtri { ramo: Ramo; gruppo: string | null; partito: string | null; stato: string | null }
interface Props { righe: RigaParlamentare[]; gruppi: VoceFiltro[]; partiti: VoceFiltro[] }

function Select({ id, etichetta, valore, voci, onCambia }: { id: string; etichetta: string; valore: string | null; voci: { id: string; etichetta: string }[]; onCambia: (v: string | null) => void }) {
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

function Elenco({ righe, gruppi, partiti, filtri, imposta }: Props & { filtri: Filtri; imposta: (c: Partial<Filtri>) => void }) {
  const { ramo, gruppo, partito, stato } = filtri;
  const delRamo = useMemo(() => righe.filter((r) => r.rami.includes(ramo)), [righe, ramo]);
  const filtrate = useMemo(() => delRamo.filter((r) => (!gruppo || r.gruppo_id === gruppo) && (!partito || r.partito_id === partito)
    && (!stato || (stato === "in-carica" ? r.in_carica : !r.in_carica))), [delRamo, gruppo, partito, stato]);
  const [testo, setTesto] = useState("");
  const q = testo.trim().toLowerCase();
  // ricerca per nome o cognome (06_parlamentari: «Nome o cognome»)
  const trovate = useMemo(() => (q ? filtrate.filter((r) => r.nome.toLowerCase().includes(q)) : filtrate), [filtrate, q]);
  const gruppiRamo = gruppi.filter((g) => g.ramo === ramo);
  const partitiRamo = partiti.filter((p) => delRamo.some((r) => r.partito_id === p.id));
  const nomeGruppo = gruppo ? gruppi.find((g) => g.id === gruppo)?.nome ?? null : null;
  const descr = [VOCI_RAMO.find((v) => v.id === ramo)!.etichetta, gruppo ? `gruppo ${nomeGruppo ?? gruppo}` : null,
    partito ? `partito ${partiti.find((p) => p.id === partito)?.nome ?? partito}` : null, stato ? STATI.find((s) => s.id === stato)?.etichetta.toLowerCase() : null].filter(Boolean);
  return (
    <div data-filtro-gruppo={gruppo ?? ""} data-filtro-ramo={ramo} data-filtro-partito={partito ?? ""} data-filtro-stato={stato ?? ""}>
      <div className="mb-8" data-controllo-ramo="parlamentari">
        <SegmentedControl<Ramo> etichetta="Camera / Senato" voci={VOCI_RAMO} valore={ramo} onCambia={(r) => imposta({ ramo: r, gruppo: null, partito: null })} />
      </div>
      {/* ricerca e filtri (06_parlamentari): impilati su mobile, in riga da 640 px */}
      <div className="filtri filtri-elenco mb-6">
        <label className="filtro" htmlFor="f-cerca">
          <span>Cerca</span>
          <input id="f-cerca" type="search" className="campo-v3" placeholder="Nome o cognome" value={testo} onChange={(e) => setTesto(e.target.value)} autoComplete="off" />
        </label>
        <Select id="f-gruppo" etichetta="Gruppo" valore={gruppiRamo.some((g) => g.id === gruppo) ? gruppo : null} voci={gruppiRamo.map((g) => ({ id: g.id, etichetta: g.nome }))} onCambia={(v) => imposta({ gruppo: v })} />
        <Select id="f-partito" etichetta="Partito" valore={partito} voci={partitiRamo.map((p) => ({ id: p.id, etichetta: p.nome }))} onCambia={(v) => imposta({ partito: v })} />
        <Select id="f-stato" etichetta="Mandato" valore={stato} voci={STATI} onCambia={(v) => imposta({ stato: v })} />
      </div>
      <p className="piccolo text-gray-1 mb-4" role="status" data-risultati={trovate.length}>
        <span className="num-font">{numero(trovate.length)}</span> parlamentari · {descr.join(" · ")}{q ? <> · «{testo.trim()}»</> : null}
        {gruppo && !nomeGruppo ? " (gruppo non presente nell’elenco)" : null}
        {(gruppo || partito || stato || q) ? <> · <button type="button" className="link nota nota-bottone" onClick={() => { setTesto(""); imposta({ gruppo: null, partito: null, stato: null }); }}>Togli i filtri</button></> : null}
      </p>
      <DataTable
        key={`${ramo}-${gruppo}-${partito}-${stato}`} colonne={COLONNE} righe={trovate} chiave={(r) => r.id} testoEsterno="" conteggio={false}
        didascalia={`Parlamentari (${descr.join(", ")}): gruppo e partito sono gli ultimi registrati nei dati ufficiali; presenza calcolata come nella Metodologia`}
      />
    </div>
  );
}

function DaUrl(p: Props) {
  const q = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const gruppo = q.get("gruppo");
  const ramoGruppo = gruppo ? p.gruppi.find((g) => g.id === gruppo)?.ramo : undefined;
  const filtri: Filtri = {
    ramo: q.get("ramo") === "senato" ? "senato" : q.get("ramo") === "camera" ? "camera" : ramoGruppo ?? "camera",
    gruppo, partito: q.get("partito"), stato: STATI.some((s) => s.id === q.get("stato")) ? q.get("stato") : null,
  };
  const imposta = (c: Partial<Filtri>) => {
    tracciaCambi(c);
    const n = { ...filtri, ...c };
    const s = new URLSearchParams();
    if (n.ramo === "senato") s.set("ramo", "senato");
    if (n.gruppo) s.set("gruppo", n.gruppo);
    if (n.partito) s.set("partito", n.partito);
    if (n.stato) s.set("stato", n.stato);
    const t = s.toString();
    router.replace(t ? `${pathname}?${t}` : pathname, { scroll: false });
  };
  return <Elenco {...p} filtri={filtri} imposta={imposta} />;
}

/** Tabella dei parlamentari con i filtri dell'URL (?ramo=, ?gruppo=, ?partito=, ?stato=). */
export function ElencoParlamentari(p: Props) {
  return (
    <Suspense fallback={<Elenco {...p} filtri={{ ramo: "camera", gruppo: null, partito: null, stato: null }} imposta={() => {}} />}>
      <DaUrl {...p} />
    </Suspense>
  );
}
