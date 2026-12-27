"use client";
// Card dei temi (D-85 d): stesso componente nella home e in /temi. Tre numeri con il contatore di KpiNumber, in quest'ordine:
// votazioni del tema, votazioni principali, provvedimenti con voto principale, per il ramo scelto. Tutta la card è un
// collegamento alla pagina del tema, sezione delle votazioni (D-101: nessuna apertura in pagina).
import type { RamoMetrica } from "@/types/data";
import type { NumeriTema, TemaCard } from "@/lib/temi";
import { NavLink } from "../Controlli";
import { Card } from "../ui/Card";
import { TemaIcon } from "../ui/TemaIcon";
import { KpiNumber } from "../ui/KpiNumber";
import { MethodNote } from "../ui/MethodNote";
import { SourceNote } from "../ui/SourceNote";
import { conVista, ultimaVotazione, type Vista } from "../vista";
import { data } from "@/lib/format";
import { ANCORE } from "@/lib/metodologia";

const conta = (n: number, uno: string, molti: string) => (n === 1 ? uno : molti);

/** I tre numeri di un tema; `piccolo` nelle card, grande nell'intestazione della pagina del tema. */
export function NumeriDelTema({ n, piccolo = true, temaId }: { n: NumeriTema; piccolo?: boolean; temaId: string }) {
  // etichette complete anche nelle card della home, come in /temi (D-146 punto 1); singolare quando il numero è 1
  return (
    <div className={piccolo ? "tema-numeri" : "tema-numeri-testa"} data-tema={temaId}>
      <KpiNumber piccolo={piccolo} valore={n.tutte} etichetta={conta(n.tutte, "votazione del tema", "votazioni del tema")} />
      <KpiNumber piccolo={piccolo} valore={n.principali} etichetta={conta(n.principali, "votazione principale", "votazioni principali")} />
      <KpiNumber piccolo={piccolo} valore={n.provvedimenti} etichetta={conta(n.provvedimenti, "provvedimento con voto principale", "provvedimenti con voto principale")} />
    </div>
  );
}

/** Card di un tema: un solo collegamento verso /temi/<id>/ (D-101; dal 17/11 la pagina si apre dalla testata, D-149), che conserva il ramo scelto. */
export function CardTema({ t, ramo, livello = 3, n }: { t: TemaCard; ramo: RamoMetrica; livello?: 3 | 4; n?: number }) {
  const Titolo = livello === 3 ? "h3" : "h4";
  return (
    <NavLink href={`/temi/${t.id}/`} className="card-tema-link" data-tema-card={t.id}>
      <Card interattiva className="h-full">
        {/* v3.1 §2-bis e §1.3 punto 5: icona 48 px con il mirino in alto a sinistra, numero 01–10 a destra */}
        <div className="card-tema-testa">
          <TemaIcon tema={t.id} size={48} />
          {n !== undefined && <span className="card-tema-num" aria-hidden="true">{String(n).padStart(2, "0")}</span>}
        </div>
        <Titolo className="tema-nome">{t.nome}</Titolo>
        <NumeriDelTema n={t.perVista[ramo]} temaId={t.id} />
      </Card>
    </NavLink>
  );
}

interface DatiGriglia {
  temi: TemaCard[]; aggiornato_il: string; ultimo_dato: { camera: string | null; senato: string | null };
  /** Etichetta dell'elenco per le tecnologie assistive. */
  titoloLista: string;
  /** Livello del titolo delle card (4 sotto un titolo h3 di sezione). */
  livello?: 3 | 4;
  /** «Tutti i temi →» sotto la griglia (home: il menu «Temi» porta a /#temi, D-114). */
  conTuttiITemi?: boolean;
}

function GrigliaInterna({ temi, aggiornato_il, ultimo_dato, titoloLista, livello = 3, conTuttiITemi = false, ramo }: DatiGriglia & Vista) {
  return (
    <>
      <ul className="griglia-temi" data-vista={ramo} aria-label={titoloLista}>
        {temi.map((t, i) => <li key={t.id}><CardTema t={t} ramo={ramo} livello={livello} n={i + 1} /></li>)}
      </ul>
      {conTuttiITemi && <p className="mt-6"><NavLink className="link" href="/temi/" data-tutti-i-temi="true">Tutti i temi →</NavLink></p>}
      <NotaTemi aggiornato_il={aggiornato_il} ultimo_dato={ultimo_dato} ramo={ramo} />
    </>
  );
}

/** Griglia delle card con la finestra «Come lo calcoliamo» e «Aggiornato al»; segue il controllo di ramo della pagina. */
export const GrigliaTemi = conVista<DatiGriglia>(GrigliaInterna);

/** «Come lo calcoliamo» dei temi, comune alla griglia della home e all'elenco di /temi. */
function NotaTemi({ aggiornato_il, ultimo_dato, ramo, elenco = false }: Pick<DatiGriglia, "aggiornato_il" | "ultimo_dato"> & { ramo: RamoMetrica; elenco?: boolean }) {
  return (
      <div className="come-lo-calcoliamo">
        <MethodNote
          titolo="Come contiamo le votazioni dei temi" ancora={ANCORE.homeTemi}
          periodo={<>XIX legislatura, fino al <span className="cifre">{data(ultimaVotazione(ultimo_dato, ramo))}</span></>}
          cosaVedi={<p>Ogni tema ha tre numeri: votazioni del tema, votazioni principali, provvedimenti con almeno una votazione principale. Il tema si assegna al provvedimento e vale per tutte le sue votazioni.</p>}
          
        />
        <SourceNote aggiornatoIl={aggiornato_il} />
      </div>
  );
}

/**
 * Elenco di /temi (v3.1 §9.1, A2): una riga per tema con numero 01–10, icona 44 px, titolo serif e descrizione, e i tre
 * numeri del ramo scelto con il contatore. Tutta la riga porta alle votazioni principali del tema (come le card, D-101).
 */
function ElencoInterno({ temi, aggiornato_il, ultimo_dato, titoloLista, ramo }: DatiGriglia & Vista) {
  return (
    <>
      <ol className="elenco-temi" data-vista={ramo} aria-label={titoloLista}>
        {temi.map((t, i) => {
          const n = t.perVista[ramo];
          return (
            <li key={t.id} data-tema-riga={t.id}>
              <NavLink href={`/temi/${t.id}/`} className="riga-tema" data-tema-card={t.id}>
                <span className="riga-tema-num num-font" aria-hidden="true">{String(i + 1).padStart(2, "0")}</span>
                <TemaIcon tema={t.id} size={44} className="riga-tema-icona" />
                <span className="riga-tema-testo">
                  <span className="riga-tema-nome">{t.nome}</span>
                  {t.descrizione && <span className="riga-tema-descrizione">{t.descrizione}</span>}
                </span>
                <NumeriDelTema n={n} temaId={t.id} />
              </NavLink>
            </li>
          );
        })}
      </ol>
      <NotaTemi aggiornato_il={aggiornato_il} ultimo_dato={ultimo_dato} ramo={ramo} elenco />
    </>
  );
}

/** Elenco a righe di /temi; segue il controllo di ramo della pagina. */
export const ElencoTemi = conVista<DatiGriglia>(ElencoInterno);
