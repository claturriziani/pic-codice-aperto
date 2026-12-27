import type { Metadata } from "next";
import { DESCRIZIONE_VOTAZIONI, PaginaElenco } from "@/components/votazioni/PaginaElenco";
import { metadati } from "@/lib/metadati";

export const metadata: Metadata = metadati("Votazioni", DESCRIZIONE_VOTAZIONI);

/** Elenco delle votazioni (U3): pagina 1 delle principali; filtri e «Tutte le votazioni» nel browser. */
export default function Page() {
  return <PaginaElenco n={1} />;
}
