import { DATO_NON_DISPONIBILE } from "@/lib/format";

/** Pagina segnaposto della fase prototipo (D-54): titolo e id letti dal JSON, nessun contenuto reale. */
export function Segnaposto({ tipo, titolo, id }: { tipo: string; titolo: string | null | undefined; id?: string | null }) {
  return (
    <div className="contenitore py-12">
      <p className="text-[length:var(--fs-small)] text-gray-2">{tipo}</p>
      <h1 className="mt-2 text-[length:var(--fs-display)]">{titolo || DATO_NON_DISPONIBILE}</h1>
      {id !== undefined && <p className="mt-3 text-[length:var(--fs-small)] text-gray-2">id: <code>{id ?? DATO_NON_DISPONIBILE}</code></p>}
      <p className="mt-6 text-gray-2">Pagina segnaposto: il contenuto arriva nei prompt successivi.</p>
    </div>
  );
}
