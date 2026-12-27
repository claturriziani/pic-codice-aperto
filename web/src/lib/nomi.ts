// Confronto tra nomi (U2b): il nome ufficiale non si ripete accanto al nome breve quando coincidono a meno di maiuscole,
// accenti e segni (per esempio «Misto» e «MISTO»).
const piega = (t: string) => t.normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/[^\p{L}\p{N}]+/gu, "").toLowerCase();
export const stessoNome = (a: string, b: string) => piega(a) === piega(b);

/** Iniziali di nome e cognome (D-95, D-97 (6): al posto della foto finché la licenza non è verificata). */
export const iniziali = (nome: string, cognome: string) =>
  `${[...nome.trim()][0] ?? ""}${[...cognome.trim()][0] ?? ""}`.toUpperCase();
