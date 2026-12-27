"use client";
// Elenco /gruppi con il selettore Camera / Senato (D-114): una lista alla volta, ramo nell'URL (?ramo=senato; Camera è la
// vista iniziale e toglie il parametro). Le due liste sono nell'HTML statico; quella non scelta ha l'attributo `hidden`
// (senza JavaScript la regola di <noscript> le mostra entrambe).
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import type { Ramo } from "@/types/data";
import type { VoceGruppo } from "@/lib/gruppi";
import { stessoNome } from "@/lib/nomi";
import { Counter } from "../ui/Counter";
import { SectionHead } from "../ui/SectionHead";
import { SegmentedControl } from "../ui/SegmentedControl";
import { tracciaRamo } from "@/lib/analytics";

const NOME_RAMO_LUNGO: Record<Ramo, string> = { camera: "Camera dei deputati", senato: "Senato della Repubblica" };
const VOCI: { id: Ramo; etichetta: string }[] = [{ id: "camera", etichetta: "Camera" }, { id: "senato", etichetta: "Senato" }];

export const ramoGruppiDaUrl = (v: string | null): Ramo => (v === "senato" ? "senato" : "camera");

type Props = { elenco: Record<Ramo, VoceGruppo[]>; colori: Record<string, string> };

export function ElencoGruppiRamo(props: Props) {
  return (
    <Suspense fallback={<Vista {...props} ramo="camera" onCambia={() => {}} />}>
      <ConUrl {...props} />
    </Suspense>
  );
}

function ConUrl(props: Props) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const ramo = ramoGruppiDaUrl(params.get("ramo"));
  const onCambia = (r: Ramo) => {
    tracciaRamo(r);
    const p = new URLSearchParams(params.toString());
    if (r === "camera") p.delete("ramo"); else p.set("ramo", r);
    const q = p.toString();
    router.replace(q ? `${pathname}?${q}` : pathname, { scroll: false });
  };
  return <Vista {...props} ramo={ramo} onCambia={onCambia} />;
}

function Vista({ elenco, colori, ramo, onCambia }: Props & { ramo: Ramo; onCambia: (r: Ramo) => void }) {
  return (
    <>
      <div data-controllo-ramo="gruppi">
        <SegmentedControl<Ramo> etichetta="Camera / Senato" voci={VOCI} valore={ramo} onCambia={onCambia} />
      </div>
      <noscript><style>{"[data-lista-ramo]{display:block!important}"}</style></noscript>
      {(Object.keys(NOME_RAMO_LUNGO) as Ramo[]).map((r) => (
        <section key={r} className="tema-sezione" aria-labelledby={`gruppi-${r}`} data-lista-ramo={r} hidden={r !== ramo}>
          <SectionHead numero="01" titolo={NOME_RAMO_LUNGO[r]} id={`gruppi-${r}`}
            sottotitolo={`${elenco[r].length} gruppi, in ordine alfabetico del nome breve.`} />
          <ul className="elenco-gruppi" data-ramo={r}>
            {elenco[r].map((g) => (
              <li key={g.id} data-gruppo={g.id}>
                {/* riga v3.1 (§9.1): pallino del colore del partito (sempre con il nome accanto, regola 8), nome serif, nome
                    ufficiale e sigla in nota, seggi con il contatore; tutta la riga porta alla pagina del gruppo */}
                <div className="voce-gruppo" data-con-collegamento={g.href ? "true" : "false"}>
                  <span className="voce-gruppo-pallino" style={{ background: colori[g.id] }} aria-hidden="true" />
                  <h3 className="voce-gruppo-nome">{g.href ? <a className="voce-gruppo-link" href={g.href}>{g.breve}</a> : g.breve}</h3>
                  <p className="voce-gruppo-seggi"><Counter valore={g.seggi} className="voce-gruppo-numero" /><span className="nota"> seggi</span></p>
                  <p className="nota voce-gruppo-esteso">
                    {stessoNome(g.breve, g.nome) ? null : <>{g.nome} · </>}Sigla: {g.sigla ?? "Dato non disponibile"}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}
