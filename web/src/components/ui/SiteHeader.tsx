"use client";
import * as D from "@radix-ui/react-dialog";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { NavLink } from "../Controlli";
import { vociMenuAttive, voceCorrente } from "@/lib/rotte";
import { Marchio } from "./Marchio";
import { Ricerca } from "./Ricerca";

// Voci del menu di D-92 (a): una sola lista in lib/rotte.ts, con il flag `attiva` (B7). Il controllo di ramo non è
// nell'header (D-96, D12): sta nella home («La legislatura in numeri») e nelle pagine in cui cambia i numeri.
// «Temi» porta alla sezione dei temi della home (/#temi, D-114): niente più menu a tendina dei temi.
// Ricerca (T3.7): campo a destra, scorciatoia «/».
export const VOCI_MENU = vociMenuAttive();

/**
 * Header sticky: brand serif, menù slash con voce attiva, linea che compare allo scroll. Sotto i 1024 px (E, design v3.1
 * §Header: «Cerca» + ≡ 44×44) il menù è un pannello da destra (`MenuMobile`): una riga sola, nessuna voce tagliata.
 */
export function SiteHeader({ grana }: { grana?: React.ReactNode }) {
  const percorso = usePathname() ?? "/";
  const [scorso, setScorso] = useState(false);
  const rifHeader = useRef<HTMLElement>(null);

  // altezza reale dell'header (una o due righe) → --header-offset, usata da scroll-margin-top delle ancore
  useEffect(() => {
    const el = rifHeader.current;
    if (!el) return;
    let primaMisura = true;
    const misura = () => {
      const prima = document.documentElement.style.getPropertyValue("--header-offset");
      const ora = `${Math.ceil(el.getBoundingClientRect().height)}px`;
      document.documentElement.style.setProperty("--header-offset", ora);
      // il browser ha già scrollato all'ancora con il margine provvisorio: la riallinea con quello misurato
      if (primaMisura && prima !== ora && window.location.hash.length > 1) {
        document.getElementById(decodeURIComponent(window.location.hash.slice(1)))?.scrollIntoView();
      }
      primaMisura = false;
    };
    misura();
    const ro = new ResizeObserver(misura);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    const su = () => setScorso(window.scrollY > 4);
    su();
    window.addEventListener("scroll", su, { passive: true });
    return () => window.removeEventListener("scroll", su);
  }, []);

  return (
    <header ref={rifHeader} className="sito-header" data-scorrimento={scorso}>
      {grana}
      <div className="contenitore flex flex-wrap items-center gap-x-6 gap-y-1 py-2 lg:flex-nowrap" style={{ minHeight: "var(--header-h)" }}>
        <Marchio corrente={percorso === "/"} />
        <nav aria-label="Principale" className="menu-scorrevole hidden lg:block">
          <ul className="menu-slash">
            {VOCI_MENU.map((v) => {
              const attiva = voceCorrente(percorso, v);
              return (
                <li key={v.id} className="flex items-center">
                  <NavLink href={v.href} aria-current={attiva ? "page" : undefined}>{v.etichetta}</NavLink>
                </li>
              );
            })}
          </ul>
        </nav>
        {/* ricerca (T3.7) e, sotto i 1024 px, il bottone ≡ del menù (E): sulla riga del marchio */}
        <div className="ml-auto flex items-center gap-2">
          <Ricerca />
          <MenuMobile percorso={percorso} />
        </div>
      </div>
    </header>
  );
}

/**
 * Menù sotto i 1024 px (E): bottone ≡ 44×44 che apre un pannello da destra con le stesse voci di VOCI_MENU. Radix Dialog:
 * focus intrappolato e restituito al bottone, chiusura con Esc, clic fuori, × o scelta di una voce, pagina bloccata sotto.
 */
function MenuMobile({ percorso }: { percorso: string }) {
  const [aperto, setAperto] = useState(false);
  return (
    <D.Root open={aperto} onOpenChange={setAperto}>
      <D.Trigger asChild>
        <button type="button" className="menu-apri lg:hidden" aria-label="Apri il menù" data-menu-mobile="">
          <span aria-hidden="true">≡</span>
        </button>
      </D.Trigger>
      <D.Portal>
        <D.Overlay className="drawer-sfondo" />
        <D.Content className="drawer-pannello menu-pannello" aria-describedby={undefined}>
          <div className="flex items-center justify-between gap-4">
            <D.Title className="kicker">Menù</D.Title>
            <D.Close className="menu-apri" aria-label="Chiudi il menù"><span aria-hidden="true">×</span></D.Close>
          </div>
          <nav aria-label="Principale" className="mt-6">
            <ul className="menu-mobile">
              {VOCI_MENU.map((v) => (
                <li key={v.id}>
                  <NavLink href={v.href} aria-current={voceCorrente(percorso, v) ? "page" : undefined} onClick={() => setAperto(false)}>{v.etichetta}</NavLink>
                </li>
              ))}
            </ul>
          </nav>
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}

/** Nome del design system v3.1 (§1.2 delle istruzioni; A1, D-138). La testatina è in components/ui/Testatina.tsx. */
export const Header = SiteHeader;
