import { percentuale, numero } from "@/lib/format";
import { POCHI_DATI, POSIZIONE } from "@/lib/etichette";
import { Tooltip } from "../ui/Tooltip";
import { EmptyState } from "../ui/EmptyState";

/**
 * Valori della barra. Con `tipo="voti"` sono conteggi di voti individuali in una votazione (PosizioneSoggetto: «diviso» non
 * c'è, è una posizione del soggetto e non un voto); con `tipo="quote"` sono le quote del profilo per tema (doc 04 §Profilo per
 * tema: sei quote che sommano a 100, «diviso» compreso).
 */
export interface ValoriPosizione { favorevoli: number; astenuti: number; contrari: number; assenti: number; non_votanti?: number; divisi?: number; missione?: number }
type Chiave = "favorevole" | "astenuto" | "contrario" | "diviso" | "non_votante" | "assente" | "missione";

/** Etichette dei segmenti: le posizioni del doc 04 più «In missione» (conteggi di una votazione, U3). */
const ETICHETTA: Record<Chiave, string> = { ...POSIZIONE, missione: "In missione" };

/** Ordine dei segmenti e della legenda; le etichette sono quelle di lib/etichette.ts (POSIZIONE, doc 04). */
export const SEGMENTI: { chiave: Chiave; campo: keyof ValoriPosizione }[] = [
  { chiave: "favorevole", campo: "favorevoli" },
  { chiave: "astenuto", campo: "astenuti" },
  { chiave: "contrario", campo: "contrari" },
  { chiave: "diviso", campo: "divisi" },
  { chiave: "non_votante", campo: "non_votanti" },
  { chiave: "assente", campo: "assenti" },
];

/**
 * Segmenti dei conteggi di una votazione (pagina della votazione, U3): le sei categorie di `posizioni_gruppi`
 * (favorevoli, astenuti, contrari, presenti non votanti, assenti, in missione); «diviso» non c'è (non è un voto).
 */
export const SEGMENTI_VOTAZIONE: { chiave: Chiave; campo: keyof ValoriPosizione }[] = [
  { chiave: "favorevole", campo: "favorevoli" },
  { chiave: "astenuto", campo: "astenuti" },
  { chiave: "contrario", campo: "contrari" },
  { chiave: "non_votante", campo: "non_votanti" },
  { chiave: "assente", campo: "assenti" },
  { chiave: "missione", campo: "missione" },
];

/** Comando sul nome (pagina della votazione, D-114): il nome è un pulsante che apre il dettaglio del soggetto nella pagina. */
export interface ComandoNome { onClick: () => void; premuto: boolean; controlla: string; attributi?: Record<string, string> }

/** Nome del soggetto accanto alla barra: nome breve visibile, nome completo nel title e per le tecnologie assistive. */
export function NomeSoggetto({ nome, completo, href, azione, periodo }: { nome: string; completo?: string | null; href?: string | null; azione?: ComandoNome; periodo?: string | null }) {
  const testo = completo
    ? <><span aria-hidden="true">{nome}</span><span className="sr-solo">{completo}</span></>
    : nome;
  return (
    <div className="posizione-nome" title={completo ?? undefined}>
      {azione
        ? <button type="button" className="link nota-bottone posizione-nome-bottone" aria-expanded={azione.premuto} aria-controls={azione.premuto ? azione.controlla : undefined} onClick={azione.onClick} {...azione.attributi}>{testo}</button>
        : href ? <a className="link" href={href}>{testo}</a> : testo}
      {/* periodo del partito nel ramo (D-165), sotto il nome */}
      {periodo && <span className="nota block font-normal cifre" data-periodo="true">{periodo}</span>}
    </div>
  );
}

