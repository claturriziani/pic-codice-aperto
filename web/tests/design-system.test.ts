import { describe, expect, it } from "vitest";
import { readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import token from "@/lib/tokens.generated.json";
import { WEB } from "./helpers";

function file(dir: string, estensioni: string[]): string[] {
  return readdirSync(dir).flatMap((n) => {
    const p = path.join(dir, n);
    return statSync(p).isDirectory() ? file(p, estensioni) : estensioni.some((e) => n.endsWith(e)) ? [p] : [];
  });
}
const componenti = file(path.join(WEB, "src/components"), [".tsx", ".ts"]);
const sorgenti = file(path.join(WEB, "src"), [".tsx", ".ts", ".css"]).filter((f) => !f.includes("tokens.generated"));
const lettura = (f: string) => readFileSync(f, "utf8");

describe("design system: token e regole", () => {
  it("nessun esadecimale né rgb() in web/src/components/", () => {
    for (const f of componenti) {
      const t = lettura(f).replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "");
      expect(t, f).not.toMatch(/#[0-9a-fA-F]{3,8}\b(?![-\w])/);
      expect(t, f).not.toMatch(/\brgba?\(/);
    }
  });
  it("nessun colore hardcoded neppure in componenti.css", () => {
    const css = lettura(path.join(WEB, "src/app/componenti.css")).replace(/\/\*[\s\S]*?\*\//g, "");
    expect(css).not.toMatch(/#[0-9a-fA-F]{3,8}\b/);
    expect(css).not.toMatch(/\brgba?\(/);
  });
  it("ogni var(--x) usata esiste nei token o è definita nel codice", () => {
    // --font-* le imposta next/font (layout.tsx), --header-offset SiteHeader: a runtime
    const definite = new Set<string>([...Object.keys(token), "--font-newsreader", "--font-newsreader-corsivo", "--font-archivo", "--font-plex-mono", "--header-offset"]);
    for (const f of sorgenti) for (const m of lettura(f).matchAll(/(--[a-z0-9-]+)\s*:|"(--[a-z0-9-]+)"\s*:|\["(--[a-z0-9-]+)"/g)) definite.add(m[1] ?? m[2] ?? m[3]);
    for (const f of sorgenti) for (const m of lettura(f).matchAll(/var\((--[a-z0-9-]+)/g)) expect(definite.has(m[1]), `${m[1]} in ${path.relative(WEB, f)}`).toBe(true);
  });
  it("nessuna dimensione del titolo legata alla larghezza dello schermo (niente vw)", () => {
    const css = lettura(path.join(WEB, "src/app/componenti.css"));
    const titolo = css.split("\n").filter((r) => r.includes(".titolo-home") || r.includes("--fs-home-title"));
    for (const r of titolo) expect(r).not.toMatch(/\d\s*vw|clamp\(/);
    expect(lettura(path.join(WEB, "design-tokens.css"))).not.toMatch(/--fs-home-title[^;]*vw/);
    expect(lettura(path.join(WEB, "src/components/ui/HomeTitle.tsx"))).not.toMatch(/\bvw\b/);
  });
  it("design-tokens.css non importa font esterni", () => {
    expect(lettura(path.join(WEB, "design-tokens.css"))).not.toMatch(/@import/);
  });
  it("niente FocusSections e niente ticker (abrogati / non realizzati)", () => {
    expect(componenti.some((f) => /FocusSection|Ticker/.test(f))).toBe(false);
  });
});
