import { PROGETTO } from "@/lib/site";
import { ANCORE, hrefMetodologia } from "@/lib/metodologia";
// «La metodologia in breve» della home e «La metodologia in 6 punti» di Cos'è PIC (doc 18, A2, approvato dalla redazione il
// 18/11/2026): stessi sei testi nei due punti. Le domande frequenti sono state tolte dal sito il 18/11/2026 (doc 18, J4):
// i pannelli «Come lo calcoliamo» e la pagina Cos'è PIC ne coprono le risposte.

export interface PuntoCardine { titolo: string; testo: string; href: string; link: string }

const inPic = (a: Parameters<typeof hrefMetodologia>[0]) => hrefMetodologia(a);

export const PUNTI_CARDINE: PuntoCardine[] = [
  { titolo: "Fonti ufficiali", testo: "I dati vengono dai dati aperti della Camera dei deputati e del Senato della Repubblica.", href: inPic(ANCORE.fonti), link: "Le fonti →" },
  { titolo: "Regole uguali per tutti", testo: "Le stesse formule valgono per ogni gruppo, partito e parlamentare.", href: inPic(ANCORE.voci), link: "Le voci del sito →" },
  { titolo: "Solo dati. No rumore", testo: "Vengono esposti solo i dati ufficiali, nessun punteggio ideologico o interpretazione.", href: inPic(ANCORE.visione), link: "Visione e obiettivi →" },
  { titolo: "Un dato mancante non diventa zero", testo: "Dove il dato non c’è, scriviamo «Dato non disponibile».", href: inPic(ANCORE.visione), link: "Visione e obiettivi →" },
  { titolo: "Tutto è verificabile", testo: "Ogni votazione porta alla fonte ufficiale e ogni regola di calcolo è scritta in Cos’è PIC.", href: inPic(ANCORE.voci), link: "Le voci del sito →" },
  { titolo: "Tutto si può correggere", testo: `Se trovi un dato sbagliato, scrivi a ${PROGETTO.email}: lo verifichiamo e, se serve, lo correggiamo.`, href: "/segnala/", link: "Segnala un errore →" },
];
