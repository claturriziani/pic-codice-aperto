// Dati della home (T3.2, U2), preparati in fase di build per le tre viste di ramo (Parlamento, Camera, Senato). Tutto
// viene dai JSON dell'export: temi, gruppi, conteggi e nomi non sono scritti nel codice.
import type { BloccoIndiceVotazioni, Composizione, ComposizioneAllaData, Fonte, IndiceVotazioni, Kpi, Motivo, RamoMetrica, VotazioneBreve, VotazioneIndice, VoceIndiceVotazioni } from "@/types/data";
import { ErroreDati, elencaPartiti, leggi, leggiHome, leggiMeta, leggiPartito } from "./data";
import { leggiCarteTemi, nomeTema, soggetto, type TemaCard } from "./temi";
import { CATEGORIA_VOTAZIONE, TIPO_VOTAZIONE } from "./etichette";
import { seggiTotali, senzaGruppo } from "./seggi";
import type { DatiRigaVotazione } from "@/components/votazioni/RigaVotazione";

export const VISTE: RamoMetrica[] = ["parlamento", "camera", "senato"];
/** Votazioni principali in «Ultime votazioni» della home (D-156; stesso numero di EXPORT_ULTIME_PRINCIPALI in etl/config.py). */
export const ULTIME_HOME = 4;

export interface KpiVista {
  ramo: RamoMetrica;
  /** Votazioni in aula (kpi.n_votazioni_aula): tutte quelle dell'export meno verifiche del numero legale e controprove. */
  n_votazioni_aula: number;
  n_votazioni_export: number;
  n_verifiche_numero_legale: number;
  n_controprove: number;
  n_voti_segreti: number;
  n_mancanti_fonte: number;
  n_leggi: number;
  n_leggi_conversione: number;
  n_fiducie: number;
  presenza_mediana: number | null;
  n_persone_presenza: number;
  /** Parlamentari nel ramo durante la legislatura (meta.json). */
  n_persone: number;
  motivo: Motivo | null;
  etichette: Record<string, string>;
}

export type { TemaCard };

/** Gruppo con i seggi e il nome breve leggibile (D-97 (5)). */
export interface GruppoEmiciclo { gruppo_id: string; nome: string; sigla: string | null; nome_breve: string | null; seggi: number }
/** Un emiciclo: composizione di un ramo a una data, con seggi totali (D-38) e parlamentari senza gruppo (D-35). */
export interface EmicicloVista {
  ramo: "camera" | "senato";
  alla_data: string;
  in_carica: number;
  seggiTotali: number;
  senzaGruppo: number;
  vacanti_dal: string | null;
  gruppi: GruppoEmiciclo[];
}


export interface DatiHome {
  aggiornato_il: string;
  ultimo_dato: { camera: string | null; senato: string | null };
  fonti: Fonte[];
  kpi: Record<RamoMetrica, KpiVista>;
  /**
   * Partiti che nei dati finiscono durante la legislatura e i cui gruppi continuano, dal giorno dopo, con altri partiti
   * (partiti/<id>.json → gruppi: stesso gruppo_id, data_inizio = data_fine + 1). Per la Metodologia.
   */
  scissioni: { nome: string; fine: { ramo: "camera" | "senato"; data: string }[]; successori: string[] }[];
  temi: TemaCard[];
  /** Le 4 votazioni principali più recenti (home.json → ultime_principali, U1; D-156), nel formato unico. */
  ultime: DatiRigaVotazione[];
  /** Votazioni principali per categoria (Parlamento), per la Metodologia. */
  principaliPerCategoria: { categoria: string; etichetta: string; n: number }[];
  n_principali: number;
  n_votazioni_openpolis: number;
  /** Soglie delle posizioni (meta.json, da etl/config.py). */
  soglie: Record<string, number>;
  /** «Gruppi oggi»: composizione alla data dei dati. */
  composizione: { composizione: Composizione; seggiTotali: number }[];
  emicicliOggi: EmicicloVista[];
  /** «Gruppi dopo le elezioni 2022»: composizione al 27/10/2022 (D-97 (1)). */
  emicicli2022: EmicicloVista[];
  partitoDiGruppo: Record<string, string | null>;
}

/** Riga nel formato unico da una votazione con titolo breve (home.json, votazioni/<id>.json). */
export function rigaDaVotazione(v: VotazioneBreve): DatiRigaVotazione {
  return {
    id: v.id, ramo: v.ramo, data: v.data, titolo: v.titolo_breve, oggetto: v.oggetto, oggettoBreve: v.oggetto_breve,
    esito: v.esito, fonteUri: v.fonte_uri, openpolis: v.fonte === "openpolis",
    tema: v.tema_id, temaNome: nomeTema(v.tema_id), tipo: TIPO_VOTAZIONE[v.tipo] ?? null,
  };
}