/** Legenda delle sei categorie, con il segno grafico di ciascuna (colori solo --vote-*, sempre con l'etichetta). */
export function LegendaPosizioni({ className, segmenti = SEGMENTI }: { className?: string; segmenti?: typeof SEGMENTI }) {
  return (
    <ul className={`posizione-legenda ${className ?? ""}`} aria-label="Legenda delle posizioni">
      {segmenti.map((s) => (
        <li key={s.chiave}><i className="posizione-quadrato" data-posizione={s.chiave} aria-hidden="true" />{ETICHETTA[s.chiave]}</li>
      ))}
    </ul>
  );
}

/**
 * Barra impilata favorevole → astenuto → contrario → diviso → presenti non votanti → assente, 2 px di stacco (D-73 punto 4:
 * completa secondo il doc 04). Colori: solo --vote-* (assente tratteggiato, presenti non votanti pieno nello stesso grigio,
 * diviso solo contorno). L'identità del soggetto sta nel nome, in un'area distinta, mai con il suo colore accanto alla barra
 * (addendum v2 §8). Sotto la barra i valori diversi da zero; tutte le categorie sono nella legenda e nella tabella per le
 * tecnologie assistive. Le percentuali sono sulla somma dei valori.
 */
export function PositionBar({ nome, nomeCompleto, valori, conteggi, tipo = "voti", nota, motivo, href, azioneNome, segmenti = SEGMENTI, conNumeri = false, periodo }: {
  /** Nome mostrato (breve nelle viste strette, D-87). */
  nome: string;
  /** Pagina del soggetto: il nome diventa un collegamento solo se la pagina esiste (B7, D-102). */
  href?: string | null;
  /** Il nome come pulsante che apre il dettaglio nella pagina (pagina della votazione, D-114); prevale su `href`. */
  azioneNome?: ComandoNome;
  /** Nome completo, nel tooltip e nel testo per le tecnologie assistive, se diverso dal nome mostrato. */
  nomeCompleto?: string;
  valori?: ValoriPosizione | null;
  /** Sinonimo di `valori` (conteggi di una votazione). */
  conteggi?: ValoriPosizione | null;
  tipo?: "voti" | "quote";
  /** Testo dopo i valori, per esempio «su 19 votazioni principali». */
  nota?: string;
  motivo?: string | null;
  /** Categorie della barra (SEGMENTI_VOTAZIONE nella pagina della votazione). */
  segmenti?: typeof SEGMENTI;
  /** Sotto la barra i conteggi oltre alle percentuali (pagina della votazione). */
  conNumeri?: boolean;
  /** Sotto il nome: periodo del partito nel ramo (D-165). */
  periodo?: string | null;
}) {
  const v = valori ?? conteggi ?? null;
  const val = (c: keyof ValoriPosizione) => (v ? v[c] ?? 0 : 0);
  const totale = v ? segmenti.reduce((s, x) => s + val(x.campo), 0) : 0;
  const completo = nomeCompleto && nomeCompleto !== nome ? nomeCompleto : null;
  const testaNome = <NomeSoggetto nome={nome} completo={completo} href={href} azione={azioneNome} periodo={periodo} />;
  if (!v || totale <= 0) {
    return (
      <div className="posizione-riga">
        {testaNome}
        <EmptyState motivo={motivo} />
      </div>
    );
  }
  const pct = (n: number) => percentuale((n / totale) * 100);
  const dettaglio = (n: number) => (tipo === "quote" ? pct(n) : `${numero(n)} su ${numero(totale)} (${pct(n)})`);
  return (
    <div className="posizione-riga" data-tipo={tipo}>
      {testaNome}
      <div>
        <div className="posizione-barra" aria-hidden="true">
          {segmenti.filter((s) => val(s.campo) > 0).map((s) => (
            <Tooltip key={s.chiave} contenuto={`${ETICHETTA[s.chiave]}: ${dettaglio(val(s.campo))}`}>
              <div className="posizione-seg" data-posizione={s.chiave} style={{ flex: `${val(s.campo)} 1 0` }} />
            </Tooltip>
          ))}
        </div>
        <div className="posizione-valori">
          {segmenti.filter((s) => val(s.campo) > 0).map((s) => (
            <span key={s.chiave} data-categoria={s.chiave}>
              <i className="posizione-quadrato" data-posizione={s.chiave} aria-hidden="true" />
              {ETICHETTA[s.chiave]} {conNumeri ? <><span className="cifre" data-conteggio={val(s.campo)}>{numero(val(s.campo))}</span> ({pct(val(s.campo))})</> : pct(val(s.campo))}
            </span>
          ))}
          {nota && <span className="posizione-nota">{nota}</span>}
        </div>
        {/* una tabella non si restringe a 1 px: il contenitore nascosto è un div (nessuno scorrimento orizzontale su mobile) */}
        <div className="sr-solo"><table>
          <caption>Posizioni di {completo ?? nome}{nota ? `, ${nota}` : ""}</caption>
          <thead><tr><th scope="col">Posizione</th>{tipo === "voti" && <th scope="col">Conteggio</th>}<th scope="col">Percentuale</th></tr></thead>
          <tbody>
            {segmenti.map((s) => (
              <tr key={s.chiave}><th scope="row">{ETICHETTA[s.chiave]}</th>{tipo === "voti" && <td>{numero(val(s.campo))}</td>}<td>{pct(val(s.campo))}</td></tr>
            ))}
          </tbody>
        </table></div>
      </div>
    </div>
  );
}

