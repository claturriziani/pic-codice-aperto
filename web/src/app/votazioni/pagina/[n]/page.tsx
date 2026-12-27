import type { Metadata } from "next";
import { DESCRIZIONE_VOTAZIONI, PaginaElenco } from "@/components/votazioni/PaginaElenco";
import { metadati } from "@/lib/metadati";
import { numeroPagine } from "@/lib/votazioni";

export const dynamicParams = false;
/** Pagine statiche dell'elenco delle principali dalla 2 in poi (la 1 è /votazioni/). */
export const generateStaticParams = () => Array.from({ length: numeroPagine() - 1 }, (_, i) => ({ n: String(i + 2) }));

export async function generateMetadata({ params }: { params: Promise<{ n: string }> }): Promise<Metadata> {
  const { n } = await params;
  return metadati(`Votazioni · pagina ${n}`, DESCRIZIONE_VOTAZIONI);
}

export default async function Page({ params }: { params: Promise<{ n: string }> }) {
  const { n } = await params;
  return <PaginaElenco n={Number(n)} />;
}