function kpiVista(k: Kpi): KpiVista {
  const m = leggiMeta();
  const escluse = (motivo: string) => m.votazioni_escluse.find((e) => e.ramo === k.ramo && e.motivo === motivo)?.n_votazioni ?? 0;
  const mancanti = k.ramo === "parlamento"
    ? Object.values(m.n_votazioni_mancanti_fonte).reduce((a, b) => a + b, 0)
    : m.n_votazioni_mancanti_fonte[k.ramo];
  if (mancanti === undefined) throw new ErroreDati(`meta.json: n_votazioni_mancanti_fonte senza il ramo ${k.ramo}`);
  const nl = escluse("verifica_numero_legale"), nc = escluse("controprova");
  if (k.n_votazioni_aula !== k.n_votazioni - nl - nc) {
    throw new ErroreDati(`home.json, kpi ${k.ramo}: n_votazioni_aula ${k.n_votazioni_aula} diverso da n_votazioni meno verifiche e controprove di meta.json (${k.n_votazioni - nl - nc})`);
  }
  const persone = m.conteggi.find((c) => c.ramo === k.ramo)?.n_persone;
  if (persone === undefined) throw new ErroreDati(`meta.json: conteggi senza il ramo ${k.ramo}`);
  return {
    ramo: k.ramo, n_votazioni_aula: k.n_votazioni_aula, n_votazioni_export: k.n_votazioni,
    n_verifiche_numero_legale: nl, n_controprove: nc, n_voti_segreti: escluse("voto_segreto"), n_mancanti_fonte: mancanti,
    n_leggi: k.n_leggi, n_leggi_conversione: k.n_leggi_conversione, n_fiducie: k.n_fiducie,
    presenza_mediana: k.presenza_mediana, n_persone_presenza: k.n_persone_presenza, n_persone: persone, motivo: k.motivo, etichette: k.etichette,
  };
}

/** Tutte le votazioni principali dell'indice, con il provvedimento, dalla più recente (stesso ordine di home.json). */
function principaliRecenti(): { p: VoceIndiceVotazioni; v: VotazioneIndice }[] {
  const indice = leggi<IndiceVotazioni>("votazioni/index.json");
  const tutte = indice.blocchi.flatMap((b) => leggi<BloccoIndiceVotazioni>(b.file).provvedimenti.flatMap((p) => p.votazioni.map((v) => ({ p, v }))));
  return tutte.sort((a, b) => b.v.data.localeCompare(a.v.data) || b.v.ramo.localeCompare(a.v.ramo) || b.v.id.localeCompare(a.v.id));
}

function etichettaCategoria(c: string | null, id: string): string {
  const e = c ? CATEGORIA_VOTAZIONE[c] : undefined;
  if (!e) throw new ErroreDati(`votazione ${id}: categoria ${JSON.stringify(c)} senza etichetta in lib/etichette.ts`);
  return e;
}

