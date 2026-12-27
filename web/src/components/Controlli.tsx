"use client";
// Controlli nell'URL: ?ramo=camera|senato (default parlamento), ?voti=tutte, ?soggetti=gruppi (D-102). Tutti locali: il
// controllo di ramo non è nell'header (D-96, D12) ma nella home («La legislatura in numeri») e nelle pagine dei temi.
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, type ComponentProps } from "react";
import { SegmentedControl } from "./ui/SegmentedControl";
import {
  VISTE_RAMO, VISTE_SOGGETTI, VISTE_VOTI, leggiRamoDaUrl, leggiSoggettiDaUrl, leggiVotiDaUrl, soggettiPerRamo, type VistaSoggetti,
} from "@/lib/ramo";
import { tracciaFiltro, tracciaRamo } from "@/lib/analytics";

/** Scrive un parametro nell'URL (il valore predefinito lo toglie), per esempio ?ramo=… (D-72 punto 6). */
function useImpostaParametro() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  return {
    params,
    imposta(chiave: string, valore: string, predefinito: string) {
      const p = new URLSearchParams(params.toString());
      if (valore === predefinito) p.delete(chiave);
      else p.set(chiave, valore);
      const q = p.toString();
      router.replace(q ? `${pathname}?${q}` : pathname, { scroll: false });
    },
    /** Più parametri insieme; null toglie il parametro. */
    impostaTanti(cambi: [string, string | null][]) {
      const p = new URLSearchParams(params.toString());
      for (const [k, v] of cambi) { if (v === null) p.delete(k); else p.set(k, v); }
      const q = p.toString();
      router.replace(q ? `${pathname}?${q}` : pathname, { scroll: false });
    },
  };
}

function ControlliInterni() {
  const { params, imposta } = useImpostaParametro();
  const ramo = leggiRamoDaUrl(params.get("ramo"));
  return <SegmentedControl etichetta="Parlamento / Camera / Senato" voci={VISTE_RAMO} valore={ramo} onCambia={(id) => { tracciaRamo(id); imposta("ramo", id, "parlamento"); }} />;
}

/**
 * Controllo di ramo «Parlamento / Camera / Senato» (D-52), locale (D-96, D12): sezione «La legislatura in numeri» della
 * home e pagine dei temi. Scrive ?ramo= nell'URL; nei dati statici mostra il valore predefinito fino all'idratazione.
 */
export function ControlloRamo() {
  return (
    <Suspense fallback={<div className="h-8" aria-hidden />}>
      <ControlliInterni />
    </Suspense>
  );
}

function VotiInterno() {
  const { params, imposta } = useImpostaParametro();
  const voti = leggiVotiDaUrl(params.get("voti"));
  return <SegmentedControl etichetta="Votazioni" voci={VISTE_VOTI} valore={voti} onCambia={(id) => { tracciaFiltro("voti", id); imposta("voti", id, "principali"); }} />;
}

/** Interruttore locale «Votazioni principali / Tutte le votazioni» delle posizioni dei temi (?voti=tutte, D-85). */
export function ControlloVoti() {
  return (
    <Suspense fallback={<div className="h-8" aria-hidden />}>
      <VotiInterno />
    </Suspense>
  );
}

function SoggettiInterno() {
  const { params, imposta } = useImpostaParametro();
  const ramo = leggiRamoDaUrl(params.get("ramo"));
  const { vista } = soggettiPerRamo(leggiSoggettiDaUrl(params.get("soggetti")), ramo);
  const voci = VISTE_SOGGETTI.filter((v) => v.id !== "gruppi" || ramo !== "parlamento");
  return <SegmentedControl etichetta="Soggetti" voci={voci} valore={vista} onCambia={(id: VistaSoggetti) => { tracciaFiltro("soggetti", id); imposta("soggetti", id, "partiti"); }} />;
}

/** Controllo «Partiti / Gruppi» delle posizioni del tema (D-102); «Gruppi» solo con Camera o Senato. */
export function ControlloSoggetti() {
  return (
    <Suspense fallback={<div className="h-8" aria-hidden />}>
      <SoggettiInterno />
    </Suspense>
  );
}

function LinkConStato({ href, ...resto }: ComponentProps<typeof Link> & { href: string }) {
  const params = useSearchParams();
  const p = new URLSearchParams();
  for (const k of ["ramo"]) {
    const v = params.get(k);
    if (v) p.set(k, v);
  }
  const q = p.toString();
  // l'ancora (#...) resta in coda: la query va prima
  const [percorso, ancora] = href.split("#");
  return <Link href={q ? `${percorso}?${q}${ancora ? `#${ancora}` : ""}` : href} {...resto} />;
}

/** Link interno che conserva il ramo scelto. Senza JavaScript è un link normale. */
export function NavLink({ href, ...resto }: ComponentProps<typeof Link> & { href: string }) {
  return (
    <Suspense fallback={<Link href={href} {...resto} />}>
      <LinkConStato href={href} {...resto} />
    </Suspense>
  );
}
