// Eventi di analytics (doc 12, T5.7/S5-04; D-14 con le condizioni di D-129). Solo Umami, senza cookie; nessun dato personale,
// nessun testo cercato, nessuna proprietà che combini una persona con un partito. Lo script di Umami si carica solo con
// NEXT_PUBLIC_UMAMI_WEBSITE_ID e NEXT_PUBLIC_UMAMI_SRC impostate (componente Analytics): senza, `window.umami` non esiste e
// `traccia` non fa nulla. Do Not Track non spegne il conteggio (D-164, la redazione, 23/11/2026): dati senza cookie e aggregati.
import { PROGETTO } from "./site";

export interface ConfigUmami { websiteId: string; src: string; dominio: string }

/** Configurazione di Umami, o null se l'analytics è spento (sviluppo, staging, variabili assenti). */
export function configUmami(env: Record<string, string | undefined>, produzione: boolean): ConfigUmami | null {
  const websiteId = env.NEXT_PUBLIC_UMAMI_WEBSITE_ID?.trim();
  const src = env.NEXT_PUBLIC_UMAMI_SRC?.trim();
  if (!produzione || !websiteId || !src || !/^https:\/\//.test(src)) return null;
  return { websiteId, src, dominio: new URL(PROGETTO.url).hostname };
}


/** Gli eventi del piano di doc 12 realizzati nel sito, con le loro proprietà. */
export interface Eventi {
  ramo_cambiato: { valore: string };
  tema_aperto: { tema: string; origine: string };
  filtro_usato: { pagina: string; filtro: string; valore: string };
  ricerca: { lunghezza: number; n_risultati: number };
  fonte_aperta: { tipo: TipoFonte };
  segnalazione_aperta: { pagina: string };
}
// Non realizzati (doc 12, sezione «Stato al lancio»): vista_coalizione_cambiata (nessun controllo di coalizione dopo D-92,
// D-117, D-154), dataset_scaricato (nessun dataset al lancio, D-152), confronto_usato (/confronta rinviato, D-96 D5),
// condivisione (nessun pulsante di condivisione). metodologia_aperta tolto dalla redazione il 23/11/2026 (D-164) per
// risparmiare eventi del piano gratuito.

export type NomeEvento = keyof Eventi;

declare global {
  interface Window {
    umami?: { track: (evento: string, dati?: Record<string, string | number>) => void };
  }
}

/** Helper unico degli eventi (doc 12). Non lancia mai errori: l'analytics non deve rompere la pagina. */
export function traccia<E extends NomeEvento>(evento: E, dati: Eventi[E]) {
  if (typeof window === "undefined") return;
  try { window.umami?.track(evento, dati as unknown as Record<string, string | number>); } catch { /* niente */ }
}

/** Evento `ricerca` (doc 12): solo lunghezza della ricerca e numero di risultati, mai il testo cercato. */
export const tracciaRicerca = (lunghezza: number, nRisultati: number) => traccia("ricerca", { lunghezza, n_risultati: nRisultati });

/** Sezione del sito dal percorso (`pagina` degli eventi): solo il primo segmento, mai lo slug di una persona. */
export function sezioneDa(pathname: string): string {
  const s = pathname.split("/").filter(Boolean)[0];
  return s ?? "home";
}

/** Filtro cambiato (`filtro_usato`): la sezione si legge dall'indirizzo corrente. */
export function tracciaFiltro(filtro: string, valore: string | null | undefined) {
  if (typeof window === "undefined") return;
  traccia("filtro_usato", { pagina: sezioneDa(window.location.pathname), filtro, valore: valore || "tutti" });
}

export type TipoFonte = "votazione" | "atto" | "scheda" | "resoconto" | "foto" | "condizioni" | "altro";

/** Tipo del collegamento a Camera o Senato (`fonte_aperta`); null se il link non porta a Camera o Senato. */
export function tipoFonte(href: string): TipoFonte | null {
  let u: URL;
  try { u = new URL(href); } catch { return null; }
  if (!/(^|\.)(camera|senato)\.it$/.test(u.hostname)) return null;
  const p = u.pathname + u.search;
  if (/avviso-?legale/i.test(p)) return "condizioni";
  if (/fotoDefinitivo|\.jpe?g$/i.test(p)) return "foto";
  if (/stenografico|Resaula|resoconti/i.test(p)) return "resoconto";
  if (/votazione/.test(p)) return "votazione";
  if (/attocamera|\/ddl\/|\/documento\/|aic\.rdf/.test(p)) return "atto";
  if (/deputato|senatore/.test(p)) return "scheda";
  return "altro";
}

/** Id del tema da un link `/temi/<id>/`; null per gli altri link. */
export function temaDaHref(href: string): string | null {
  let u: URL;
  try { u = new URL(href, "https://x.invalid"); } catch { return null; }
  if (u.hostname !== "x.invalid" && typeof window !== "undefined" && u.host !== window.location.host) return null;
  const m = u.pathname.match(/^\/temi\/([^/]+)\/?$/);
  return m ? decodeURIComponent(m[1]) : null;
}

/** Un clic su un link: fonte_aperta, tema_aperto o segnalazione_aperta (ascoltatore unico del componente Analytics). */
export function tracciaClicLink(a: HTMLAnchorElement) {
  const href = a.getAttribute("href");
  if (!href) return;
  const pagina = sezioneDa(window.location.pathname);
  const fonte = tipoFonte(a.href);
  if (fonte) return traccia("fonte_aperta", { tipo: fonte });
  const tema = temaDaHref(href);
  if (tema) {
    const origine = a.closest("header, nav[aria-label=Principale]") ? "menu" : a.closest("footer") ? "footer" : pagina;
    return traccia("tema_aperto", { tema, origine });
  }
  if (/^\/segnala\/?(\?|#|$)/.test(href) || a.hasAttribute("data-segnala-email")) traccia("segnalazione_aperta", { pagina });
}

/** Ramo cambiato con un controllo Parlamento / Camera / Senato o Camera / Senato (`ramo_cambiato`). */
export const tracciaRamo = (valore: string) => traccia("ramo_cambiato", { valore });

/**
 * Filtri cambiati insieme (oggetto `{ chiave: valore }`): `ramo` va in ramo_cambiato, gli altri in filtro_usato. Se cambia il
 * ramo, gli altri filtri che il controllo azzera insieme (gruppo, partito) non contano come scelte: un solo evento.
 */
export function tracciaCambi(cambi: Record<string, string | null | undefined>) {
  if ("ramo" in cambi) return tracciaRamo(cambi.ramo || "tutti");
  for (const [k, v] of Object.entries(cambi)) {
    if (k === "ramo") tracciaRamo(v || "tutti");
    else tracciaFiltro(k, v);
  }
}
