// Dati delle pagine dei temi (T3.3) e delle card dei temi (home e /temi), preparati in fase di build.
// Tutto viene dall'export: temi, soggetti, nomi, conteggi e soglie non sono scritti nel codice.
import type { PaginaPartito, PaginaTema, Profilo, RamoMetrica } from "@/types/data";
import type { DatiRigaVotazione } from "@/components/votazioni/RigaVotazione";
import { ErroreDati, elencaTemi, leggiGruppo, leggiMeta, leggiPartito, leggiTema, leggiVotazione } from "./data";
import { CATEGORIA_VOTAZIONE, TIPO_VOTAZIONE } from "./etichette";
import { hrefGruppo, hrefPartito } from "./rotte";
import { data } from "./format";

export const VISTE: RamoMetrica[] = ["parlamento", "camera", "senato"];

/** I tre numeri di un tema per vista di ramo, nell'ordine delle card (D-85 d). */
export interface NumeriTema { tutte: number; principali: number; provvedimenti: number }
export interface TemaCard { id: string; nome: string; descrizione: string | null; perVista: Record<RamoMetrica, NumeriTema> }

/** Numeri del tema dai conteggi dell'export, con il controllo che le principali dei provvedimenti coincidano con n_votazioni_principali_tema. */
export function numeriTema(t: PaginaTema): Record<RamoMetrica, NumeriTema> {
  return Object.fromEntries(VISTE.map((r) => {
    const nel = (ramo: string) => r === "parlamento" || ramo === r;
    const prov = t.provvedimenti.filter((p) => p.votazioni.some((v) => nel(v.ramo)));
    const principali = prov.reduce((s, p) => s + p.votazioni.filter((v) => nel(v.ramo)).length, 0);
    // conteggi dell'export su tutte le votazioni (etl/export_sito.py): una chiave assente vale 0 votazioni
    const dichiarate = t.n_votazioni_principali_tema[r];
    if ((dichiarate ?? 0) !== principali) {
      throw new ErroreDati(`temi/${t.tema.id}.json: ${principali} votazioni principali ${r} nei provvedimenti, n_votazioni_principali_tema ne indica ${dichiarate}`);
    }
    return [r, { tutte: t.n_votazioni_tema[r] ?? 0, principali, provvedimenti: prov.length }];
  })) as Record<RamoMetrica, NumeriTema>;
}

let carte: TemaCard[] | undefined;
/** Card dei temi, in ordine alfabetico del nome (stesso ordine della home e di /temi). */
export function leggiCarteTemi(): TemaCard[] {
  if (!carte) {
    carte = elencaTemi().map((id) => leggiTema(id))
      .sort((a, b) => a.tema.nome.localeCompare(b.tema.nome, "it"))
      .map((t) => ({ id: t.tema.id, nome: t.tema.nome, descrizione: t.tema.descrizione, perVista: numeriTema(t) }));
  }
  return carte;
}

/* ---------- soggetti: nomi e ordine ---------- */

/** Soggetto di una vista: id, nome completo (il dato) e nome breve per le etichette strette (D-87). */
export interface Soggetto { id: string; nome: string; breve: string }
/** Viste della sezione «Posizioni» del tema (D-102). */
export type FamigliaSoggetti = "partiti" | "gruppi";

const cacheNomi = new Map<string, Soggetto>();
/** Nome completo e nome breve di partiti e gruppi; senza nome breve si usa il nome; per i partiti mai la sigla (D-156). */
export function soggetto(tipo: "partito" | "gruppo", id: string): Soggetto {
  const k = `${tipo}:${id}`;
  let s = cacheNomi.get(k);
  if (!s) {
    if (tipo === "partito") {
      // D-156 (estende D-149): nessuna sigla di partito; il nome breve vale solo se diverso dalla sigla
      const x = leggiPartito(id);
      s = { id, nome: x.nome, breve: x.nome_breve && x.nome_breve !== x.sigla ? x.nome_breve : x.nome };
    } else {
      const x = leggiGruppo(id);
      s = { id, nome: x.nome, breve: x.nome_breve ?? x.nome };
    }
    cacheNomi.set(k, s);
  }
  return s;
}

/** Ordine alfabetico sul nome breve, cioè quello mostrato (decisione della redazione del 05/11/2026, D-87 aggiornata). */
export const perNomeBreve = (a: Soggetto, b: Soggetto) => a.breve.localeCompare(b.breve, "it") || a.nome.localeCompare(b.nome, "it") || a.id.localeCompare(b.id);

/* ---------- pagina del tema ---------- */

/** Quote del profilo per tema (somma 100): le sei categorie di doc 04 §Profilo per tema. */
export interface Quote { favorevoli: number; astenuti: number; contrari: number; assenti: number; non_votanti: number; divisi: number }

export interface RigaPosizioni extends Soggetto {
  n: number;
  quote: Quote;
  /** Pagina del soggetto, se esiste (B7): il gruppo filtrato sul tema, il partito quando la sua pagina c'è (U4). */
  href: string | null;
  /** Solo partiti: «In Parlamento dal / fino al …» se il partito non c'è per tutta la legislatura nel ramo (D-165). */
  periodo: string | null;
}

