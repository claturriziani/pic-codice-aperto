// Fonte unica dei token: web/design-tokens.css. Questo script ne ricava
//  - src/app/tokens.generated.css: copia del file, importata dal layout;
//  - src/lib/tokens.generated.json: nome → valore di ogni variabile, per verificare i riferimenti ai token.
// Il file dei token non contiene @import di font esterni (i font sono self-hosted con next/font, D-72 punto 3):
// se qualcuno ne reintroduce uno lo script fallisce, così la build non fa richieste a terzi.
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const radice = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const sorgente = readFileSync(path.join(radice, "design-tokens.css"), "utf8");

if (/^\s*@import\b/m.test(sorgente)) {
  console.error("[tokens] design-tokens.css contiene un @import: i font sono self-hosted con next/font, niente richieste a servizi esterni.");
  process.exit(1);
}
writeFileSync(path.join(radice, "src/app/tokens.generated.css"), sorgente);

const token = {};
for (const m of sorgente.matchAll(/^\s*(--[a-z0-9-]+)\s*:\s*([^;]+);/gm)) token[m[1]] = m[2].trim();
writeFileSync(path.join(radice, "src/lib/tokens.generated.json"), JSON.stringify(token, null, 2) + "\n");
console.log(`[tokens] ${Object.keys(token).length} variabili da design-tokens.css`);
