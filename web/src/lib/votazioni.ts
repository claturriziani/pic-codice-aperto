// Dati delle pagine /votazioni e /votazioni/<id> (U3), preparati in fase di build. Tutto viene dall'export: indice delle
// votazioni principali (votazioni/indice/*.json), pagine delle votazioni (votazioni/<id>.json), nomi dei gruppi alla data
// (gruppi/<id>.json → denominazioni_alla_data, D-104, D-106), nomi dei parlamentari. Il sito non ricalcola
// nessuna metrica (B10): posizioni e conteggi dei gruppi sono quelli di `posizioni_gruppi`
// (`posizioni_partiti` resta nell'export: la vista per partiti della pagina è tolta da D-114).
import type {
  BloccoIndiceVotazioni, Espressione, IndiceVotazioni, PaginaVotazione, Posizione, PosizioneSoggetto, Ramo, VotazioneIndice,
} from "@/types/data";
import { ErroreDati, elencaTemi, leggi, leggiGruppo, leggiIndiceParlamentari, leggiMeta, leggiTema, leggiVotazione } from "./data";
import { denominazioneAl } from "./gruppi";
import { TIPO_VOTAZIONE } from "./etichette";
import { nomeTema } from "./temi";
import { ordinePartito } from "./partiti";
import { hrefGruppo, hrefVotazione } from "./rotte";
import type { DatiRigaVotazione } from "@/components/votazioni/RigaVotazione";

/** Righe per pagina dell'elenco statico delle votazioni principali (D-109). */
export const RIGHE_PER_PAGINA = 20;

/* ---------- indice delle votazioni principali ---------- */

export interface PrincipaleIndice extends VotazioneIndice {
  provvedimento_id: string | null;
}

let principali: PrincipaleIndice[] | undefined;
/** Le votazioni principali dell'indice (793), dalla più recente (data, poi id decrescente). */
export function leggiPrincipali(): PrincipaleIndice[] {
  if (principali) return principali;
  const indice = leggi<IndiceVotazioni>("votazioni/index.json");
  const out: PrincipaleIndice[] = [];
  for (const b of indice.blocchi) {
    for (const p of leggi<BloccoIndiceVotazioni>(b.file).provvedimenti) {
      for (const v of p.votazioni) out.push({ ...v, provvedimento_id: p.provvedimento_id });
    }
  }
  const attese = leggiMeta().conteggi.find((c) => c.ramo === "parlamento")?.n_votazioni_principali;
  if (attese !== undefined && out.length !== attese) {
    throw new ErroreDati(`votazioni/indice: ${out.length} votazioni principali, meta.json ne indica ${attese}`);
  }
  out.sort((a, b) => b.data.localeCompare(a.data) || b.id.localeCompare(a.id));
  principali = out;
  return out;
}

/** Id delle pagine di votazione: solo le principali (D-92 (d)); le 46 immunità non hanno pagina (D-96 D7). */
export const elencaPagineVotazioni = () => leggiPrincipali().map((v) => v.id);

/** Numero di pagine dell'elenco statico (la 1 è /votazioni/). */
export const numeroPagine = () => Math.ceil(leggiPrincipali().length / RIGHE_PER_PAGINA);

let openpolis: Set<string> | undefined;
const daOpenpolis = (id: string) => (openpolis ??= new Set(leggiMeta().votazioni_openpolis.map((v) => v.votazione_id))).has(id);

/** Riga nel formato unico (RigaVotazione) di una votazione principale dell'indice. Il collegamento lo decide hrefVotazione (B7). */
export function rigaPrincipale(v: PrincipaleIndice, fonteUri: string): DatiRigaVotazione {
  return {
    id: v.id, ramo: v.ramo, data: v.data, titolo: v.titolo_breve, oggetto: v.oggetto, oggettoBreve: v.oggetto_breve,
    esito: v.esito, fonteUri, openpolis: daOpenpolis(v.id),
    tema: v.tema_id, temaNome: nomeTema(v.tema_id), tipo: TIPO_VOTAZIONE[v.tipo] ?? null,
  };
}