/**
 * Riga «Pochi dati» (D-76, D-85): un profilo calcolato su meno di `soglia` votazioni non mostra la barra ma il numero di
 * votazioni. Condivisa dalla pagina del tema e dal profilo del parlamentare (C, D-138). `conteggio` è il testo del numero,
 * per esempio «3 votazioni principali del tema».
 */
export function RigaPochiDati({ id, nome, completo, href, n, soglia, conteggio, periodo }: {
  id: string; nome: string; completo?: string | null; href?: string | null; n: number; soglia: number; conteggio: string; periodo?: string | null;
}) {
  return (
    <div className="posizione-riga" data-pochi-dati="true" data-n={n} data-soggetto={id}>
      <NomeSoggetto nome={nome} completo={completo} href={href} periodo={periodo} />
      <p className="vuoto piccolo"><strong>{POCHI_DATI}</strong><span>{`${conteggio} con una posizione (meno di ${numero(soglia)})`}</span></p>
    </div>
  );
}

/**
 * Barra di voto v3.1 (§7: 10 px, 2 px di stacco, sotto i valori con conteggi e percentuali; A2): i voti dei membri di un
 * gruppo o di un partito in una votazione, nelle righe di «Come ha votato». Solo colori di voto (--vote-*), mai il colore
 * del soggetto (regola 8); ogni segmento ha la sua etichetta scritta sotto. Senza tooltip: la riga intera è un collegamento.
 */
export function VoteBar({ conteggi, etichetta }: { conteggi: ValoriPosizione; etichetta: string }) {
  const val = (c: keyof ValoriPosizione) => conteggi[c] ?? 0;
  const segmenti = SEGMENTI_VOTAZIONE.filter((s) => val(s.campo) > 0);
  const totale = segmenti.reduce((t, s) => t + val(s.campo), 0);
  if (totale <= 0) return null;
  const pct = (n: number) => percentuale((n / totale) * 100);
  return (
    <div className="vote-bar" data-vote-bar="true" data-totale={totale}>
      <div className="posizione-barra" aria-hidden="true">
        {segmenti.map((s) => <div key={s.chiave} className="posizione-seg" data-posizione={s.chiave} style={{ flex: `${val(s.campo)} 1 0` }} />)}
      </div>
      <p className="posizione-valori">
        <span className="sr-solo">{etichetta}: </span>
        {segmenti.map((s) => (
          <span key={s.chiave} data-categoria={s.chiave}>
            <i className="posizione-quadrato" data-posizione={s.chiave} aria-hidden="true" />
            {ETICHETTA[s.chiave]} <span className="cifre" data-conteggio={val(s.campo)}>{numero(val(s.campo))}</span> ({pct(val(s.campo))})
          </span>
        ))}
      </p>
    </div>
  );
}
