// Colori dei token in esadecimale per i test di contrasto (A1, D-138): dal design system v3.1 i token sono in oklch e i
// nomi precedenti sono alias (var(--…)). Qui si risolvono gli alias e si converte oklch → sRGB (CSS Color 4), così i
// controlli di contrasto e di distanza dei colori restano quelli di prima.

type Token = Record<string, string>;

const lin2srgb = (x: number) => (x <= 0.0031308 ? 12.92 * x : 1.055 * x ** (1 / 2.4) - 0.055);
const due = (x: number) => Math.round(Math.min(1, Math.max(0, x)) * 255).toString(16).padStart(2, "0");

/** oklch(L C H) → #rrggbb (alfa ignorato). */
export function oklchHex(v: string): string {
  const m = v.match(/oklch\(\s*([\d.]+)(%?)\s+([\d.]+)\s+([\d.]+)/);
  if (!m) throw new Error(`colore non oklch: ${v}`);
  const L = Number(m[1]) / (m[2] ? 100 : 1), C = Number(m[3]), h = (Number(m[4]) * Math.PI) / 180;
  const a = C * Math.cos(h), b = C * Math.sin(h);
  const l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s_ = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  const r = 4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_;
  const g = -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_;
  const bl = -0.0041960863 * l_ - 0.7034186147 * m_ + 1.707614701 * s_;
  return `#${[r, g, bl].map(lin2srgb).map(due).join("")}`.toUpperCase();
}

/** Valore esadecimale di un token: segue gli alias var(--…) e converte oklch. */
export function hexToken(T: Token, nome: string, visti: string[] = []): string {
  const v = T[nome];
  if (v === undefined) throw new Error(`token ${nome} assente`);
  if (visti.includes(nome)) throw new Error(`alias circolare: ${[...visti, nome].join(" → ")}`);
  const alias = v.match(/^var\((--[a-z0-9-]+)\)$/);
  if (alias) return hexToken(T, alias[1], [...visti, nome]);
  if (/^#[0-9a-f]{6}$/i.test(v)) return v.toUpperCase();
  if (v.startsWith("oklch(")) return oklchHex(v);
  throw new Error(`token ${nome}: colore non riconosciuto (${v})`);
}

/** Tutti i token di colore risolti in esadecimale (gli altri restano fuori). */
export function coloriToken(T: Token): Token {
  const out: Token = {};
  for (const k of Object.keys(T)) {
    try { out[k] = hexToken(T, k); } catch { /* non è un colore semplice */ }
  }
  return out;
}
