// Riga di un parlamentare nell'elenco di un partito (U4): foto ufficiale o iniziali (D-150), nome con il collegamento al profilo se esiste
// (B7), gruppo attuale (nome breve) e periodo dei voti con il partito.
import type { MembroPartito } from "@/lib/partitiPagine";
import { FotoParlamentare } from "@/components/FotoParlamentare";
import { fotoDi } from "@/lib/foto";
import { data } from "@/lib/format";

export function RigaMembroPartito({ m }: { m: MembroPartito }) {
  const nome = `${m.nome} ${m.cognome}`;
  return (
    <li className="membro" data-persona={m.id} data-attuale={m.attuale || undefined}>
      <FotoParlamentare nome={m.nome} cognome={m.cognome} url={fotoDi(m.id)?.url ?? null} classeIniziali="membro-iniziali" classeFoto="membro-foto" lazy />
      <span className="membro-testo">
        <span className="membro-nome">{m.href ? <a className="link" href={m.href}>{nome}</a> : nome}</span>
        <span className="membro-nota">
          {m.gruppo ? <>{m.gruppo} · </> : null}voti con il partito dal <span className="cifre">{data(m.dal)}</span>{m.attuale ? null : <> al <span className="cifre">{data(m.al)}</span></>}
        </span>
      </span>
    </li>
  );
}
