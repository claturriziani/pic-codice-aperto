// Etichette dell'interfaccia per i valori codificati dei JSON (categorie, posizioni, motivi).
// Una categoria sconosciuta non riceve un'etichetta inventata: chi la usa fa fallire la build (vedi lib/home.ts).
import type { Motivo, Posizione, RamoMetrica } from "@/types/data";

export const CATEGORIA_VOTAZIONE: Record<string, string> = {
  finale_legge: "Voto finale",
  finale_conversione: "Voto finale · conversione di decreto-legge",
  finale_ratifica: "Voto finale · ratifica",
  finale_costituzionale: "Voto finale · legge costituzionale",
  finale_doc_ii: "Voto finale · modifica del Regolamento",
  finale_doc_xxii: "Voto finale · commissione d’inchiesta",
  finale_senza_atto: "Voto finale",
  fiducia: "Questione di fiducia",
  sfiducia: "Mozione di sfiducia",
};

export const POSIZIONE: Record<Posizione, string> = {
  favorevole: "Favorevole",
  contrario: "Contrario",
  astenuto: "Astenuto",
  diviso: "Diviso",
  assente: "Assente",
  non_votante: "Presenti, non hanno votato",
};

export const MOTIVO: Partial<Record<Motivo, string>> = {
  tutti_in_missione: "Tutti i membri in missione: la posizione non si calcola.",
  nessuna_posizione_calcolata: "Nessuna posizione calcolata.",
  voto_segreto: "Voto segreto: i voti individuali non sono pubblici.",
  presidenza_assemblea: "Non calcolata nel periodo della presidenza dell’Assemblea.",
  nessuna_votazione: "Nessuna votazione nel calcolo.",
  dato_non_disponibile: "Il dato non è nell’export.",
};

/** Tipi di votazione di `n_votazioni_tema_per_tipo` (export) al plurale, per la riga di contesto della heatmap. */
export const TIPO_VOTAZIONE_PLURALE: Record<string, string> = {
  emendamento: "emendamenti", odg: "ordini del giorno", articolo: "articoli", pregiudiziale: "questioni pregiudiziali",
  altro: "altre votazioni", principale: "votazioni principali",
};
/** Tipo di votazione (campo `tipo` dell'export) al singolare, per la riga di votazione v3.1 («tipo · Fonte ↗», §7). Un tipo
 * sconosciuto non riceve un'etichetta: la riga non lo scrive. */
export const TIPO_VOTAZIONE: Record<string, string> = {
  finale: "Voto finale", fiducia: "Questione di fiducia", sfiducia: "Mozione di sfiducia", mozione: "Mozione",
  emendamento: "Emendamento", articolo: "Articolo", odg: "Ordine del giorno", risoluzione: "Risoluzione",
  pregiudiziale: "Questione pregiudiziale", procedurale: "Votazione procedurale", altro: "Altra votazione",
  verifica_numero_legale: "Verifica del numero legale", controprova: "Controprova",
};
/** Etichetta del tipo di una votazione: la categoria delle principali (CATEGORIA_VOTAZIONE) o il tipo; null se sconosciuto. */
export const etichettaTipo = (categoria: string | null | undefined, tipo: string | null | undefined): string | null =>
  (categoria && CATEGORIA_VOTAZIONE[categoria]) || (tipo && TIPO_VOTAZIONE[tipo]) || null;
/** Cella della heatmap sotto la soglia `soglie.pochi_dati` di meta.json (D-85). */
export const POCHI_DATI = "Pochi dati";

export const NOME_VISTA: Record<RamoMetrica, string> = { parlamento: "Parlamento", camera: "Camera", senato: "Senato" };
/** "alla Camera", "al Senato", "in Parlamento". */
export const IN_VISTA: Record<RamoMetrica, string> = { parlamento: "in Parlamento", camera: "alla Camera", senato: "al Senato" };
export const ESITO: Record<string, string> = { approvata: "approvata", respinta: "respinta" };

/** Etichette delle espressioni nell'ordine dei conteggi (S4-01 (d): «In missione» è sempre separato). */
/* profilo del parlamentare (U4) */
export const VOCI_ESPRESSIONE: { codice: string; etichetta: string }[] = [
  { codice: "f", etichetta: "Favorevole" }, { codice: "c", etichetta: "Contrario" }, { codice: "a", etichetta: "Astenuto" },
  { codice: "n", etichetta: "Presente, non ha votato" }, { codice: "s", etichetta: "Assente" }, { codice: "m", etichetta: "In missione" },
  { codice: "x", etichetta: "Voto segreto" }, { codice: "p", etichetta: "Presiede la seduta, senza voto" },
];
