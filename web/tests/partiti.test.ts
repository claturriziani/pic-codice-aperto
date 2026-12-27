import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import path from "node:path";
import { identitaPartito, PARTITI_CON_TOKEN } from "@/lib/partiti";
import { id, WEB } from "./helpers";

const css = readFileSync(path.join(WEB, "design-tokens.css"), "utf8");

describe("mappa partito → token", () => {
  it("ogni token usato esiste in design-tokens.css", () => {
    for (const p of [...PARTITI_CON_TOKEN, "partito-sconosciuto"]) {
      const { token } = identitaPartito(p);
      expect(css, token).toContain(`${token}:`);
    }
  });
  it("i partiti senza token proprio usano --party-altri, nessun colore inventato", () => {
    for (const p of id("partiti")) {
      const i = identitaPartito(p);
      expect(i.colore).toBe(`var(${i.token})`);
      if (!i.coloreProprio) expect(i.token).toBe("--party-altri");
    }
  });
});
