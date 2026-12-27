// Riga di votazione nel formato unico di D-92 (c): home («Ultime votazioni», card dei temi), pagine dei temi e (U3)
// /votazioni. Contenuto: titolo (titolo_breve, titolo ufficiale del provvedimento), data e ramo, testo breve
// (oggetto_breve; l'oggetto ufficiale intero nel title e per le tecnologie assistive), esito scritto in chiaro, «Fonte ↗»
// e la nota Openpolis di D-27. Nessun testo della redazione (D-46). Tutta la riga è un collegamento alla pagina della
// votazione quando esiste (hrefVotazione, B7): il collegamento principale si estende sulla riga con un ::after, e
// «Fonte ↗» resta un collegamento distinto sopra quell'area (nessun <a> dentro un altro <a>).
import type { ReactNode } from "react";
import type { Posizione } from "@/types/data";
import { hrefVotazione } from "@/lib/rotte";
import { data, testoEsito } from "@/lib/format";
import { POSIZIONE } from "@/lib/etichette";
import { TemaIcon } from "../ui/TemaIcon";

export interface DatiRigaVotazione {
  id: string;
  ramo: "camera" | "senato";
  data: string;
  /** titolo_breve dell'export; null se il provvedimento non ha un titolo (nessun titolo inventato). */
  titolo: string | null;
  /** Oggetto ufficiale intero. */
  oggetto: string;
  /** oggetto_breve dell'export (oggetto senza formule procedurali, doc 04). */
  oggettoBreve: string;
  esito: "approvata" | "respinta" | null;
  fonteUri: string;
  /** Voti individuali da Openpolis (D-27). */
  openpolis: boolean;
  /** Testo della fonte sul voto segreto (export), se la votazione è segreta. */
  testoVotoSegreto?: string | null;
  /** Falso per le votazioni senza pagina propria (non principali, D-92 (d)): la riga non è un collegamento. */
  conPagina?: boolean;
  /** Etichetta del tipo nell'elenco /votazioni (mozioni: «Atto di indirizzo al Governo, non è una legge», U3). */
  notaTipo?: string | null;
  /** Id del tema (export); con `temaNome` la riga v3.1 scrive icona e nome del tema. */
  tema?: string | null;
  temaNome?: string | null;
  /** Etichetta del tipo di votazione (lib/etichette → etichettaTipo), per la riga v3.1; null = non scritto. */
  tipo?: string | null;
}

/** Posizione di un gruppo nella votazione (pagina del gruppo, U2b): testo sempre scritto, il quadrato solo come segno. */
export interface PosizioneInRiga {
  /** null = posizione non calcolata (tutti i membri in missione, doc 04). */
  valore: Posizione | null;
  /** Nome del gruppo alla data del voto, se diverso da quello di oggi (U2b). */
  nomeAllaData?: string | null;
  /** Etichetta prima della posizione (U4: partiti); di default «Posizione del gruppo». */
  etichetta?: string;
}

const RAMO = { camera: "Camera", senato: "Senato" } as const;
const RAMO_LUNGO = { camera: "Camera dei deputati", senato: "Senato della Repubblica" } as const;
export const NOTA_OPENPOLIS = "Non è nei dati aperti ufficiali: voti individuali da Openpolis";

/**
 * `mostraTitolo` falso: la riga sta sotto il titolo del suo provvedimento (elenco raggruppato delle pagine dei temi) e il
 * testo principale è l'oggetto breve, come per un provvedimento senza titolo.
 */