/**
 * Dicitura del periodo di un partito nel ramo (D-165), dalle date di `periodi_in_parlamento` (mappature con fonte_uri):
 * «dal» solo se l'inizio è dopo la composizione 2022 (D-97), «fino al» solo se il partito non c'è più. Nessuna parola
 * su costituzione o scioglimento del partito: la fonte dice solo quando risulta come gruppo o componente.
 */
export function periodoPartito(id: string, ramo: RamoMetrica): string | null {
  // export precedente a D-165 (Release dati-sito non ancora rigenerata dalla notte): nessuna dicitura, mai una data
  // inventata; il campo c'è dal primo export con il nuovo ETL
  const periodi = leggiPartito(id).periodi_in_parlamento as PaginaPartito["periodi_in_parlamento"] | undefined;
  if (!periodi) return null;
  const p = periodi.find((x) => x.ramo === ramo);
  if (!p) throw new ErroreDati(`partiti/${id}.json: nessun periodo in Parlamento per il ramo ${ramo} (D-165)`);
  const dal = p.dopo_composizione_2022;
  if (dal && p.al) return `In Parlamento dal ${data(p.dal)} al ${data(p.al)}`;
  if (dal) return `In Parlamento dal ${data(p.dal)}`;
  if (p.al) return `In Parlamento fino al ${data(p.al)}`;
  return null;
}
export interface VistaPosizioni {
  /** Soggetti con un profilo sul tema nella vista. */
  righe: RigaPosizioni[];
  /** Soggetti della vista con profili su altri temi ma senza votazioni con una posizione su questo (D-87 b). */
  senza: Soggetto[];
}


/** Votazione principale del tema nel formato unico (D-92 (c)), con la categoria per il conteggio. */
export interface VotazioneTema extends DatiRigaVotazione { categoria: string }
export interface ProvvedimentoPagina {
  id: string | null;
  /** Titolo della scheda pubblicata, altrimenti titolo ufficiale (D-39). */
  titolo: string | null;
  titoloDaScheda: boolean;
  titolo_fonte_uri: string | null;
  /** Data della votazione principale più recente: ordine dell'elenco. */
  ultima: string;
  /** Votazioni principali del provvedimento, in ordine di data (il percorso). */
  votazioni: VotazioneTema[];
}

export interface DatiTema {
  tema: { id: string; nome: string; descrizione: string | null };
  aggiornato_il: string;
  ultimo_dato: { camera: string | null; senato: string | null };
  numeri: Record<RamoMetrica, NumeriTema>;
  perTipo: Record<RamoMetrica, Record<string, number>>;
  sogliaPochiDati: number;
  posizioni: Record<FamigliaSoggetti, Record<RamoMetrica, { principali: VistaPosizioni; tutte: VistaPosizioni }>>;
  provvedimenti: ProvvedimentoPagina[];
}

function quote(p: Profilo): Quote {
  return {
    favorevoli: p.pct_favorevole, astenuti: p.pct_astenuto, contrari: p.pct_contrario, assenti: p.pct_assente,
    non_votanti: p.pct_non_votante, divisi: p.pct_diviso ?? 0,
  };
}

function etichettaCategoria(c: string | null, id: string): string {
  const e = c ? CATEGORIA_VOTAZIONE[c] : undefined;
  if (!e) throw new ErroreDati(`votazione ${id}: categoria ${JSON.stringify(c)} senza etichetta in lib/etichette.ts`);
  return e;
}

let tuttiITemi: PaginaTema[] | undefined;
const tutti = () => (tuttiITemi ??= elencaTemi().map((id) => leggiTema(id)));

/** Soggetti di un tipo con almeno un profilo nel ramo, su qualunque tema: l'universo della vista (come le colonne della heatmap). */
function universo(tipo: "partito" | "gruppo", ramo: RamoMetrica): Soggetto[] {
  const ids = new Set<string>();
  for (const t of tutti()) for (const p of t.profili) if (p.soggetto_tipo === tipo && p.ramo === ramo) ids.add(p.soggetto_id);
  if (tipo === "gruppo" && ramo === "parlamento" && ids.size > 0) throw new ErroreDati("temi/: profili di gruppo con ramo parlamento (un gruppo appartiene a un solo ramo)");
  return [...ids].map((id) => soggetto(tipo, id)).sort(perNomeBreve);
}

/**
 * Votazioni principali di un tema nel formato unico, dalle pagine votazioni/<id>.json (titolo_breve con la regola
 * tipografica di D-97, oggetto_breve, fonte), in ordine di data. Una sola lettura per tema.
 */
