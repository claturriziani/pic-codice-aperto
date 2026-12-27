import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

/** Card: bordo linea, raggio 8, nessuna ombra a riposo; --shadow-2 all'hover se `interattiva`. Solo per elementi ripetuti o contenuti che richiedono una cornice (addendum v2 §11). */
export function Card({ interattiva = false, className, ...resto }: ComponentProps<"div"> & { interattiva?: boolean }) {
  return <div data-interattiva={interattiva} className={cn("card", className)} {...resto} />;
}
