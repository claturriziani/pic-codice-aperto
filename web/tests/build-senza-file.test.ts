import { describe, expect, it } from "vitest";
import { spawnSync } from "node:child_process";
import { cpSync, mkdtempSync, rmSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { DATI, WEB, buildEsclusiva } from "./helpers";

// Copia temporanea della cartella dati: data/processed/site non viene toccata.
// Build separata (NEXT_DIST_DIR) per non sovrascrivere web/out/.
function buildCon(dir: string, distDir: string) {
  return spawnSync("npx", ["next", "build"], {
    cwd: WEB,
    env: { ...process.env, PIC_DATI_DIR: dir, NEXT_DIST_DIR: distDir },
    encoding: "utf8",
  });
}

describe("la build fallisce se manca un file dati", () => {
  for (const file of ["home.json", "parlamentari/adolfo-urso.json", "partiti/fdi.json", "temi/sanita.json", "votazioni/camera_2022_0004_001.json", "gruppi/camera_gr4131.json"]) {
    it(`senza ${file}`, async () => {
      const tmp = mkdtempSync(path.join(os.tmpdir(), "dati-"));
      const dist = `.test-build-${path.basename(tmp)}`;
      try {
        cpSync(DATI, tmp, { recursive: true });
        rmSync(path.join(tmp, file));
        const r = await buildEsclusiva(() => buildCon(tmp, dist));
        expect(r.status).not.toBe(0);
        const uscita = `${r.stdout}\n${r.stderr}`;
        expect(uscita).toContain("[dati]");
        expect(uscita).toContain(path.basename(file, ".json"));
      } finally {
        rmSync(tmp, { recursive: true, force: true });
        rmSync(path.join(WEB, dist), { recursive: true, force: true });
      }
    });
  }

  it("run_controlli non valido in meta.json", async () => {
    const tmp = mkdtempSync(path.join(os.tmpdir(), "dati-"));
    const dist = `.test-build-${path.basename(tmp)}`;
    try {
      cpSync(DATI, tmp, { recursive: true });
      const meta = JSON.parse(require("node:fs").readFileSync(path.join(tmp, "meta.json"), "utf8"));
      meta.run_controlli = "xx";
      require("node:fs").writeFileSync(path.join(tmp, "meta.json"), JSON.stringify(meta));
      const r = await buildEsclusiva(() => buildCon(tmp, dist));
      expect(r.status).not.toBe(0);
      expect(`${r.stdout}${r.stderr}`).toContain("run_controlli");
    } finally {
      rmSync(tmp, { recursive: true, force: true });
      rmSync(path.join(WEB, dist), { recursive: true, force: true });
    }
  });
});