const cacheVotazioniTema = new Map<string, VotazioneTema[]>();
function votazioniPrincipaliTema(id: string): VotazioneTema[] {
  let out = cacheVotazioniTema.get(id);
  if (!out) {
    const t = leggiTema(id);
    out = t.provvedimenti.flatMap((p) => p.votazioni.map((v): VotazioneTema => {
      const pg = leggiVotazione(v.id);
      if (pg.votazione.tema_id !== id) throw new ErroreDati(`votazioni/${v.id}.json: tema ${pg.votazione.tema_id}, atteso ${id}`);
      return {
        id: v.id, ramo: v.ramo, data: v.data, categoria: etichettaCategoria(v.categoria, v.id), esito: v.esito,
        titolo: pg.votazione.titolo_breve, oggetto: pg.votazione.oggetto, oggettoBreve: pg.votazione.oggetto_breve,
        fonteUri: v.fonte_uri, openpolis: v.fonte === "openpolis", testoVotoSegreto: v.voto_segreto ? pg.testo_voto_segreto : null,
        tema: id, temaNome: t.tema.nome, tipo: TIPO_VOTAZIONE[v.tipo] ?? null,
      };
    }));
    cacheVotazioniTema.set(id, out);
  }
  return out;
}

let nomiTemi: Map<string, string> | undefined;
/** Nome del tema dall'export (riga di votazione v3.1); null se il tema non esiste o manca. */
export function nomeTema(id: string | null | undefined): string | null {
  nomiTemi ??= new Map(tutti().map((t) => [t.tema.id, t.tema.nome]));
  return id ? nomiTemi.get(id) ?? null : null;
}

export function leggiDatiTema(id: string): DatiTema {
  const t = leggiTema(id);
  const meta = leggiMeta();
  const soglia = meta.soglie.pochi_dati;
  if (soglia === undefined) throw new ErroreDati("meta.json: soglie.pochi_dati mancante (D-85)");
  const vistaPosizioni = (fam: FamigliaSoggetti, ramo: RamoMetrica, solo: boolean): VistaPosizioni => {
    const tipo = fam === "partiti" ? "partito" : "gruppo";
    const candidati = universo(tipo, ramo);
    const righe: RigaPosizioni[] = [];
    const senza: Soggetto[] = [];
    for (const s of candidati) {
      const p = t.profili.find((x) => x.soggetto_tipo === tipo && x.soggetto_id === s.id && x.ramo === ramo && x.solo_principali === solo);
      const href = tipo === "gruppo" ? hrefGruppo(s.id, id) : hrefPartito(s.id);
      if (p && p.n_votazioni > 0) righe.push({ ...s, n: p.n_votazioni, quote: quote(p), href, periodo: tipo === "partito" ? periodoPartito(s.id, ramo) : null });
      else senza.push(s);
    }
    // un profilo di un soggetto fuori dall'universo sarebbe perso in silenzio
    const visti = new Set(candidati.map((c) => c.id));
    const fuori = t.profili.filter((x) => x.soggetto_tipo === tipo && x.ramo === ramo && x.solo_principali === solo && !visti.has(x.soggetto_id));
    if (fuori.length) throw new ErroreDati(`temi/${id}.json: profili di ${tipo} non attesi (${fuori.map((x) => x.soggetto_id).join(", ")})`);
    return { righe, senza };
  };
  const famiglie: FamigliaSoggetti[] = ["partiti", "gruppi"];
  const posizioni = Object.fromEntries(famiglie.map((f) => [f, Object.fromEntries(VISTE.map((r) => [r, {
    // i gruppi esistono solo dentro un ramo: con Parlamento la vista non c'è (D-102)
    principali: f === "gruppi" && r === "parlamento" ? { righe: [], senza: [] } : vistaPosizioni(f, r, true),
    tutte: f === "gruppi" && r === "parlamento" ? { righe: [], senza: [] } : vistaPosizioni(f, r, false),
  }]))])) as DatiTema["posizioni"];

  const perId = new Map(votazioniPrincipaliTema(id).map((v) => [v.id, v]));
  const provvedimenti: ProvvedimentoPagina[] = t.provvedimenti.map((p) => {
    const votazioni = p.votazioni.map((v) => perId.get(v.id)!).sort((a, b) => a.data.localeCompare(b.data) || a.ramo.localeCompare(b.ramo) || a.id.localeCompare(b.id));
    const pr = p.provvedimento;
    return {
      id: pr?.id ?? null,
      // titolo della scheda pubblicata, altrimenti il titolo breve (titolo ufficiale con la regola tipografica, D-97 (3))
      titolo: pr?.scheda?.titolo_chiaro ?? votazioni[0]?.titolo ?? pr?.titolo ?? null,
      titoloDaScheda: !!pr?.scheda,
      titolo_fonte_uri: pr?.titolo_fonte_uri ?? null,
      ultima: votazioni.at(-1)?.data ?? "",
      votazioni,
    };
  }).sort((a, b) => b.ultima.localeCompare(a.ultima) || (a.titolo ?? "").localeCompare(b.titolo ?? "", "it"));

  return {
    tema: { id: t.tema.id, nome: t.tema.nome, descrizione: t.tema.descrizione },
    aggiornato_il: t.aggiornato_il, ultimo_dato: t.ultimo_dato,
    numeri: numeriTema(t),
    perTipo: Object.fromEntries(VISTE.map((r) => [r, t.n_votazioni_tema_per_tipo[r] ?? {}])) as DatiTema["perTipo"],
    sogliaPochiDati: soglia,
    posizioni, provvedimenti,
  };
}
