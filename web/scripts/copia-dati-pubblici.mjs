// File dell'export caricati dal browser solo su richiesta (U2b, U3): posizioni dei gruppi su tutte le votazioni
// (gruppi/posizioni/<id>.json), catalogo compatto delle votazioni (votazioni/catalogo/<ramo>-NNN.json) e archivio a blocchi
// di tutte le votazioni (votazioni/archivio/NNN.json, U3). Si copiano in public/dati/ prima della build, così finiscono in
// out/dati/. In più si scrive votazioni/elenco.json (U3, D-109): una riga per votazione dell'archivio con i soli campi dei
// filtri dell'elenco /votazioni (blocco, posizione nel blocco, data, tipo, esito, tema, sezione, voto segreto, principale),
// letti dall'archivio senza calcoli: i filtri lavorano su questo file e il testo delle righe si carica dai blocchi.
// Cartella dati: ../data/processed/site o PIC_DATI_DIR. Se l'export non ha questi file la build si ferma.
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const radice = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const dati = process.env.PIC_DATI_DIR ? path.resolve(process.env.PIC_DATI_DIR) : path.resolve(radice, "..", "data", "processed", "site");
const destinazione = path.join(radice, "public", "dati");
export const CARTELLE = ["gruppi/posizioni", "votazioni/catalogo", "votazioni/archivio"];

const ferma = (msg) => { console.error(`[dati] ${msg}. Rigenerare l'export: uv run etl/run.py --step export`); process.exit(1); };

rmSync(destinazione, { recursive: true, force: true });
let n = 0;
for (const c of CARTELLE) {
  const da = path.join(dati, c);
  if (!existsSync(da)) ferma(`cartella mancante: ${da}`);
  mkdirSync(path.join(destinazione, c), { recursive: true });
  // l'indice dell'archivio serve solo alla build (elenco.json): non si copia
  for (const f of readdirSync(da).filter((x) => x.endsWith(".json") && !(c === "votazioni/archivio" && x === "index.json"))) {
    cpSync(path.join(da, f), path.join(destinazione, c, f));
    n++;
  }
}

// elenco compatto per i filtri di /votazioni
const indice = JSON.parse(readFileSync(path.join(dati, "votazioni", "archivio", "index.json"), "utf8"));
const tipi = [], temi = [];
const codice = (lista, x) => { if (x === null || x === undefined) return -1; let i = lista.indexOf(x); if (i === -1) { lista.push(x); i = lista.length - 1; } return i; };
const SEZIONE = { mozione: 1, immunita: 2 };
const ESITO = { approvata: 1, respinta: 2 };
const righe = [];
const blocchi = [];
/** fonte_uri e voti Openpolis (D-27) delle votazioni principali, dall'archivio, per principali.json (U4). */
const fontiPrincipali = new Map();
for (const b of indice.blocchi) {
  const f = JSON.parse(readFileSync(path.join(dati, b.file), "utf8"));
  if (f.run_controlli !== indice.run_controlli) ferma(`${b.file}: run_controlli diverso dall'indice dell'archivio`);
  if (f.votazioni.length !== b.n_votazioni) ferma(`${b.file}: ${f.votazioni.length} votazioni, l'indice ne indica ${b.n_votazioni}`);
  blocchi.push({ file: `/dati/${b.file}`, ramo: b.ramo });
  f.votazioni.forEach((v, i) => {
    if (v.is_principale) fontiPrincipali.set(v.id, [v.fonte_uri, v.fonte === "openpolis" ? 1 : 0]);
    righe.push([blocchi.length - 1, i, v.data, codice(tipi, v.tipo), ESITO[v.esito] ?? 0, codice(temi, v.tema_id), SEZIONE[v.sezione] ?? 0, v.voto_segreto ? 1 : 0, v.is_principale ? 1 : 0]);
  });
}
// nomi dei parlamentari per gli elenchi della pagina della votazione (U3, D-109): stesso ordine di parlamentari/index.json,
// che è anche l'indice usato nella codifica dei voti (web/src/lib/votazioni.ts); testo «Nome Cognome» dell'export
const persone = JSON.parse(readFileSync(path.join(dati, "parlamentari", "index.json"), "utf8"));
mkdirSync(path.join(destinazione, "parlamentari"), { recursive: true });
writeFileSync(path.join(destinazione, "parlamentari", "nomi.json"), JSON.stringify({
  run_controlli: persone.run_controlli, ids: persone.parlamentari.map((p) => p.id), nomi: persone.parlamentari.map((p) => `${p.nome} ${p.cognome}`),
}));
n++;
mkdirSync(path.join(destinazione, "votazioni"), { recursive: true });
writeFileSync(path.join(destinazione, "votazioni", "elenco.json"), JSON.stringify({
  schema: "elenco-votazioni-1", aggiornato_il: indice.aggiornato_il, run_controlli: indice.run_controlli,
  campi: ["blocco", "posizione", "data", "tipo", "esito", "tema", "sezione", "voto_segreto", "principale"],
  blocchi, tipi, temi, righe,
}));
n++;
// testo delle votazioni principali per i profili dei parlamentari (U4): caricato una volta, su richiesta, da «Mostra tutte»;
// stessa fonte di web/src/lib/votazioni.ts → leggiPrincipali (votazioni/index.json e i suoi blocchi), campi dell'export
const indicePrincipali = JSON.parse(readFileSync(path.join(dati, "votazioni", "index.json"), "utf8"));
const principali = [];
for (const b of indicePrincipali.blocchi) {
  const f = JSON.parse(readFileSync(path.join(dati, b.file), "utf8"));
  for (const p of f.provvedimenti) for (const v of p.votazioni) {
    const fonte = fontiPrincipali.get(v.id);
    if (!fonte) ferma(`votazione principale ${v.id} assente dall'archivio`);
    principali.push([v.id, v.data, v.titolo_breve, v.oggetto_breve, v.esito === "approvata" ? "a" : v.esito === "respinta" ? "r" : null, v.ramo === "senato" ? "s" : "c", fonte[0], fonte[1], v.oggetto]);
  }
}
writeFileSync(path.join(destinazione, "votazioni", "principali.json"), JSON.stringify({
  schema: "principali-1", aggiornato_il: indicePrincipali.aggiornato_il, run_controlli: indicePrincipali.run_controlli,
  campi: ["id", "data", "titolo_breve", "oggetto_breve", "esito", "ramo", "fonte_uri", "openpolis", "oggetto"], votazioni: principali,
}));
n++;
console.log(`[dati] ${n} file copiati o scritti in public/dati/ (${righe.length} votazioni nell'elenco, ${principali.length} principali)`);
