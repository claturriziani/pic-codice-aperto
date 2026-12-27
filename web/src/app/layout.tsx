import type { Metadata } from "next";
import { Archivo, IBM_Plex_Mono, Newsreader } from "next/font/google";
import "./tokens.generated.css";
import "./globals.css";
import "./componenti.css";
import { SiteHeader } from "@/components/ui/SiteHeader";
import { GranaCarta } from "@/components/ui/GranaCarta";
import { Footer } from "@/components/Footer";
import { DESCRIZIONE_SITO, NOME_SITO, PRODUZIONE, PROGETTO } from "@/lib/site";
import { Testatina } from "@/components/ui/Testatina";
import { Analytics } from "@/components/Analytics";
import { ScattoAlClic } from "@/components/ui/ScattoAlClic";
import { configUmami } from "@/lib/analytics";

// Font del design system v3.1 (§4; A1, D-138): next/font li scarica in build e li serve dal sito, nessuna richiesta a Google
// dai visitatori (scelta della redazione del 16/11/2026). Newsreader per titoli e numeri, Archivo per il testo, IBM Plex Mono per
// occhielli, date e fonti.
// Newsreader variabile con l'asse ottico (opsz 6..72, A2): ai corpi grandi il taglio «display» delle schermate di PIC/screen
const newsreader = Newsreader({ subsets: ["latin"], style: "normal", axes: ["opsz"], variable: "--font-newsreader", display: "swap" });
// «in chiaro.» del titolo della home in Newsreader corsivo (D-139 punto 4): solo il corsivo, con l'asse ottico.
const newsreaderCorsivo = Newsreader({ subsets: ["latin"], style: "italic", axes: ["opsz"], variable: "--font-newsreader-corsivo", display: "swap", preload: false });
const archivo = Archivo({ subsets: ["latin"], weight: ["400", "500", "600", "700"], variable: "--font-archivo", display: "swap" });
const plexMono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-plex-mono", display: "swap" });

const DESCRIZIONE = DESCRIZIONE_SITO;

export const metadata: Metadata = {
  title: { default: NOME_SITO, template: `%s · ${NOME_SITO}` },
  description: DESCRIZIONE,
  // L'indirizzo del sito (canonico, anteprime social) entra solo in produzione, come il resto (D-54, D-91).
  ...(PRODUZIONE ? { metadataBase: new URL(PROGETTO.url), alternates: { canonical: "./" } } : {}),
  openGraph: { siteName: NOME_SITO, title: NOME_SITO, description: DESCRIZIONE, locale: "it_IT", type: "website", ...(PRODUZIONE ? { url: "./" } : {}) },
  twitter: { card: "summary", title: NOME_SITO, description: DESCRIZIONE },
  robots: PRODUZIONE ? { index: true, follow: true } : { index: false, follow: false },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="it" className={`${newsreader.variable} ${newsreaderCorsivo.variable} ${archivo.variable} ${plexMono.variable}`}>
      <body>
        <a href="#contenuto" className="skip-link">Vai al contenuto</a>
        <Testatina />
        <SiteHeader grana={<GranaCarta />} />
        <main id="contenuto" tabIndex={-1}>{children}</main>
        <Footer />
        <ScattoAlClic />
        <Analytics config={configUmami({ NEXT_PUBLIC_UMAMI_WEBSITE_ID: process.env.NEXT_PUBLIC_UMAMI_WEBSITE_ID, NEXT_PUBLIC_UMAMI_SRC: process.env.NEXT_PUBLIC_UMAMI_SRC }, PRODUZIONE)} />
      </body>
    </html>
  );
}
