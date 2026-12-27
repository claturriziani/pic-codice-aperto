"use client";
// Vista scelta nell'URL, condivisa da home, pagine dei temi e dei gruppi: ?ramo=, ?voti=, ?soggetti= (D-102).
// Nell'HTML statico (Suspense) c'è la vista predefinita: i valori sono nel markup anche senza JavaScript.
import { useSearchParams } from "next/navigation";
import { Suspense, type ReactNode } from "react";
import type { RamoMetrica } from "@/types/data";
import { leggiRamoDaUrl, leggiSoggettiDaUrl, leggiVotiDaUrl, type VistaSoggetti, type VistaVoti } from "@/lib/ramo";

export interface Vista { ramo: RamoMetrica; voti: VistaVoti; sogg: VistaSoggetti }

export const VISTA_PREDEFINITA: Vista = { ramo: "parlamento", voti: "principali", sogg: "partiti" };

/** La vista dall'URL; nel prerender statico (Suspense) la vista predefinita. */
export function conVista<P extends object>(Interna: (p: P & Vista) => ReactNode) {
  function DaUrl(p: P) {
    const q = useSearchParams();
    return (
      <Interna {...p} ramo={leggiRamoDaUrl(q.get("ramo"))} voti={leggiVotiDaUrl(q.get("voti"))} sogg={leggiSoggettiDaUrl(q.get("soggetti"))} />
    );
  }
  return function ConVista(p: P) {
    return <Suspense fallback={<Interna {...p} {...VISTA_PREDEFINITA} />}><DaUrl {...p} /></Suspense>;
  };
}

/** Data dell'ultima votazione disponibile della vista: il ramo scelto, o la più recente tra i due per il Parlamento. */
export function ultimaVotazione(u: { camera: string | null; senato: string | null }, ramo: RamoMetrica): string | null {
  if (ramo !== "parlamento") return u[ramo];
  const d = [u.camera, u.senato].filter((x): x is string => x !== null);
  return d.length ? d.sort().at(-1)! : null;
}