export function RigaVotazione({ v, livello = 3, mostraTitolo = true, posizione, oggettoPrima = false, variante = "posizione", barra }: {
  v: DatiRigaVotazione; livello?: 3 | 4; mostraTitolo?: boolean; posizione?: PosizioneInRiga | PosizioneInRiga[];
  /**
   * «elenco»: formato v3.1 del §7 (data e ramo in mono nella colonna di 160 px · titolo serif · testo breve · tema, tipo e
   * «Fonte ↗» · esito a destra), per «Ultime votazioni» della home, /votazioni e le pagine dei temi (A2). «posizione»: la
   * riga con la posizione del soggetto, margine e ombra colorati di D-143/D-144 (gruppi, partiti).
   */
  variante?: "elenco" | "posizione";
  /** Barra dei voti dei membri (VoteBar) sotto la posizione: «Come ha votato» di gruppi e partiti (A2). */
  barra?: ReactNode;
  /**
   * Votazioni non principali dell'elenco «Tutte» (D-114): titolo = oggetto breve della votazione, sottotitolo = titolo
   * dell'atto, poi data, ramo, esito e «Fonte ↗». Principali e pagine dei temi restano nel formato unico.
   */
  oggettoPrima?: boolean;
}) {
  const href = v.conPagina === false ? null : hrefVotazione(v.id);
  const Titolo = livello === 3 ? "h3" : "h4";
  if (variante === "elenco") return <RigaElenco v={v} href={href} Titolo={Titolo} mostraTitolo={mostraTitolo} oggettoPrima={oggettoPrima} />;
  if (oggettoPrima) return <RigaOggettoPrima v={v} href={href} Titolo={Titolo} />;
  const titolo = mostraTitolo ? v.titolo : null;
  // senza titolo del provvedimento il testo principale è l'oggetto breve (nessun titolo inventato)
  const principale = titolo ?? v.oggettoBreve;
  const conTesto = titolo !== null;
  const accorciato = v.oggettoBreve !== v.oggetto;
  // ombra colorata al passaggio (D-143): con una sola posizione (pagine di gruppi e partiti) il colore della posizione
  const unica = posizione && !Array.isArray(posizione) ? posizione.valore : undefined;
  const ombra = unica === undefined ? undefined : unica === "favorevole" || unica === "contrario" || unica === "astenuto" ? unica : "neutra";
  return (
    <article className="riga-vot" data-votazione={v.id} data-ramo={v.ramo} data-esito={v.esito ?? ""} data-con-collegamento={href ? "true" : "false"} data-ombra={ombra}>
      <Titolo className="riga-vot-titolo" title={!conTesto && accorciato ? v.oggetto : undefined}>
        {href ? <a className="riga-vot-link" href={href}>{principale}</a> : principale}
        {!conTesto && accorciato && <span className="sr-solo">. Oggetto ufficiale: {v.oggetto}</span>}
      </Titolo>
      <p className="riga-vot-meta nota">
        <span className="cifre">{data(v.data)}</span><span aria-hidden="true"> · </span>
        <span>{RAMO[v.ramo]}</span><span aria-hidden="true"> · </span>
        <strong className="riga-vot-esito" data-esito={v.esito ?? ""}>{testoEsito(v.esito)}</strong>
      </p>
      {conTesto && (
        <p className="riga-vot-testo" title={accorciato ? v.oggetto : undefined}>
          {accorciato ? <><span aria-hidden="true">{v.oggettoBreve}</span><span className="sr-solo">Oggetto ufficiale: {v.oggetto}</span></> : v.oggettoBreve}
        </p>
      )}
      {posizione && (Array.isArray(posizione) ? posizione : [posizione]).map((pos, i) => (
        <p key={i} className="riga-vot-posizione" data-posizione={pos.valore ?? "non_calcolata"}>
          {pos.nomeAllaData && <span className="nota">Gruppo alla data: {pos.nomeAllaData} · </span>}
          <span className="nota">{pos.etichetta ?? "Posizione del gruppo"}: </span>
          {pos.valore
            ? <><i className="posizione-quadrato" data-posizione={pos.valore} aria-hidden="true" /><strong>{POSIZIONE[pos.valore]}</strong></>
            : <strong>Posizione non calcolata (tutti i membri in missione)</strong>}
        </p>
      ))}
      {barra}
      {v.notaTipo && <p className="nota riga-vot-segreto" data-nota-tipo="true">{v.notaTipo}</p>}
      {v.testoVotoSegreto && <p className="nota riga-vot-segreto" data-voto-segreto="true">{v.testoVotoSegreto}</p>}
      <p className="nota riga-vot-fonte">
        <a className="link" href={v.fonteUri} target="_blank" rel="noopener noreferrer">Fonte ↗<span className="sr-solo"> (si apre in una nuova scheda)</span></a>
        {v.openpolis && <span data-openpolis="true"> · {NOTA_OPENPOLIS}</span>}
      </p>
    </article>
  );
}

/** Riga con l'oggetto breve come titolo e il titolo dell'atto come sottotitolo (D-114, elenco «Tutte»). */
function RigaOggettoPrima({ v, href, Titolo }: { v: DatiRigaVotazione; href: string | null; Titolo: "h3" | "h4" }) {
  const accorciato = v.oggettoBreve !== v.oggetto;
  return (
    <article className="riga-vot" data-votazione={v.id} data-ramo={v.ramo} data-esito={v.esito ?? ""} data-con-collegamento={href ? "true" : "false"} data-oggetto-prima="true">
      <Titolo className="riga-vot-titolo" title={accorciato ? v.oggetto : undefined}>
        {href ? <a className="riga-vot-link" href={href}>{v.oggettoBreve}</a> : v.oggettoBreve}
        {accorciato && <span className="sr-solo">. Oggetto ufficiale: {v.oggetto}</span>}
      </Titolo>
      {v.titolo && <p className="riga-vot-testo riga-vot-atto"><span className="sr-solo">Atto: </span>{v.titolo}</p>}
      <p className="riga-vot-meta nota">
        <span className="cifre">{data(v.data)}</span><span aria-hidden="true"> · </span>
        <span>{RAMO[v.ramo]}</span><span aria-hidden="true"> · </span>
        <strong className="riga-vot-esito" data-esito={v.esito ?? ""}>{testoEsito(v.esito)}</strong>
      </p>
      {v.notaTipo && <p className="nota riga-vot-segreto" data-nota-tipo="true">{v.notaTipo}</p>}
      {v.testoVotoSegreto && <p className="nota riga-vot-segreto" data-voto-segreto="true">{v.testoVotoSegreto}</p>}
      <p className="nota riga-vot-fonte">
        <a className="link" href={v.fonteUri} target="_blank" rel="noopener noreferrer">Fonte ↗<span className="sr-solo"> (si apre in una nuova scheda)</span></a>
        {v.openpolis && <span data-openpolis="true"> · {NOTA_OPENPOLIS}</span>}
      </p>
    </article>
  );
}

