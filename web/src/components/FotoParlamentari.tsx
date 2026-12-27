import { FOTO_PARLAMENTARI } from "@/content/foto";

/** Testo unico sulle foto dei parlamentari (content/foto.ts): Cos'è PIC e /note-legali. Testo approvato (redazione, 21/11/2026). */
export function FotoParlamentari() {
  return (
    <div className="flex flex-col gap-2" data-foto-parlamentari="">
      <p>{FOTO_PARLAMENTARI.testo}</p>
    </div>
  );
}
