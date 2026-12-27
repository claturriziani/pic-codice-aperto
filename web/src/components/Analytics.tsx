"use client";
// Umami (doc 12; D-14 con le condizioni di D-129; S5-04). Lo script si carica solo in produzione (PIC_PRODUZIONE=1) e solo se
// NEXT_PUBLIC_UMAMI_WEBSITE_ID e NEXT_PUBLIC_UMAMI_SRC sono impostate: sullo staging nessuno script. `data-domains` limita il
// conteggio al dominio del sito; Do Not Track non spegne il conteggio (D-164). Un ascoltatore unico dei clic manda
// fonte_aperta, tema_aperto e segnalazione_aperta; gli altri eventi partono dai controlli (helper `traccia`).
import Script from "next/script";
import { useEffect } from "react";
import { tracciaClicLink, type ConfigUmami } from "@/lib/analytics";

export function Analytics({ config }: { config: ConfigUmami | null }) {
  useEffect(() => {
    if (!config) return;
    const clic = (e: MouseEvent) => {
      const a = (e.target as Element | null)?.closest?.("a");
      if (a instanceof HTMLAnchorElement) tracciaClicLink(a);
    };
    document.addEventListener("click", clic, { capture: true });
    return () => document.removeEventListener("click", clic, { capture: true });
  }, [config]);

  if (!config) return null;
  return (
    <Script
      id="umami"
      src={config.src}
      strategy="afterInteractive"
      data-website-id={config.websiteId}
      data-domains={config.dominio}
    />
  );
}
