// Redirect permanenti di D-27 (T3.7, punto 8): quando la Camera ripubblica una votazione presa da Openpolis, l'id
// provvisorio passa a quello ufficiale e il vecchio URL deve rispondere 301 verso il nuovo. All'11/11/2026 l'export non
// ha una mappa vecchio URL → nuovo URL (nessuna votazione ha cambiato id): il test lo dichiara. Se la mappa compare
// (`redirect.json` nell'export) il test fallisce finché il deploy non la applica (vercel.json, al massimo 2.048 voci).
import { describe, expect, it } from "vitest";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { DATI, WEB } from "./helpers";

const MAPPA = path.join(DATI, "redirect.json");

describe("redirect permanenti (D-27)", () => {
  it.skipIf(existsSync(MAPPA))("mappa assente nell'export: nessuna votazione ha cambiato id, nessun redirect da applicare", () => {
    expect(existsSync(MAPPA)).toBe(false);
  });
  it.skipIf(!existsSync(MAPPA))("mappa presente: ogni voce è applicata come 301 verso una pagina che esiste", () => {
    const mappa = JSON.parse(readFileSync(MAPPA, "utf8")) as { da: string; a: string }[];
    const vercel = existsSync(path.join(WEB, "vercel.json")) ? JSON.parse(readFileSync(path.join(WEB, "vercel.json"), "utf8")) : {};
    const applicati = new Map((vercel.redirects ?? []).map((r: { source: string; destination: string; statusCode?: number }) => [r.source, r]));
    for (const { da, a } of mappa) {
      const r = applicati.get(da) as { destination: string; statusCode?: number } | undefined;
      expect(r?.destination, da).toBe(a);
      expect(r?.statusCode, da).toBe(301);
      expect(existsSync(path.join(WEB, "out", a, "index.html")), a).toBe(true);
    }
  });
});
