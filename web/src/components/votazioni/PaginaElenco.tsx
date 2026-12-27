// Pagina n dell'elenco /votazioni (U3): intestazione, controlli (ElencoVotazioni) e, nell'HTML statico, le 20 votazioni
// principali della pagina con la navigazione tra le pagine (/votazioni/ è la 1, /votazioni/pagina/<n>/ le altre).
import { ElencoVotazioni } from "./ElencoVotazioni";
import { RigaVotazione } from "./RigaVotazione";
import { MethodNote } from "../ui/MethodNote";
import { PageHead } from "../ui/PageHead";
import { SourceNote } from "../ui/SourceNote";
import { leggiMeta } from "@/lib/data";
import { leggiPrincipali, leggiTemi, numeroPagine, righePagina, RIGHE_PER_PAGINA } from "@/lib/votazioni";
import { data, numero } from "@/lib/format";
import { ANCORE } from "@/lib/metodologia";

export const DESCRIZIONE_VOTAZIONI = "Le votazioni in aula di Camera e Senato nella XIX legislatura, dalla più recente, con esito, tema e fonte ufficiale.";

export const hrefPagina = (n: number) => (n === 1 ? "/votazioni/" : `/votazioni/pagina/${n}/`);

/** Numeri delle pagine da mostrare: prima, ultima e le vicine della corrente, con «…» nei salti. */
export function pagineVisibili(n: number, totale: number): (number | null)[] {
  const s = new Set([1, totale, n - 1, n, n + 1].filter((x) => x >= 1 && x <= totale));
  const ord = [...s].sort((a, b) => a - b);
  const out: (number | null)[] = [];
  ord.forEach((x, i) => { if (i > 0 && x - ord[i - 1] > 1) out.push(null); out.push(x); });
  return out;
}

export function PaginaElenco({ n }: { n: number }) {
  const meta = leggiMeta();
  const parl = meta.conteggi.find((c) => c.ramo === "parlamento")!;
  const escl = (m: string) => meta.votazioni_escluse.find((e) => e.ramo === "parlamento" && e.motivo === m)?.n_votazioni ?? null;
  const totale = numeroPagine();
  const righe = righePagina(n);
  const principali = leggiPrincipali();
  const anni = [...new Set(principali.map((v) => v.data.slice(0, 4)))].sort().reverse();
  const contesto = `${numero(parl.n_votazioni)} votazioni nei dati: ${numero(parl.n_votazioni_principali)} principali, ${numero(parl.n_votazioni_mozioni)} su mozioni, ${numero(parl.n_votazioni_immunita)} su immunità parlamentari, ${numero(escl("voto_segreto"))} a scrutinio segreto; comprese ${numero(escl("verifica_numero_legale"))} verifiche del numero legale e ${numero(escl("controprova"))} controprove, che non contano tra le votazioni svolte. Solo le votazioni principali hanno una pagina; per le altre c’è il collegamento alla fonte.`;
  const primo = (n - 1) * RIGHE_PER_PAGINA + 1;
  const ultimoData = [meta.ultimo_dato.camera, meta.ultimo_dato.senato].filter(Boolean).sort().at(-1) ?? null;
  return (
    <div className="contenitore pb-12">
      <PageHead occhiello="Sezione / Votazioni" titolo="Votazioni"
        intro="Le votazioni in aula di Camera e Senato nella XIX legislatura. Le «Votazioni principali» comprendono i voti finali sulle leggi, comprese le conversioni dei decreti e le ratifiche dei trattati, le questioni di fiducia e le riforme costituzionali. Con «Tutte le votazioni» anche emendamenti, articoli, ordini del giorno, mozioni e le altre." />
      <section aria-label="Elenco delle votazioni">
        <ElencoVotazioni temi={leggiTemi()} anni={anni} nPrincipali={parl.n_votazioni_principali} nTutte={parl.n_votazioni} contesto={contesto}>
          <p className="piccolo">Votazioni principali <span className="cifre">{numero(primo)}–{numero(primo + righe.length - 1)}</span> di <span className="cifre">{numero(principali.length)}</span>, dalla più recente.</p>
          <div className="elenco-righe mt-4">
            {righe.map((r) => <RigaVotazione key={r.id} v={r} variante="elenco" />)}
          </div>
          <nav className="paginazione mt-6" aria-label="Pagine dell’elenco">
            {n > 1 ? <a className="link" href={hrefPagina(n - 1)} rel="prev">← Precedenti</a> : <span aria-hidden="true" />}
            <ol className="paginazione-numeri">
              {pagineVisibili(n, totale).map((p, i) => p === null
                ? <li key={`s${i}`} aria-hidden="true">…</li>
                : <li key={p}>{p === n ? <span aria-current="page" className="cifre">{p}</span> : <a className="link cifre" href={hrefPagina(p)} aria-label={`Pagina ${p}`}>{p}</a>}</li>)}
            </ol>
            {n < totale ? <a className="link" href={hrefPagina(n + 1)} rel="next">Successive →</a> : <span aria-hidden="true" />}
          </nav>
        </ElencoVotazioni>
        <div className="come-lo-calcoliamo">
            <MethodNote
              titolo="Quali votazioni sono nell’elenco" etichetta="Come leggerlo" ancora={ANCORE.votazioniPrincipaliTutte}
              periodo={<>XIX legislatura, fino al <span className="cifre">{data(ultimoData)}</span></>}
              cosaVedi={<p>Vista iniziale: le votazioni principali, ognuna con una pagina. «Tutte le votazioni»: ogni votazione nei dati, con il collegamento alla fonte ufficiale.</p>}
            />
            <SourceNote aggiornatoIl={meta.aggiornato_il} />
        </div>
      </section>
    </div>
  );
}