let cache: DatiHome | undefined;
export function leggiDatiHome(): DatiHome {
  if (cache) return cache;
  const h = leggiHome();

  const kpi = Object.fromEntries(VISTE.map((r) => {
    const k = h.kpi.find((x) => x.ramo === r);
    if (!k) throw new ErroreDati(`home.json: kpi senza il ramo ${r}`);
    return [r, kpiVista(k)];
  })) as Record<RamoMetrica, KpiVista>;

  const temi: TemaCard[] = leggiCarteTemi();

  const giornoDopo = (d: string) => { const x = new Date(`${d}T12:00:00Z`); x.setUTCDate(x.getUTCDate() + 1); return x.toISOString().slice(0, 10); };
  const pagPartiti = elencaPartiti().map((id) => leggiPartito(id));
  const scissioni = pagPartiti.flatMap((p) => {
    const righe = p.gruppi.filter((g) => g.componente === null);
    if (righe.length === 0 || righe.some((g) => g.data_fine === null)) return [];
    const successori = new Set<string>();
    for (const g of righe) for (const q of pagPartiti) if (q.id !== p.id && q.gruppi.some((h) => h.gruppo_id === g.gruppo_id && h.data_inizio === giornoDopo(g.data_fine!))) successori.add(q.nome);
    if (successori.size === 0) return [];
    const fine = righe.map((g) => ({ ramo: (g.gruppo_id.startsWith("camera") ? "camera" : "senato") as "camera" | "senato", data: g.data_fine! })).sort((a, b) => a.data.localeCompare(b.data));
    return [{ nome: p.nome, fine, successori: [...successori].sort((a, b) => a.localeCompare(b, "it")) }];
  });

  const recenti = principaliRecenti();
  const conta = new Map<string, number>();
  for (const { v } of recenti) conta.set(v.categoria ?? "", (conta.get(v.categoria ?? "") ?? 0) + 1);
  // le etichette con lo stesso testo (es. due tipi di voto finale) si sommano
  const perEtichetta = new Map<string, { categoria: string; etichetta: string; n: number }>();
  for (const [c, n] of conta) {
    const e = etichettaCategoria(c || null, `categoria ${c}`);
    const x = perEtichetta.get(e);
    if (x) x.n += n; else perEtichetta.set(e, { categoria: c, etichetta: e, n });
  }
  const n_principali = recenti.length;
  const attese = h.kpi.find((k) => k.ramo === "parlamento")!.n_votazioni_principali;
  if (n_principali !== attese) throw new ErroreDati(`votazioni/index.json: ${n_principali} votazioni principali, home.json ne indica ${attese}`);

  const partitoDiGruppo: Record<string, string | null> = {};
  for (const id of elencaPartiti()) {
    for (const g of leggiPartito(id).gruppi) {
      if (g.componente !== null || g.data_fine !== null) continue;
      if (partitoDiGruppo[g.gruppo_id] && partitoDiGruppo[g.gruppo_id] !== id) {
        throw new ErroreDati(`partiti/: il gruppo ${g.gruppo_id} corrisponde oggi a due partiti (${partitoDiGruppo[g.gruppo_id]}, ${id})`);
      }
      partitoDiGruppo[g.gruppo_id] = id;
    }
  }

  // «Gruppi oggi»: nome breve leggibile dai file dei gruppi (D-97 (5)); «Gruppi dopo le elezioni 2022»: dal file della home
  const emicicliOggi: EmicicloVista[] = h.composizione.map((c) => ({
    ramo: c.ramo, alla_data: c.alla_data, in_carica: c.in_carica, seggiTotali: seggiTotali(c), senzaGruppo: senzaGruppo(c), vacanti_dal: c.vacanti_dal,
    gruppi: c.gruppi.map((g) => ({ gruppo_id: g.gruppo_id, nome: g.nome, sigla: g.sigla, nome_breve: soggetto("gruppo", g.gruppo_id).breve, seggi: g.seggi })),
  }));
  const emicicli2022: EmicicloVista[] = h.composizione_2022.map((c: ComposizioneAllaData) => {
    const somma = c.gruppi.reduce((s, g) => s + g.seggi, 0) + c.senza_gruppo.length + c.seggi_vacanti;
    if (somma !== c.seggi_totali) throw new ErroreDati(`home.json, composizione_2022 ${c.ramo}: gruppi + senza gruppo + vacanti = ${somma}, seggi_totali ${c.seggi_totali}`);
    return {
      ramo: c.ramo, alla_data: c.alla_data, in_carica: c.in_carica, seggiTotali: c.seggi_totali, senzaGruppo: c.senza_gruppo.length, vacanti_dal: null,
      gruppi: c.gruppi.map((g) => ({ gruppo_id: g.gruppo_id, nome: g.nome, sigla: g.sigla, nome_breve: g.nome_breve, seggi: g.seggi })),
    };
  });

  // D-156: 4 in home; l'export ne ha 4 (EXPORT_ULTIME_PRINCIPALI) dal run successivo, prima 5
  if (h.ultime_principali.length === 0) throw new ErroreDati("home.json: ultime_principali vuoto");

  cache = {
    aggiornato_il: h.aggiornato_il, ultimo_dato: h.ultimo_dato, fonti: h.fonte, kpi, scissioni, temi,
    ultime: h.ultime_principali.slice(0, ULTIME_HOME).map(rigaDaVotazione),
    principaliPerCategoria: [...perEtichetta.values()].sort((a, b) => b.n - a.n), n_principali,
    n_votazioni_openpolis: leggiMeta().votazioni_openpolis.length, soglie: leggiMeta().soglie,
    composizione: h.composizione.map((c) => ({ composizione: c, seggiTotali: seggiTotali(c) })),
    emicicliOggi, emicicli2022, partitoDiGruppo,
  };
  return cache;
}

/**
 * Testi delle colonne di giornale delle testate (texture del §6, come nell'apertura della home): titoli e oggetti ufficiali
 * delle ultime votazioni principali (home.json), ripetuti per riempire le colonne. Nessun testo inventato.
 */
export function testiStampa(): string[] {
  const d = leggiDatiHome();
  return [0, 1, 2].flatMap(() => d.ultime.map((v) => `${v.titolo ? `${v.titolo}. ` : ""}${v.oggetto}`));
}
