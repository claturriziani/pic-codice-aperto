import { existsSync, mkdirSync, readdirSync, rmSync, statSync } from "node:fs";
import path from "node:path";

export const WEB = path.resolve(__dirname, "..");
export const DATI = path.resolve(WEB, "..", "data", "processed", "site");
export const OUT = path.join(WEB, "out");

export function id(cartella: string, escludi: string[] = ["index"]): string[] {
  return readdirSync(path.join(DATI, cartella))
    .filter((f) => f.endsWith(".json"))
    .map((f) => f.slice(0, -5))
    .filter((f) => !escludi.includes(f));
}
export const esiste = (p: string) => existsSync(p);

const LUCCHETTO = path.join(WEB, ".test-build-lucchetto");
const LUCCHETTO_SCADUTO_MS = 20 * 60_000;

/**
 * Esegue `fn` (che lancia `next build`) senza altre build dei test in corso: Next.js rifiuta due build nello stesso progetto
 * («Another next build process is already running») e vitest esegue i file di test in parallelo. Lucchetto = cartella creata
 * in modo atomico; uno più vecchio di 20 minuti (test interrotto) si toglie.
 */
export async function buildEsclusiva<T>(fn: () => T): Promise<T> {
  for (;;) {
    try { mkdirSync(LUCCHETTO); break; } catch {
      try { if (Date.now() - statSync(LUCCHETTO).mtimeMs > LUCCHETTO_SCADUTO_MS) rmSync(LUCCHETTO, { recursive: true, force: true }); } catch { /* tolto nel frattempo */ }
      await new Promise((ok) => setTimeout(ok, 500));
    }
  }
  try { return fn(); } finally { rmSync(LUCCHETTO, { recursive: true, force: true }); }
}