/** Righe della pagina n (1…numeroPagine) dell'elenco statico. fonte_uri e testo del voto segreto dalla pagina della votazione. */
export function righePagina(n: number): DatiRigaVotazione[] {
  return leggiPrincipali().slice((n - 1) * RIGHE_PER_PAGINA, n * RIGHE_PER_PAGINA).map((v) => {
    const p = leggiVotazione(v.id);
    return { ...rigaPrincipale(v, p.votazione.fonte_uri), testoVotoSegreto: p.votazione.voto_segreto ? p.testo_voto_segreto : null };
  });
}

let temi: { id: string; nome: string }[] | undefined;
/** Temi dall'export (B1), in ordine alfabetico del nome. */
export function leggiTemi() {
  return (temi ??= elencaTemi().map((id) => ({ id, nome: leggiTema(id).tema.nome })).sort((a, b) => a.nome.localeCompare(b.nome, "it")));
}

/* ---------- pagina della votazione ---------- */

/** Codici di una lettera delle espressioni di voto (payload compatto del componente client). */
export const CODICE_ESPRESSIONE: Record<Espressione, string> = {
  favorevole: "f", contrario: "c", astenuto: "a", non_votante: "n", assente: "s", missione: "m", presidente: "p", voto_segreto: "x",
};

export interface ConteggiSoggetto {
  favorevoli: number; contrari: number; astenuti: number; non_votanti: number; assenti: number; missione: number;
}

export interface SoggettoVoto {
  id: string;
  /** Nome mostrato: nome breve leggibile alla data della votazione (D-104, D-106), altrimenti il nome ufficiale alla data. */
  breve: string;
  /** Nome ufficiale alla data (title e tecnologie assistive). */
  nome: string;
  sigla: string | null;
  /** Nome breve di oggi, solo se diverso da quello alla data. */
  breveOggi: string | null;
  href: string | null;
  posizione: Posizione | null;
  motivo: PosizioneSoggetto["motivo"];
  nMembri: number;
  conteggi: ConteggiSoggetto;
}

/**
 * Voti individuali in una stringa compatta (D-109: le pagine di votazione restano leggere): 4 caratteri per voto, nell'ordine
 * del file. (1) codice dell'espressione (CODICE_ESPRESSIONE); (2) indice del gruppo in `gruppi` come carattere
 * (String.fromCharCode(48 + i)), «-» senza gruppo registrato; (3-4) indice della persona in parlamentari/index.json in base
 * 36 su due cifre. I nomi sono in /dati/parlamentari/nomi.json (stesso ordine), caricato solo quando si apre un elenco.
 */
export interface VotiCompatti { codici: string; presidentiTurno: number[] }
export const LUNGHEZZA_VOTO = 4;

export interface DatiVotazione {
  id: string;
  ramo: Ramo;
  data: string;
  seduta: number | null;
  numero: number | null;
  titolo: string | null;
  oggetto: string;
  /** oggetto_breve dell'export (testo breve sotto il titolo, A2). */
  oggettoBreve: string;
  tipo: string;
  categoria: string | null;
  esito: "approvata" | "respinta" | null;
  totali: { presenti: number | null; votanti: number | null; favorevoli: number | null; contrari: number | null; astenuti: number | null };
  fonte: string;
  fonteUri: string;
  notaAnomalia: string | null;
  openpolis: boolean;
  votoSegreto: boolean;
  testoVotoSegreto: string | null;
  provvedimento: {
    titolo: string | null; titoloFonteUri: string | null; tema: { id: string; nome: string } | null;
    scheda: { titolo_chiaro: string; cosa_prevede: string; contesto: string | null } | null;
  } | null;
  motivoSenzaProvvedimento: string | null;
  /** Collegamenti esterni dal file: atti, documenti, Normattiva. Nessun collegamento inventato. */
  link: { etichetta: string; href: string }[];
  /** Votazioni principali dello stesso provvedimento nell'altro ramo (navetta), con pagina. */
  altroRamo: { id: string; data: string; href: string; titolo: string }[];
  gruppi: SoggettoVoto[];
  voti: VotiCompatti | null;
  aggiornato_il: string;
  ultimo_dato: string | null;
}

