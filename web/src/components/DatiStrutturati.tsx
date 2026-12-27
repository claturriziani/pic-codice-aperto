// Dati strutturati JSON-LD (S5-03, T5.4; D-169). Solo fatti già scritti nella pagina, dai dati ufficiali: nessun giudizio,
// nessuna metrica. `<` è scritto come <, così il testo non può chiudere lo <script> (lo script non si esegue: la CSP
// non cambia).
import { DESCRIZIONE_SITO, NOME_SITO, PRODUZIONE, PROGETTO } from "@/lib/site";
import type { Ramo } from "@/types/data";

/** Solo in produzione, come gli altri indirizzi del sito (D-54, D-91): sullo staging nessun JSON-LD. */
export function JsonLd({ dati }: { dati: Record<string, unknown> }) {
  if (!PRODUZIONE) return null;
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(dati).replace(/</g, "\\u003c") }} />;
}

/** Sito (home): WebSite con nome, indirizzo, descrizione e lingua. */
export const datiSito = () => ({
  "@context": "https://schema.org", "@type": "WebSite",
  name: NOME_SITO, alternateName: PROGETTO.sigla, url: `${PROGETTO.url}/`, description: DESCRIZIONE_SITO, inLanguage: "it",
});

const RAMO_ORG = {
  camera: { "@type": "GovernmentOrganization", name: "Camera dei deputati", url: "https://www.camera.it" },
  senato: { "@type": "GovernmentOrganization", name: "Senato della Repubblica", url: "https://www.senato.it" },
} as const;

/** Parlamentare: Person con nome, cognome, qualifica e ramo (solo se in carica: sono dati di oggi) e scheda nei dati ufficiali. */
export function datiPersona(p: { id: string; nome: string; cognome: string; ramo: Ramo; inCarica: boolean; fonteUri: string | null }, qualifica: string) {
  return {
    "@context": "https://schema.org", "@type": "Person",
    name: `${p.nome} ${p.cognome}`, givenName: p.nome, familyName: p.cognome,
    url: `${PROGETTO.url}/parlamentari/${p.id}/`,
    ...(p.inCarica ? { jobTitle: qualifica.charAt(0).toUpperCase() + qualifica.slice(1), memberOf: RAMO_ORG[p.ramo] } : {}),
    ...(p.fonteUri ? { sameAs: [p.fonteUri] } : {}),
  };
}
