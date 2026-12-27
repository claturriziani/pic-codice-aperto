// Numeri delle sezioni della Metodologia aggiunte in U2b, letti dall'export in fase di build (nessun numero nel codice).
import { ErroreDati, elencaTemi, leggiPartito, leggiTema } from "./data";
import { ESEMPIO_NUMERO_VOTAZIONI as E } from "./metodologia";

export interface EsempioNumero {
  tema: string;
  soloCamera: { nome: string; parlamento: number; camera: number; senato: number | null };
  dueRami: { nome: string; parlamento: number; camera: number; senato: number };
  temaCamera: number;
  temaSenato: number;
}

export function esempioNumeroVotazioni(): EsempioNumero {
  const t = leggiTema(E.tema);
  const n = (sogg: string, ramo: string) => t.profili.find((p) => p.soggetto_tipo === "partito" && p.soggetto_id === sogg && p.ramo === ramo && !p.solo_principali)?.n_votazioni ?? null;
  const a = { p: n(E.soloCamera, "parlamento"), c: n(E.soloCamera, "camera"), s: n(E.soloCamera, "senato") };
  const b = { p: n(E.dueRami, "parlamento"), c: n(E.dueRami, "camera"), s: n(E.dueRami, "senato") };
  if (a.p === null || a.c === null || a.s !== null || b.p === null || b.c === null || b.s === null || a.p !== a.c || b.p !== b.c + b.s) {
    throw new ErroreDati(`Metodologia: l'esempio del numero di votazioni (${E.tema}, ${E.soloCamera}, ${E.dueRami}) non corrisponde più ai dati; aggiornare il testo`);
  }
  return {
    tema: t.tema.nome,
    soloCamera: { nome: leggiPartito(E.soloCamera).nome_breve ?? leggiPartito(E.soloCamera).nome, parlamento: a.p, camera: a.c, senato: null },
    dueRami: { nome: leggiPartito(E.dueRami).nome_breve ?? leggiPartito(E.dueRami).nome, parlamento: b.p, camera: b.c, senato: b.s },
    temaCamera: t.n_votazioni_tema.camera ?? 0, temaSenato: t.n_votazioni_tema.senato ?? 0,
  };
}

/** Votazioni dei temi per tipo, nella vista Parlamento (somma dei file dei temi): per «Tutte le votazioni». */
export function votazioniTemiPerTipo(): { perTipo: Record<string, number>; totale: number } {
  const perTipo: Record<string, number> = {};
  let totale = 0;
  for (const id of elencaTemi()) {
    const t = leggiTema(id);
    for (const [k, v] of Object.entries(t.n_votazioni_tema_per_tipo.parlamento ?? {})) perTipo[k] = (perTipo[k] ?? 0) + v;
    totale += t.n_votazioni_tema.parlamento ?? 0;
  }
  return { perTipo, totale };
}
