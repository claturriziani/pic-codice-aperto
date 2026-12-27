"use client";
import * as D from "@radix-ui/react-dialog";
import { useCallback, useEffect, useRef, useState } from "react";
import { MAX_RISULTATI, MIN_CARATTERI, raggruppa, type RisultatoRicerca, type TipoRicerca } from "@/lib/ricerca";
import { tracciaRicerca } from "@/lib/analytics";

// Ricerca nell'header (T3.7): campo che apre una finestra (a tutta pagina su mobile) con i risultati di Pagefind
// raggruppati per tipo. Scorciatoia «/» da qualsiasi punto della pagina, tranne dentro un campo di testo.
// Pagefind si carica solo alla prima apertura (/pagefind/pagefind.js, prodotto dalla build). Nessuna foto nei risultati.
// Evento `ricerca` (doc 12) con lunghezza e numero di risultati, mai il testo, dopo una pausa nella digitazione.
// Focus all'apertura: lo mette Radix sul primo elemento della finestra, il campo. Niente `autoFocus` (S5-03): faceva un
// secondo focus durante il commit di React, con un ricalcolo forzato dell'impaginazione («Forced reflow» in console).

interface PagefindRisultato { data: () => Promise<{ url: string; meta: Record<string, string>; filters: Record<string, string[]> }> }
interface Pagefind {
  options: (o: Record<string, unknown>) => Promise<void>;
  debouncedSearch: (q: string, o?: Record<string, unknown>, ms?: number) => Promise<{ results: PagefindRisultato[] } | null>;
}

let caricamento: Promise<Pagefind> | null = null;
function caricaPagefind(): Promise<Pagefind> {
  if (!caricamento) {
    const url = "/pagefind/pagefind.js";
    caricamento = (import(/* webpackIgnore: true */ /* turbopackIgnore: true */ url) as Promise<Pagefind>)
      .then(async (pf) => { await pf.options({ excerptLength: 0 }); return pf; })
      .catch((e) => { caricamento = null; throw e; });
  }
  return caricamento;
}

const inCampoDiTesto = (el: EventTarget | null) =>
  el instanceof HTMLElement && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));

const PAUSA_EVENTO_MS = 1000;

export function Ricerca() {
  const [aperta, setAperta] = useState(false);
  const [testo, setTesto] = useState("");
  const [stato, setStato] = useState<"vuoto" | "cerca" | "pronto" | "errore">("vuoto");
  const [risultati, setRisultati] = useState<RisultatoRicerca[]>([]);
  const [totale, setTotale] = useState(0);
  const lista = useRef<HTMLDivElement>(null);
  const timerEvento = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const tasto = (e: KeyboardEvent) => {
      if (e.key === "/" && !e.metaKey && !e.ctrlKey && !e.altKey && !inCampoDiTesto(e.target)) {
        e.preventDefault();
        setAperta(true);
      }
    };
    window.addEventListener("keydown", tasto);
    return () => window.removeEventListener("keydown", tasto);
  }, []);

  useEffect(() => {
    const q = testo.trim();
    if (timerEvento.current) clearTimeout(timerEvento.current);
    if (q.length < MIN_CARATTERI) { setStato("vuoto"); setRisultati([]); setTotale(0); return; }
    let annullata = false;
    setStato("cerca");
    caricaPagefind()
      .then((pf) => pf.debouncedSearch(q, {}, 200))
      .then(async (r) => {
        if (!r || annullata) return;
        const dati = await Promise.all(r.results.slice(0, MAX_RISULTATI).map((x) => x.data()));
        if (annullata) return;
        setRisultati(dati.map((d) => ({
          url: d.url, titolo: d.meta.title ?? d.url, ramo: d.meta.ramo ?? null, data: d.meta.data ?? null, tipo: (d.filters.tipo?.[0] ?? "") as TipoRicerca,
        })));
        setTotale(r.results.length);
        setStato("pronto");
        timerEvento.current = setTimeout(() => tracciaRicerca(q.length, r.results.length), PAUSA_EVENTO_MS);
      })
      .catch(() => { if (!annullata) setStato("errore"); });
    return () => { annullata = true; };
  }, [testo]);

  const muovi = useCallback((e: React.KeyboardEvent) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const link = Array.from(lista.current?.querySelectorAll<HTMLAnchorElement>("a[data-risultato]") ?? []);
    if (!link.length) return;
    e.preventDefault();
    const i = link.indexOf(document.activeElement as HTMLAnchorElement);
    const prossimo = e.key === "ArrowDown" ? (i < 0 ? 0 : Math.min(i + 1, link.length - 1)) : i - 1;
    if (prossimo < 0) (e.currentTarget.querySelector("input") as HTMLInputElement | null)?.focus();
    else link[prossimo].focus();
  }, []);

  const gruppi = raggruppa(risultati);

  return (
    <D.Root open={aperta} onOpenChange={setAperta}>
      <D.Trigger asChild>
        <button type="button" className="ricerca-apri" aria-keyshortcuts="/">
          <span>Cerca</span>
          <kbd className="ricerca-tasto" aria-hidden="true">/</kbd>
        </button>
      </D.Trigger>
      <D.Portal>
        <D.Overlay className="dialog-sfondo" />
        <D.Content className="ricerca-finestra" aria-describedby={undefined} onKeyDown={muovi}>
          <div className="ricerca-testa">
            <D.Title className="sr-solo">Cerca nel sito</D.Title>
            <label className="ricerca-campo" htmlFor="ricerca-campo">
              <span className="sr-solo">Cerca parlamentari, gruppi, temi, votazioni principali e partiti</span>
              <input
                id="ricerca-campo" name="q" type="search" value={testo} onChange={(e) => setTesto(e.target.value)}
                placeholder="Parlamentari, gruppi, temi, votazioni, partiti"
                autoComplete="off" spellCheck={false} enterKeyHint="search"
              />
            </label>
            <D.Close className="btn-icona" aria-label="Chiudi la ricerca">×</D.Close>
          </div>
          <div ref={lista} className="ricerca-risultati" aria-live="polite">
            {stato === "vuoto" && <p className="nota">Scrivi almeno {MIN_CARATTERI} caratteri.</p>}
            {stato === "cerca" && risultati.length === 0 && <p className="nota">Ricerca in corso…</p>}
            {stato === "errore" && <p className="nota">La ricerca non è disponibile in questo momento.</p>}
            {stato === "pronto" && totale === 0 && <p className="nota">Nessun risultato.</p>}
            {stato !== "vuoto" && stato !== "errore" && gruppi.map((g) => (
              <section key={g.id} className="ricerca-gruppo" aria-labelledby={`ricerca-${g.id}`}>
                <h2 className="ricerca-gruppo-titolo" id={`ricerca-${g.id}`}>{g.etichetta}</h2>
                <ul>
                  {g.risultati.map((r) => (
                    <li key={r.url}>
                      <a data-risultato href={r.url} className="ricerca-voce" onClick={() => setAperta(false)}>
                        <span className="ricerca-voce-titolo">{r.titolo}</span>
                        {(r.ramo || r.data) && <span className="nota ricerca-voce-dettaglio">{[r.ramo, r.data].filter(Boolean).join(" · ")}</span>}
                      </a>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
            {stato === "pronto" && totale > MAX_RISULTATI && (
              <p className="nota mt-4">Primi {MAX_RISULTATI} risultati su {totale}: aggiungi una parola per restringere.</p>
            )}
          </div>
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}
