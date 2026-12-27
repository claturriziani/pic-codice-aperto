// Icone dei temi (design system v3.1 §2-bis; A1, D-138): unico punto del codice che associa gli id dei temi dell'export
// alle icone, come lib/partiti.ts per i colori dei partiti (D-72, D-73).

/** Id del tema nell'export (data/mappature/temi.csv) → slug dell'icona (corrispondenza indicata dalla redazione il 16/11/2026, D-138). */
export const ICONA_TEMA: Record<string, string> = {
  "economia-fisco": "economia-fisco",
  "lavoro-welfare": "lavoro",
  "sanita": "sanita",
  "istruzione-cultura": "scuola",
  "ambiente-energia": "ambiente-energia",
  "territorio-infrastrutture": "infrastrutture",
  "imprese-agricoltura": "imprese",
  "giustizia-sicurezza": "giustizia",
  "esteri-difesa-ue": "esteri-difesa",
  "istituzioni-riforme": "istituzioni",
};

/** Tracciati dei dieci temi per slug dell'icona (docs/11_DESIGN_v3.1.md §2-bis). */
export const TEMA_PATHS: Record<string, string> = {
  "ambiente-energia": "M5 19c0-8 6-14 14-14 0 8-6 14-14 14Z M5 19l7-7 M13 8l-2 4h3l-2 4",
  "economia-fisco": "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18Z M15.5 8.5a4.5 4.5 0 1 0 0 7 M7 10.8h6 M7 13.2h6",
  "esteri-difesa": "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18Z M3 12h18 M12 3c3 3 3 15 0 18 M12 3c-3 3-3 15 0 18",
  "giustizia": "M12 4v16 M8 20h8 M5 7h14 M5 7l-3 6a3 3 0 0 0 6 0Z M19 7l-3 6a3 3 0 0 0 6 0Z",
  "imprese": "M3 20V10l5 3v-3l5 3V5h4l1 15Z M3 20h18 M15 16h1",
  "infrastrutture": "M2 18h20 M4 18v-7 M20 18v-7 M2 11h20 M4 11c4 5 12 5 16 0 M8 14.5V18 M12 15.5V18 M16 14.5V18",
  "istituzioni": "M3 9l9-5 9 5Z M5 9v9 M9.5 9v9 M14.5 9v9 M19 9v9 M3 20h18",
  "lavoro": "M3 7h18v12H3Z M9 7V5h6v2 M3 12h18 M11 12v2h2v-2",
  "sanita": "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18Z M12 7.5v9 M7.5 12h9",
  "scuola": "M3 6c3-1 6-1 9 1 3-2 6-2 9-1v12c-3-1-6-1-9 1-3-2-6-2-9-1Z M12 7v12",
};
