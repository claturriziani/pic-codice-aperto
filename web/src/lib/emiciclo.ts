import { identitaPartito } from "./partiti";

// Geometria dell'emiciclo: dispone N punti su file concentriche a semicerchio. La disposizione è
// illustrativa (non la pianta dell'aula, addendum v2 §7): serve solo a mostrare la composizione.
// Funzione pura e deterministica: stesso N → stessi punti, in ordine da sinistra a destra.
export interface Punto { x: number; y: number }
export interface DisposizioneSeggi {
  larghezza: number;
  altezza: number;
  /** Raggio del punto. */
  raggio: number;
  /** Centro del semicerchio (dove va il numero centrale). */
  centro: Punto;
  /** Raggio interno libero attorno al centro. */
  raggioInterno: number;
  /** Esattamente N punti, ordinati dall'angolo sinistro al destro. */
  seggi: Punto[];
}

const R_ESTERNO = 100;
const R_INTERNO_RAPPORTO = 0.4;

export function disponiSeggi(n: number): DisposizioneSeggi {
  if (!Number.isInteger(n) || n < 1) throw new Error(`[emiciclo] numero di seggi non valido: ${n}`);
  // passo medio tra i punti se riempissero la corona a semicerchio in modo uniforme
  const area = (Math.PI / 2) * R_ESTERNO ** 2 * (1 - R_INTERNO_RAPPORTO ** 2);
  const passo = Math.sqrt(area / n);
  const migliore = Math.max(1, Math.round((R_ESTERNO * (1 - R_INTERNO_RAPPORTO)) / passo + 1));
  const file = Math.min(migliore, n);
  const raggi = Array.from({ length: file }, (_, i) => (file === 1 ? R_ESTERNO : R_ESTERNO * R_INTERNO_RAPPORTO + (i * (R_ESTERNO * (1 - R_INTERNO_RAPPORTO))) / (file - 1)));
  const somma = raggi.reduce((a, b) => a + b, 0);
  // ripartizione proporzionale al raggio, con i resti più grandi (somma esattamente n)
  const quote = raggi.map((r) => (r / somma) * n);
  const conta = quote.map(Math.floor);
  const resto = n - conta.reduce((a, b) => a + b, 0);
  quote.map((q, i) => ({ i, f: q - Math.floor(q) })).sort((a, b) => b.f - a.f || b.i - a.i).slice(0, resto).forEach(({ i }) => conta[i]++);
  const passoMin = Math.min(...raggi.map((r, i) => (conta[i] > 1 ? (Math.PI * r) / (conta[i] - 1) : Infinity)), file > 1 ? (R_ESTERNO * (1 - R_INTERNO_RAPPORTO)) / (file - 1) : Infinity);
  const raggio = Math.min(Number.isFinite(passoMin) ? passoMin * 0.38 : 6, 7);
  const cx = R_ESTERNO + raggio + 2, cy = R_ESTERNO + raggio + 2;
  const punti: (Punto & { a: number; r: number })[] = [];
  raggi.forEach((r, i) => {
    const k = conta[i];
    for (let j = 0; j < k; j++) {
      const a = k === 1 ? Math.PI / 2 : j === k - 1 ? Math.PI : (Math.PI * j) / (k - 1);
      punti.push({ x: cx - r * Math.cos(a), y: cy - r * Math.sin(a), a, r });
    }
  });
  // da sinistra a destra; a pari angolo (le estremità di ogni fila) dall'interno all'esterno, così l'ultimo posto è
  // l'angolo destro della fila più esterna: i vacanti, messi in coda, stanno sempre all'estremità destra
  punti.sort((p, q) => p.a - q.a || p.r - q.r);
  // l'altezza lascia spazio all'etichetta sotto il numero centrale
  return {
    larghezza: 2 * cx, altezza: cy + raggio + 14, raggio, centro: { x: cx, y: cy },
    raggioInterno: R_ESTERNO * R_INTERNO_RAPPORTO - raggio * 1.5,
    seggi: punti.map(({ x, y }) => ({ x: +x.toFixed(2), y: +y.toFixed(2) })),
  };
}

/**
 * Testo centrale dell'emiciclo (U2b): divide `testo` in al più `maxRighe` righe larghe non più di `larghezza` (unità del
 * viewBox), con il corpo più grande tra `fsMax` e `fsMin` che lo permette. La larghezza di un carattere è stimata per
 * eccesso (0,6 del corpo: il testo si dispone in fase di build, senza misure del browser). Se il testo non sta nemmeno
 * con `fsMin`, l'ultima riga finisce con «…» (il nome intero resta nell'etichetta e per le tecnologie assistive).
 * Funzione pura: il viewBox scala in modo uniforme, quindi ciò che sta nel viewBox sta a ogni larghezza dello schermo.
 */
export const LARGHEZZA_CARATTERE = 0.6;
export function adattaTesto(testo: string, larghezza: number, fsMax: number, fsMin: number, maxRighe: number): { righe: string[]; fs: number; troncato: boolean } {
  const parole = testo.split(/\s+/).filter(Boolean);
  const disponi = (fs: number) => {
    const max = Math.max(1, Math.floor(larghezza / (fs * LARGHEZZA_CARATTERE)));
    const righe: string[] = [];
    for (const p of parole) {
      const ultima = righe.at(-1);
      if (ultima !== undefined && `${ultima} ${p}`.length <= max) righe[righe.length - 1] = `${ultima} ${p}`;
      else righe.push(p);
    }
    return { righe, max };
  };
  for (let fs = fsMax; fs >= fsMin - 1e-9; fs = Math.round((fs - 0.25) * 100) / 100) {
    const { righe, max } = disponi(fs);
    if (righe.length <= maxRighe && righe.every((r) => r.length <= max)) return { righe, fs, troncato: false };
  }
  const { righe, max } = disponi(fsMin);
  const tenute = righe.slice(0, maxRighe).map((r) => (r.length > max ? r.slice(0, max) : r));
  const ultima = tenute[tenute.length - 1];
  tenute[tenute.length - 1] = `${ultima.slice(0, Math.max(1, max - 1)).trimEnd()}…`;
  return { righe: tenute, fs: fsMin, troncato: true };
}

/** Chiave di selezione di un gruppo nell'emiciclo: il partito se ha un colore proprio (così lo stesso partito si riconosce nei due rami), altrimenti il solo gruppo. */
export function chiaveDi(gruppoId: string, partitoId: string | null | undefined) {
  return partitoId && identitaPartito(partitoId).coloreProprio ? `partito:${partitoId}` : `gruppo:${gruppoId}`;
}
