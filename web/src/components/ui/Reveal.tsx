"use client";
import { useEffect, useRef, type ReactNode } from "react";
import { movimentoRidotto } from "@/lib/useInVista";

/**
 * Comparsa al primo ingresso nel viewport: una sola volta, termina a piena opacità (addendum v2 §6).
 * Senza JavaScript o con movimento ridotto il contenuto è subito visibile; l'attesa si applica solo
 * a ciò che sta sotto la piega al caricamento.
 */
export function Reveal({ children, className }: { children: ReactNode; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || movimentoRidotto() || typeof IntersectionObserver === "undefined") return;
    if (el.getBoundingClientRect().top < window.innerHeight) return;
    el.dataset.reveal = "attesa";
    const obs = new IntersectionObserver((voci) => {
      if (!voci.some((v) => v.isIntersecting)) return;
      obs.disconnect();
      requestAnimationFrame(() => { el.dataset.reveal = "fatto"; });
    }, { rootMargin: "0px 0px -8% 0px" });
    obs.observe(el);
    return () => obs.disconnect();
  }, []);
  return <div ref={ref} className={className}>{children}</div>;
}
