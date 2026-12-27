// Dati per la build fuori dal Mac (T3.7, D-127): data/processed/ non è versionato, quindi su Vercel la build scarica
// il pacchetto dell'export dalla Release «dati-sito» del repository (asset dati-sito.tgz e dati-sito.sha256, pubblicati
// da scripts/pubblica-dati-sito.sh dal Mac o dalla procedura notturna) e lo estrae in ../data/processed/.
// Il pacchetto contiene site/ e, del dataset aperto, solo open/manifest.json e open/LICENSE.txt (letti da /dati).
//
// - Se la cartella dati esiste già (Mac, test con PIC_DATI_DIR) non scarica nulla.
// - Altrimenti serve la variabile PIC_DATI_TOKEN (token GitHub di sola lettura del contenuto del repository, impostato
//   su Vercel; mai nel repository). Senza token prova senza autenticazione (repository pubblico).
// - Verifica lo sha256 del pacchetto e la presenza di site/meta.json; se qualcosa non torna la build si ferma.
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import os from "node:os";
import path from "node:path";

const radice = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const processed = path.resolve(radice, "..", "data", "processed");
const site = process.env.PIC_DATI_DIR ? path.resolve(process.env.PIC_DATI_DIR) : path.join(processed, "site");

export const REPOSITORY = process.env.PIC_DATI_REPOSITORY ?? "claturriziani/parlamentoinchiaro";
export const TAG = process.env.PIC_DATI_TAG ?? "dati-sito";
export const PACCHETTO = "dati-sito.tgz";

const ferma = (msg) => { console.error(`[dati] ${msg}`); process.exit(1); };

if (existsSync(path.join(site, "meta.json"))) {
  console.log(`[dati] export presente in ${site}: nessun download`);
  process.exit(0);
}
if (process.env.PIC_DATI_DIR) ferma(`PIC_DATI_DIR=${site} non contiene meta.json`);

const token = process.env.PIC_DATI_TOKEN;
const intestazioni = { "User-Agent": "parlamentoinchiaro-build", "X-GitHub-Api-Version": "2022-11-28", ...(token ? { Authorization: `Bearer ${token}` } : {}) };

async function asset(nome, release) {
  const a = release.assets.find((x) => x.name === nome);
  if (!a) ferma(`la Release ${TAG} di ${REPOSITORY} non ha l'asset ${nome}`);
  // l'API risponde con un redirect verso l'archivio di GitHub; fetch non inoltra Authorization a un'altra origine
  const r = await fetch(a.url, { headers: { ...intestazioni, Accept: "application/octet-stream" } });
  if (!r.ok) ferma(`download di ${nome}: HTTP ${r.status}`);
  return Buffer.from(await r.arrayBuffer());
}

const r = await fetch(`https://api.github.com/repos/${REPOSITORY}/releases/tags/${TAG}`, { headers: { ...intestazioni, Accept: "application/vnd.github+json" } });
if (!r.ok) ferma(`Release ${TAG} di ${REPOSITORY}: HTTP ${r.status}${token ? "" : " (PIC_DATI_TOKEN non impostato)"}`);
const release = await r.json();

const dati = await asset(PACCHETTO, release);
const attesa = (await asset("dati-sito.sha256", release)).toString("utf8").trim().split(/\s+/)[0];
const calcolata = createHash("sha256").update(dati).digest("hex");
if (attesa !== calcolata) ferma(`sha256 di ${PACCHETTO} diverso da dati-sito.sha256 (${calcolata} ≠ ${attesa})`);

const tmp = path.join(os.tmpdir(), `dati-sito-${process.pid}.tgz`);
writeFileSync(tmp, dati);
mkdirSync(processed, { recursive: true });
rmSync(path.join(processed, "site"), { recursive: true, force: true });
const t = spawnSync("tar", ["-xzf", tmp, "-C", processed], { encoding: "utf8" });
rmSync(tmp, { force: true });
if (t.status !== 0) ferma(`estrazione di ${PACCHETTO}: ${t.stderr}`);
if (!existsSync(path.join(site, "meta.json"))) ferma(`${PACCHETTO} non contiene site/meta.json`);
const meta = JSON.parse(readFileSync(path.join(site, "meta.json"), "utf8"));
console.log(`[dati] export scaricato da ${REPOSITORY}@${TAG}: ${(dati.length / 1e6).toFixed(1)} MB, run_controlli ${meta.run_controlli}, aggiornato_il ${meta.aggiornato_il}`);