let indicePersone: Map<string, number> | undefined;
/** Indice della persona in parlamentari/index.json (lo stesso di /dati/parlamentari/nomi.json, scripts/copia-dati-pubblici.mjs). */
const indicePersona = (id: string) => {
  indicePersone ??= new Map(leggiIndiceParlamentari().parlamentari.map((p, i) => [p.id, i]));
  const n = indicePersone.get(id);
  if (n === undefined) throw new ErroreDati(`parlamentari/index.json: ${id} mancante (voto in una votazione)`);
  if (n >= 36 * 36) throw new ErroreDati(`parlamentari/index.json: più di ${36 * 36} persone, la codifica dei voti va allargata`);
  return n;
};

const conteggi = (p: PosizioneSoggetto): ConteggiSoggetto => ({
  favorevoli: p.favorevoli, contrari: p.contrari, astenuti: p.astenuti, non_votanti: p.non_votanti, assenti: p.assenti, missione: p.missione,
});

/** Nome del gruppo alla data della votazione (D-104) e nome breve leggibile approvato (D-106). */
export function nomeGruppoAllaData(id: string, d: string) {
  const g = leggiGruppo(id);
  const oggi = g.membri_oggi_alla_data;
  const breveOggi = g.nome_breve ?? g.nome;
  const alla = denominazioneAl(g.denominazioni_alla_data, d, oggi);
  const attuale = denominazioneAl(g.denominazioni_alla_data, oggi, oggi);
  if (!alla || (attuale && alla.nome === attuale.nome)) return { breve: breveOggi, nome: g.nome, sigla: g.sigla, breveOggi: null };
  const breve = alla.nome_breve ?? alla.nome;
  return { breve, nome: alla.nome, sigla: alla.sigla, breveOggi: breve !== breveOggi ? breveOggi : null };
}

const ordineNome = (a: SoggettoVoto, b: SoggettoVoto) => a.breve.localeCompare(b.breve, "it") || a.id.localeCompare(b.id);

