"use client";
// Selettore Camera / Senato con lo stato nell'URL (?ramo=senato; Camera è la vista iniziale e toglie il parametro), come
// /gruppi (components/gruppi/ElencoGruppiRamo.tsx, D-114). Le due sezioni sono nell'HTML statico; quella non scelta ha
// `hidden` (senza JavaScript la regola di <noscript> le mostra entrambe). Usato dalla pagina del partito (U4).
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, type ReactNode } from "react";
import type { Ramo } from "@/types/data";
import { SegmentedControl } from "./SegmentedControl";
import { tracciaRamo } from "@/lib/analytics";

const VOCI: { id: Ramo; etichetta: string }[] = [{ id: "camera", etichetta: "Camera" }, { id: "senato", etichetta: "Senato" }];
export const ramoDaUrl = (v: string | null): Ramo => (v === "senato" ? "senato" : "camera");

interface Props { sezioni: Record<Ramo, ReactNode>; nome: string }

export function SezioniRamo(props: Props) {
  return <Suspense fallback={<Vista {...props} ramo="camera" onCambia={() => {}} />}><ConUrl {...props} /></Suspense>;
}

function ConUrl(props: Props) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const onCambia = (r: Ramo) => {
    tracciaRamo(r);
    const p = new URLSearchParams(params.toString());
    if (r === "camera") p.delete("ramo"); else p.set("ramo", r);
    const q = p.toString();
    router.replace(q ? `${pathname}?${q}` : pathname, { scroll: false });
  };
  return <Vista {...props} ramo={ramoDaUrl(params.get("ramo"))} onCambia={onCambia} />;
}

function Vista({ sezioni, nome, ramo, onCambia }: Props & { ramo: Ramo; onCambia: (r: Ramo) => void }) {
  return (
    <>
      <div className="mt-6" data-controllo-ramo={nome}>
        <SegmentedControl<Ramo> etichetta="Camera / Senato" voci={VOCI} valore={ramo} onCambia={onCambia} />
      </div>
      <noscript><style>{`[data-sezione-ramo="${nome}"]{display:block!important}`}</style></noscript>
      {VOCI.map((v) => (
        <div key={v.id} data-sezione-ramo={nome} data-ramo={v.id} hidden={v.id !== ramo}>{sezioni[v.id]}</div>
      ))}
    </>
  );
}
