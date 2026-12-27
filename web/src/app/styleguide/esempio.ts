// Dati FINTI della /styleguide: gruppi A, B, C…, nessun nome reale di persone o partiti (addendum v2 §12).
// L'id del partito serve solo a prendere un colore dai token (lib/partiti.ts): il gruppo "A" non è nessun partito reale.
import type { Composizione } from "@/types/data";

export const CAMERA_ESEMPIO: Pick<Composizione, "ramo" | "gruppi"> = {
  ramo: "camera",
  gruppi: [
    { gruppo_id: "esempio_camera_a", nome: "Gruppo A", sigla: "A", seggi: 24 },
    { gruppo_id: "esempio_camera_b", nome: "Gruppo B", sigla: "B", seggi: 18 },
    { gruppo_id: "esempio_camera_c", nome: "Gruppo C", sigla: "C", seggi: 12 },
    { gruppo_id: "esempio_camera_e", nome: "Gruppo E", sigla: "E", seggi: 4 },
  ],
};
export const SEGGI_CAMERA_ESEMPIO = 60; // 58 attribuiti + 2 vacanti

export const SENATO_ESEMPIO: Pick<Composizione, "ramo" | "gruppi"> = {
  ramo: "senato",
  gruppi: [
    { gruppo_id: "esempio_senato_a", nome: "Gruppo A", sigla: "A", seggi: 11 },
    { gruppo_id: "esempio_senato_b", nome: "Gruppo B", sigla: "B", seggi: 8 },
    { gruppo_id: "esempio_senato_c", nome: "Gruppo C", sigla: "C", seggi: 5 },
    { gruppo_id: "esempio_senato_d", nome: "Gruppo D", sigla: "D", seggi: 3 },
  ],
};
export const SEGGI_SENATO_ESEMPIO = 30; // 27 attribuiti + 3 vacanti

/** gruppo → partito (solo per il colore). E e D non hanno corrispondente nell'altro ramo. */
export const PARTITO_DI_GRUPPO_ESEMPIO: Record<string, string | null> = {
  esempio_camera_a: "fdi", esempio_camera_b: "pd", esempio_camera_c: "m5s", esempio_camera_e: null,
  esempio_senato_a: "fdi", esempio_senato_b: "pd", esempio_senato_c: "m5s", esempio_senato_d: null,
};

/** Conteggi di voti in una votazione (tipo "voti"): «diviso» non c'è, è una posizione del gruppo. */
export const POSIZIONI_ESEMPIO = [
  { nome: "Gruppo A", conteggi: { favorevoli: 20, astenuti: 2, contrari: 1, assenti: 1, non_votanti: 1 } },
  { nome: "Gruppo B", conteggi: { favorevoli: 3, astenuti: 4, contrari: 10, assenti: 1, non_votanti: 0 } },
  { nome: "Gruppo C", conteggi: { favorevoli: 5, astenuti: 0, contrari: 5, assenti: 2, non_votanti: 0 } },
];

/** Quote di un profilo per tema (tipo "quote"): sei categorie che sommano a 100, «diviso» compreso (doc 04 §Profilo per tema). */
export const QUOTE_ESEMPIO = { nome: "Gruppo E", nomeCompleto: "Gruppo E, nome completo di esempio", n: 19, quote: { favorevoli: 52.6, astenuti: 10.5, contrari: 15.8, divisi: 5.3, non_votanti: 5.3, assenti: 10.5 } };

export const RIGHE_TABELLA_ESEMPIO = [
  { id: "a", gruppo: "Gruppo A", sigla: "A", partito: "fdi", seggi: 24, valore: 87.4 },
  { id: "b", gruppo: "Gruppo B", sigla: "B", partito: "pd", seggi: 18, valore: 91.2 },
  { id: "c", gruppo: "Gruppo C", sigla: "C", partito: "m5s", seggi: 12, valore: null as number | null },
  { id: "e", gruppo: "Gruppo E", sigla: "E", partito: "", seggi: 4, valore: 64.0 },
];
