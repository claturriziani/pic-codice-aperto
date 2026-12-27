"use client";
import { useId, useMemo, useState, type ReactNode } from "react";
import { DATO_NON_DISPONIBILE, numero } from "@/lib/format";

export interface Colonna<R> {
  id: string;
  intestazione: string;
  /** Valore per ordinamento e ricerca. null = "Dato non disponibile". */
  valore: (riga: R) => string | number | null | undefined;
  numerica?: boolean;
  decimali?: number;
  /** Cella personalizzata (es. un chip). */
  cella?: (riga: R) => ReactNode;
  /** Colonna nascosta sotto 768 px (v3.1 §3: solo colonne essenziali su mobile). */
  soloDesktop?: boolean;
}

const classe = (c: { numerica?: boolean; soloDesktop?: boolean }) => [c.numerica ? "num" : "", c.soloDesktop ? "tbl-desktop" : ""].filter(Boolean).join(" ") || undefined;

/** Tabella ordinabile e con ricerca. Cifre tabulari a destra; valori mancanti → "Dato non disponibile", ultimi in ordinamento. */
export function DataTable<R>({ colonne, righe, chiave, didascalia, cerca = true, testoEsterno, conteggio = true }: {
  colonne: Colonna<R>[];
  righe: R[];
  chiave: (riga: R) => string;
  didascalia: string;
  cerca?: boolean;
  /** Testo di ricerca da un campo fuori dalla tabella (A2, /parlamentari): sostituisce il campo interno. */
  testoEsterno?: string;
  /** «N di M righe» sotto la tabella. */
  conteggio?: boolean;
}) {
  const [ordine, setOrdine] = useState<{ id: string; verso: 1 | -1 } | null>(null);
  const [testoInterno, setTesto] = useState("");
  const testo = testoEsterno ?? testoInterno;
  const idCerca = useId();

  const mostrate = useMemo(() => {
    const q = testo.trim().toLowerCase();
    let r = q ? righe.filter((riga) => colonne.some((c) => String(c.valore(riga) ?? "").toLowerCase().includes(q))) : righe.slice();
    if (ordine) {
      const c = colonne.find((x) => x.id === ordine.id);
      if (c) {
        r = r.slice().sort((a, b) => {
          const va = c.valore(a), vb = c.valore(b);
          if (va == null && vb == null) return 0;
          if (va == null) return 1;
          if (vb == null) return -1;
          if (typeof va === "number" && typeof vb === "number") return (va - vb) * ordine.verso;
          return String(va).localeCompare(String(vb), "it") * ordine.verso;
        });
      }
    }
    return r;
  }, [colonne, righe, ordine, testo]);

  function ordina(id: string) {
    setOrdine((o) => (o?.id === id ? (o.verso === 1 ? { id, verso: -1 } : null) : { id, verso: 1 }));
  }

  return (
    <div>
      {cerca && testoEsterno === undefined && (
        <div className="mb-3">
          <label htmlFor={idCerca} className="sr-solo">Cerca nella tabella</label>
          <input id={idCerca} type="search" className="campo" placeholder="Cerca" value={testo} onChange={(e) => setTesto(e.target.value)} />
        </div>
      )}
      <div className="scorrimento-x">
        <table className="tabella tbl">
          <caption>{didascalia}</caption>
          <thead>
            <tr>
              {colonne.map((c) => (
                <th key={c.id} scope="col" className={classe(c)} aria-sort={ordine?.id === c.id ? (ordine.verso === 1 ? "ascending" : "descending") : "none"}>
                  <button type="button" onClick={() => ordina(c.id)}>
                    {c.intestazione}{ordine?.id === c.id ? (ordine.verso === 1 ? " ↑" : " ↓") : ""}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {mostrate.map((riga) => (
              <tr key={chiave(riga)}>
                {colonne.map((c) => {
                  const v = c.valore(riga);
                  const contenuto = c.cella ? c.cella(riga) : v == null ? DATO_NON_DISPONIBILE : typeof v === "number" ? numero(v, c.decimali ?? 0) : v;
                  return <td key={c.id} className={classe(c)}>{contenuto}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {conteggio && <p className="nota mt-2" role="status">{mostrate.length} di {righe.length} righe</p>}
    </div>
  );
}