/**
 * Riga v3.1 (§7, A2): colonna di 160 px con data e ramo in mono; al centro titolo serif, testo breve, tema (icona e nome),
 * tipo e «Fonte ↗»; a destra l'esito rettangolare (D-142). Su mobile tutto in colonna, esito in fondo. Tutta la riga è il
 * collegamento alla pagina della votazione quando esiste; «Fonte ↗» resta un collegamento distinto sopra quell'area.
 * `oggettoPrima` (votazioni non principali, D-114): titolo = oggetto breve, testo = titolo dell'atto.
 */
function RigaElenco({ v, href, Titolo, mostraTitolo, oggettoPrima }: { v: DatiRigaVotazione; href: string | null; Titolo: "h3" | "h4"; mostraTitolo: boolean; oggettoPrima: boolean }) {
  const accorciato = v.oggettoBreve !== v.oggetto;
  const titolo = oggettoPrima ? v.oggettoBreve : (mostraTitolo ? v.titolo : null) ?? v.oggettoBreve;
  const titoloEOggetto = oggettoPrima || titolo === v.oggettoBreve;
  const testo = oggettoPrima ? v.titolo : titoloEOggetto ? null : v.oggettoBreve;
  return (
    <article className="riga-vot riga-elenco" data-votazione={v.id} data-ramo={v.ramo} data-esito={v.esito ?? ""} data-con-collegamento={href ? "true" : "false"} data-oggetto-prima={oggettoPrima || undefined}>
      <p className="riga-elenco-quando"><span className="cifre">{data(v.data)}</span> <span>{RAMO_LUNGO[v.ramo]}</span></p>
      <div className="riga-elenco-corpo">
        <Titolo className="riga-vot-titolo" title={titoloEOggetto && accorciato ? v.oggetto : undefined}>
          {href ? <a className="riga-vot-link" href={href}>{titolo}</a> : titolo}
          {titoloEOggetto && accorciato && <span className="sr-solo">. Oggetto ufficiale: {v.oggetto}</span>}
        </Titolo>
        {testo && (
          <p className={oggettoPrima ? "riga-vot-testo riga-vot-atto" : "riga-vot-testo"} title={!oggettoPrima && accorciato ? v.oggetto : undefined}>
            {oggettoPrima ? <><span className="sr-solo">Atto: </span>{testo}</>
              : accorciato ? <><span aria-hidden="true">{testo}</span><span className="sr-solo">Oggetto ufficiale: {v.oggetto}</span></> : testo}
          </p>
        )}
        {v.notaTipo && <p className="nota riga-vot-segreto" data-nota-tipo="true">{v.notaTipo}</p>}
        {v.testoVotoSegreto && <p className="nota riga-vot-segreto" data-voto-segreto="true">{v.testoVotoSegreto}</p>}
        <p className="nota riga-elenco-info">
          {v.tema && v.temaNome && <span className="riga-elenco-tema" data-tema={v.tema}><TemaIcon tema={v.tema} size={22} />{v.temaNome}</span>}
          {v.tipo && <span data-tipo-votazione="true">{v.tema && v.temaNome ? "· " : ""}{v.tipo}</span>}
          <span className="riga-vot-fonte">{(v.tema && v.temaNome) || v.tipo ? "· " : ""}<a className="link" href={v.fonteUri} target="_blank" rel="noopener noreferrer">Fonte ↗<span className="sr-solo"> (si apre in una nuova scheda)</span></a></span>
          {v.openpolis && <span data-openpolis="true">· {NOTA_OPENPOLIS}</span>}
        </p>
      </div>
      <p className="riga-elenco-esito"><strong className="riga-vot-esito" data-esito={v.esito ?? ""}>{testoEsito(v.esito)}</strong></p>
    </article>
  );
}
