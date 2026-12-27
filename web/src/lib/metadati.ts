// Metadati di una pagina (istruzioni v3.1 §1.3; A2): title, description, og:title, og:description e i campi Twitter.
// L'oggetto openGraph di una pagina sostituisce quello del layout: si ripetono nome del sito, lingua e tipo.
import type { Metadata } from "next";
import { NOME_SITO, PRODUZIONE } from "./site";

export function metadati(titolo: string, descrizione: string): Metadata {
  return {
    title: titolo, description: descrizione,
    openGraph: { siteName: NOME_SITO, title: titolo, description: descrizione, locale: "it_IT", type: "website", ...(PRODUZIONE ? { url: "./" } : {}) },
    twitter: { card: "summary", title: titolo, description: descrizione },
  };
}
