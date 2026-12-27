"use client";
import { useEffect, useRef, useState } from "react";
import { altFoto, dimensioniFoto, FONTE_FOTO } from "@/content/foto";
import { iniziali } from "@/lib/nomi";
import type { Ramo } from "@/types/data";

/** Stato di errore della foto; un errore avvenuto prima dell'idratazione si legge da `complete` e `naturalWidth`. */
function useErroreFoto() {
  const [errore, setErrore] = useState(false);
  const img = useRef<HTMLImageElement>(null);
  useEffect(() => {
    const i = img.current;
    if (i && i.complete && i.naturalWidth === 0) setErrore(true);
  }, []);
  return { errore, setErrore, img };
}

interface Props {
  nome: string;
  cognome: string;
  /** Indirizzo ufficiale (lib/foto.ts); null = nessuna foto, si mostrano le iniziali. */
  url: string | null;
  /** Classe delle iniziali di oggi (avatar del profilo, iniziali dei membri). */
  classeIniziali: string;
  /** Classe della foto (dimensione; l'altezza segue le proporzioni dell'immagine). */
  classeFoto: string;
  /** Nelle liste la foto si carica solo quando serve. */
  lazy?: boolean;
}

/**
 * Foto ufficiale intera (D-150) o, se manca o non si carica, le iniziali di oggi (D-95): mai uno spazio vuoto. La foto è
 * decorativa nelle liste (il nome è accanto) e descritta nel profilo. Errore prima dell'idratazione: controllato con
 * `complete` e `naturalWidth` all'avvio.
 */
export function FotoParlamentare({ nome, cognome, url, classeIniziali, classeFoto, lazy }: Props) {
  const { errore, setErrore, img } = useErroreFoto();
  if (!url || errore) return <span className={classeIniziali} aria-hidden="true" data-foto-fallback="">{iniziali(nome, cognome)}</span>;
  return (
    // eslint-disable-next-line @next/next/no-img-element -- export statico: immagine esterna intera, senza ottimizzazione
    <img
      ref={img} className={classeFoto} src={url} {...dimensioniFoto(url)} alt={lazy ? "" : altFoto(`${nome} ${cognome}`)}
      loading={lazy ? "lazy" : undefined} decoding="async" referrerPolicy="no-referrer"
      onError={() => setErrore(true)} data-foto=""
    />
  );
}

/** Foto del profilo con la didascalia della fonte e il link alle condizioni d'uso; senza foto solo le iniziali. */
export function FotoProfilo({ nome, cognome, url, ramo }: { nome: string; cognome: string; url: string | null; ramo: Ramo }) {
  const { errore, setErrore, img } = useErroreFoto();
  if (!url || errore) return <span className="avatar profilo-iniziali" aria-hidden="true" data-foto-fallback="">{iniziali(nome, cognome)}</span>;
  return (
    <figure className="profilo-foto" data-foto-profilo="">
      {/* eslint-disable-next-line @next/next/no-img-element -- export statico: immagine esterna intera, senza ottimizzazione */}
      <img ref={img} className="profilo-foto-img" src={url} {...dimensioniFoto(url)} alt={altFoto(`${nome} ${cognome}`)} decoding="async"
        referrerPolicy="no-referrer" onError={() => setErrore(true)} data-foto="" />
      <figcaption className="profilo-foto-didascalia"><DidascaliaFoto rami={[ramo]} /></figcaption>
    </figure>
  );
}

/** «Foto: Camera dei deputati · condizioni d'uso ↗» (uno o due rami), con la licenza solo se l'avviso del ramo la indica. */
export function DidascaliaFoto({ rami }: { rami: Ramo[] }) {
  const fonti = rami.map((r) => FONTE_FOTO[r]);
  const licenze = rami.filter((r) => FONTE_FOTO[r].licenza);
  return (
    <span data-didascalia-foto="">
      Foto: {fonti.map((f) => f.fonte).join(" e ")}
      {licenze.length > 0 && rami.length === 1 ? <> · {FONTE_FOTO[licenze[0]].licenza}</> : null}
      {" · "}
      {rami.length === 1
        ? <a className="link" href={fonti[0].condizioni} rel="noopener" target="_blank" data-condizioni={rami[0]}>condizioni d’uso{"\u00a0"}↗</a>
        : <>condizioni d’uso:</>}
      {rami.length > 1 && rami.map((r, i) => (
          <span key={r}>{i ? "," : ""} <a className="link" href={FONTE_FOTO[r].condizioni} rel="noopener" target="_blank" data-condizioni={r}>
            {FONTE_FOTO[r].breve}{FONTE_FOTO[r].licenza ? ` (${FONTE_FOTO[r].licenza})` : ""}{"\u00a0"}↗</a></span>
        ))}
    </span>
  );
}
