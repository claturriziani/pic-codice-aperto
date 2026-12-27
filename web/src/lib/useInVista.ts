"use client";
// Ingresso nel viewport e movimento ridotto: base di contatori, anelli e Reveal.
import { useEffect, useRef, useState } from "react";

export function movimentoRidotto(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true;
}

/** Durata (ms) letta da un token di movimento, es. "--t-count". 0 con movimento ridotto. */
export function durataToken(nome: string, predefinita: number): number {
  if (typeof window === "undefined") return predefinita;
  const v = getComputedStyle(document.documentElement).getPropertyValue(nome).trim();
  const m = /^([\d.]+)(ms|s)$/.exec(v);
  if (!m) return predefinita;
  return m[2] === "s" ? parseFloat(m[1]) * 1000 : parseFloat(m[1]);
}

const easeCubico = (t: number) => 1 - (1 - t) ** 3;

/** Dal lancio alla fine dell'animazione al massimo una volta. */
export const PARTENZA = 0.6;

/**
 * Progresso 0..1 di un'animazione che parte una sola volta quando l'elemento entra in vista.
 * Il valore iniziale (SSR, no-JS, movimento ridotto, fuori vista) è 1: il valore finale è sempre nell'HTML.
 * L'animazione parte da PARTENZA (mai da 0): non compare mai uno 0 provvisorio (addendum v2 §9, CLAUDE.md regola 8).
 */
export function useProgressoIngresso<T extends Element>(tokenDurata: string, durataPredefinita: number) {
  const ref = useRef<T | null>(null);
  const [p, setP] = useState(1);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const durata = movimentoRidotto() ? 0 : durataToken(tokenDurata, durataPredefinita);
    if (durata <= 0) return;
    let raf = 0;
    const obs = new IntersectionObserver((voci) => {
      if (!voci.some((v) => v.isIntersecting)) return;
      obs.disconnect();
      const t0 = performance.now();
      const passo = (t: number) => {
        const x = Math.min(1, (t - t0) / durata);
        setP(PARTENZA + (1 - PARTENZA) * easeCubico(x));
        if (x < 1) raf = requestAnimationFrame(passo);
      };
      setP(PARTENZA);
      raf = requestAnimationFrame(passo);
    }, { threshold: 0.4 });
    obs.observe(el);
    return () => { obs.disconnect(); cancelAnimationFrame(raf); };
  }, [tokenDurata, durataPredefinita]);
  return { ref, p };
}
