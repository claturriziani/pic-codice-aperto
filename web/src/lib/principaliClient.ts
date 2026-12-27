// Testo delle votazioni principali per i componenti client (U4): /dati/votazioni/principali.json, scritto prima della
// build da scripts/copia-dati-pubblici.mjs con la stessa fonte di lib/votazioni.ts → leggiPrincipali. Caricato una volta
// sola, su richiesta (profili dei parlamentari); nessun modulo server importato qui.
import type { DatiRigaVotazione } from "@/components/votazioni/RigaVotazione";

type Riga = [string, string, string | null, string, "a" | "r" | null, "c" | "s", string, 0 | 1, string];

let promessa: Promise<Map<string, DatiRigaVotazione>> | null = null;
export function caricaPrincipali(): Promise<Map<string, DatiRigaVotazione>> {
  promessa ??= fetch("/dati/votazioni/principali.json")
    .then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
    .then((x: { votazioni: Riga[] }) => new Map(x.votazioni.map(([id, data, titolo, oggettoBreve, e, r, fonteUri, op, oggetto]) => [id, {
      id, ramo: r === "s" ? "senato" : "camera", data, titolo, oggetto, oggettoBreve, esito: e === "a" ? "approvata" : e === "r" ? "respinta" : null,
      fonteUri, openpolis: op === 1,
    } satisfies DatiRigaVotazione])));
  promessa.catch(() => { promessa = null; });
  return promessa;
}