export function leggiDatiVotazione(id: string): DatiVotazione {
  const f: PaginaVotazione = leggiVotazione(id);
  const v = f.votazione;
  if (!v.is_principale) throw new ErroreDati(`votazioni/${id}.json: non è una votazione principale, non ha pagina (D-92 (d))`);

  const gruppi: SoggettoVoto[] = f.posizioni_gruppi.map((p) => {
    const n = nomeGruppoAllaData(p.soggetto_id, v.data);
    return { id: p.soggetto_id, ...n, href: hrefGruppo(p.soggetto_id), posizione: p.posizione, motivo: p.motivo, nMembri: p.n_membri, conteggi: conteggi(p) };
  }).sort(ordineNome);
  // voti: gruppi dei voti che non hanno una posizione (per esempio chi presiede senza voto) entrano comunque nell'elenco
  let voti: VotiCompatti | null = null;
  if (f.voti) {
    const indice = new Map(gruppi.map((g, i) => [g.id, i]));
    for (const x of f.voti) {
      if (x.gruppo_id && !indice.has(x.gruppo_id)) {
        const n = nomeGruppoAllaData(x.gruppo_id, v.data);
        gruppi.push({ id: x.gruppo_id, ...n, href: hrefGruppo(x.gruppo_id), posizione: null, motivo: "nessuna_posizione_calcolata", nMembri: 0,
          conteggi: { favorevoli: 0, contrari: 0, astenuti: 0, non_votanti: 0, assenti: 0, missione: 0 } });
        indice.set(x.gruppo_id, gruppi.length - 1);
      }
    }
    if (gruppi.length > 70) throw new ErroreDati(`votazioni/${id}.json: troppi gruppi per la codifica dei voti`);
    voti = {
      codici: f.voti.map((x) => CODICE_ESPRESSIONE[x.espressione] + (x.gruppo_id ? String.fromCharCode(48 + indice.get(x.gruppo_id)!) : "-")
        + indicePersona(x.persona_id).toString(36).padStart(2, "0")).join(""),
      presidentiTurno: f.voti.flatMap((x, i) => (x.presidente_turno ? [i] : [])),
    };
  }

  const pr = f.provvedimento;
  const link: DatiVotazione["link"] = [];
  const visti = new Set<string>();
  const aggiungi = (etichetta: string, href: string | null | undefined) => { if (href && !visti.has(href)) { visti.add(href); link.push({ etichetta, href }); } };
  for (const a of pr?.atti ?? []) {
    // numero come nella fonte («S.274», «1183»): alla Camera il numero è solo cifre e si scrive «C.1183»
    const numero = a.numero ? (a.ramo === "camera" && /^\d/.test(a.numero) ? `C.${a.numero}` : a.numero) : null;
    aggiungi(numero ? `Atto ${numero}` : "Atto", a.fonte_uri ?? a.atto_uri);
    if (a.url_normattiva) aggiungi(`Normattiva${a.legge_numero ? `: legge n. ${a.legge_numero}` : ""}`, a.url_normattiva);
  }
  for (const c of f.collegamenti) aggiungi("Atto", c.atto_uri);
  for (const d of f.documenti) aggiungi(`Doc. ${d.numero_romano}, n. ${d.numero}`, d.fonte_uri);

  const altroRamo = v.provvedimento_id
    ? leggiPrincipali().filter((x) => x.provvedimento_id === v.provvedimento_id && x.ramo !== v.ramo)
      .map((x) => ({ id: x.id, data: x.data, href: hrefVotazione(x.id), titolo: x.oggetto_breve }))
      .filter((x): x is { id: string; data: string; href: string; titolo: string } => x.href !== null)
      .sort((a, b) => a.data.localeCompare(b.data))
    : [];

  return {
    id, ramo: v.ramo, data: v.data, seduta: v.seduta, numero: v.numero, titolo: v.titolo_breve, oggetto: v.oggetto, oggettoBreve: v.oggetto_breve, tipo: v.tipo,
    categoria: v.categoria, esito: v.esito === "approvata" || v.esito === "respinta" ? v.esito : null,
    totali: { presenti: v.presenti, votanti: v.votanti, favorevoli: v.favorevoli, contrari: v.contrari, astenuti: v.astenuti },
    fonte: v.fonte, fonteUri: v.fonte_uri, notaAnomalia: v.nota_anomalia, openpolis: daOpenpolis(id),
    votoSegreto: v.voto_segreto, testoVotoSegreto: f.testo_voto_segreto,
    provvedimento: pr ? {
      titolo: pr.titolo, titoloFonteUri: pr.titolo_fonte_uri,
      tema: pr.tema_id ? { id: pr.tema_id, nome: leggiTema(pr.tema_id).tema.nome } : null,
      scheda: pr.scheda ? { titolo_chiaro: pr.scheda.titolo_chiaro, cosa_prevede: pr.scheda.cosa_prevede, contesto: pr.scheda.contesto } : null,
    } : null,
    motivoSenzaProvvedimento: f.motivo_senza_provvedimento,
    link, altroRamo, gruppi, voti, aggiornato_il: f.aggiornato_il, ultimo_dato: f.ultimo_dato[v.ramo],
  };
}

/** Ordine dei gruppi nell'emiciclo: lo stesso della home (partito nell'ordine dei token, poi più voti). */
export function ordineEmiciclo(gruppi: SoggettoVoto[], partitoDiGruppo: Record<string, string | null>, voti: VotiCompatti): number[] {
  const n = gruppi.map(() => 0);
  for (let k = 1; k < voti.codici.length; k += LUNGHEZZA_VOTO) if (voti.codici[k] !== "-") n[voti.codici.charCodeAt(k) - 48]++;
  return gruppi.map((_, i) => i).sort((a, b) => ordinePartito(partitoDiGruppo[gruppi[a].id]) - ordinePartito(partitoDiGruppo[gruppi[b].id]) || n[b] - n[a] || a - b);
}
