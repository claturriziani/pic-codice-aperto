import type { Metadata } from "next";
import { NumeriTesta, SezionePosizioni, SezioneVotazioni } from "@/components/temi/SezioniTema";
import { DATO_NON_DISPONIBILE } from "@/lib/format";
import { elencaTemi, leggiTema } from "@/lib/data";
import { leggiDatiTema } from "@/lib/temi";
import { attributiRicerca } from "@/lib/ricerca";
import { ControlloRamo } from "@/components/Controlli";
import { PageHead } from "@/components/ui/PageHead";
import { TemaIcon } from "@/components/ui/TemaIcon";
import { metadati } from "@/lib/metadati";
import { testiStampa } from "@/lib/home";

export const dynamicParams = false;
export const generateStaticParams = () => elencaTemi().map((tema) => ({ tema }));

export async function generateMetadata({ params }: { params: Promise<{ tema: string }> }): Promise<Metadata> {
  const { tema } = await params;
  const t = leggiTema(tema).tema;
  return metadati(t.nome, `${t.nome}: le votazioni del tema nella XIX legislatura, le votazioni principali e le posizioni di partiti e gruppi dai dati ufficiali di Camera e Senato.`);
}

/**
 * Pagina di un tema (T3.3, U2; A2 v3.1 §9.1): testata con icona 72 px e controllo di ramo (D-96, D12), 01 In numeri,
 * 02 Posizioni, 03 Votazioni principali raggruppate per provvedimento, righe nel formato v3.1 (§7). «Chi vota con chi» è tolta (D-92 (h)).
 * Il collegamento al report del tema si aggiunge quando la pagina del report esiste (S4-03, lib/rotte.ts).
 * Ogni sezione riceve solo i dati che usa (il payload dei componenti client resta piccolo).
 */
export default async function Page({ params }: { params: Promise<{ tema: string }> }) {
  const { tema } = await params;
  const d = leggiDatiTema(tema);
  const date = { aggiornato_il: d.aggiornato_il, ultimo_dato: d.ultimo_dato };
  return (
    <div className="contenitore pb-12">
      <div {...attributiRicerca("tema", d.tema.nome)}>
        <PageHead occhiello="Tema" stampa={testiStampa()}
          titolo={<span className="titolo-tema"><TemaIcon tema={d.tema.id} size={72} />{d.tema.nome}</span>}
          intro={<p>{d.tema.descrizione ?? DATO_NON_DISPONIBILE}</p>}
          controlli={<div data-controllo-ramo="tema"><ControlloRamo /></div>} />
      </div>
      <section className="tema-sezione" aria-labelledby="numeri">
        <NumeriTesta numeri={d.numeri} temaId={d.tema.id} {...date} />
      </section>
      <section className="tema-sezione" aria-labelledby="posizioni">
        <SezionePosizioni posizioni={d.posizioni} perTipo={d.perTipo} numeri={d.numeri} sogliaPochiDati={d.sogliaPochiDati} {...date} />
      </section>
      <section className="tema-sezione" aria-labelledby="votazioni">
        <SezioneVotazioni provvedimenti={d.provvedimenti} numeri={d.numeri} {...date} />
      </section>
    </div>
  );
}
