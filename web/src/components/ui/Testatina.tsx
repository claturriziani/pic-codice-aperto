import { data } from "@/lib/format";
import { verificaEsportazione } from "@/lib/data";
import { PRODUZIONE, SCRITTA_PROTOTIPO } from "@/lib/site";

/**
 * Testatina sopra l'header (design system v3.1 §6 e istruzioni §1.2; A1, D-138): fascia inchiostro con
 * «XIX legislatura · Edizione del gg/mm/aaaa», dove la data è quella dell'aggiornamento dei dati (meta.json → aggiornato_il).
 * Fuori produzione, a destra, la scritta del prototipo (come nelle schermate del v3.1).
 */
export function Testatina() {
  const meta = verificaEsportazione();
  return (
    <div className="testatina" data-testatina="true">
      <div className="contenitore testatina-riga">
        <p>XIX legislatura · Edizione del <span className="cifre">{data(meta.aggiornato_il)}</span></p>
        {/* sotto i 480 px la scritta non si vede (E, 21/11): la fascia resta su una riga; il testo resta ai lettori di schermo */}
        {!PRODUZIONE && (
          <p role="note" data-prototipo="true">
            <span className="prototipo-lungo">{SCRITTA_PROTOTIPO}</span>
          </p>
        )}
      </div>
    </div>
  );
}
