"""Scelte editoriali in attesa (PIPE, D-131): casi che la procedura notturna non decide.

La procedura non modifica mai `data/mappature/*.csv` (regola 4 di CLAUDE.md): pubblica i dati come sono (tema NULL,
«Dato non disponibile») ed elenca qui i casi, con la fonte, per la issue GitHub «Scelte editoriali in attesa».
Sola lettura del database. Quattro famiglie di casi:

1. provvedimenti senza tema o con più temi possibili (stato `da_revisionare` o `non_assegnato`) citati da votazioni
   dal `config.SCELTE_EDITORIALI_DAL` in poi. Un provvedimento `da_revisionare` può avere in `tema_id` il primo dei
   candidati, ma le sue votazioni restano senza tema finché la redazione non sceglie: entra nell'elenco con il motivo
   `piu_candidati` (redazione, 26/11/2026: prima ne restava fuori, caso di S.483);
2. partiti con voti in una fiducia senza una riga di `partiti_governo.csv` valida alla data (posizione rispetto
   al governo);
3. gruppi o componenti del Misto senza corrispondenza gruppo → partito (`gruppi_partiti.csv`);
4. votazioni principali dal `config.SCELTE_EDITORIALI_DAL` senza scheda editoriale pubblicata;
5. anomalie da controllare (D-168, punto 1, la redazione 26/11/2026): righe dell'ultimo run dei controlli con il prefisso
   `checks.DA_CONTROLLARE`. I dati sono pubblicati; la dashboard della redazione le mostra in rosso, senza scelta da fare.
"""

from __future__ import annotations

from datetime import date

import duckdb

import checks
import config

TITOLO_ISSUE = "Scelte editoriali in attesa"


def provvedimenti_senza_tema(con: duckdb.DuckDBPyConnection, dal: date) -> list[dict]:
    righe = con.execute(
        """
        WITH citati AS (
            SELECT trim(p) AS provvedimento_id, min(z.data) AS primo_voto, count(DISTINCT z.id) AS n_votazioni,
                   bool_or(z.is_principale) AS principale
            FROM votazione_tema vt JOIN votazione z ON z.id = vt.votazione_id,
                 unnest(string_split(vt.provvedimento_id, ',')) AS u(p)
            WHERE z.data >= ? AND vt.provvedimento_id IS NOT NULL
            GROUP BY 1)
        SELECT c.provvedimento_id, c.primo_voto, c.n_votazioni, c.principale, pt.stato,
               coalesce(pt.motivo_nullo, CASE WHEN pt.stato = 'da_revisionare' THEN 'piu_candidati' END),
               pt.commissioni, pt.candidati,
               (SELECT any_value(a.titolo) FROM atto a WHERE a.id_ddl_senato = c.provvedimento_id) AS titolo,
               (SELECT any_value(a.fonte_uri) FROM atto a WHERE a.id_ddl_senato = c.provvedimento_id) AS fonte_uri
        FROM citati c JOIN provvedimento_tema pt ON pt.provvedimento_id = c.provvedimento_id
        WHERE pt.tema_id IS NULL OR pt.stato <> 'assegnato'
        ORDER BY c.primo_voto, c.provvedimento_id
        """, [dal]).fetchall()
    cols = ("provvedimento_id", "primo_voto", "n_votazioni", "principale", "stato", "motivo", "commissioni",
            "candidati", "titolo", "fonte_uri")
    return [dict(zip(cols, r)) for r in righe]


def fiducie_senza_posizione(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """Partiti con almeno un voto in una fiducia senza posizione rispetto al governo valida alla data del voto."""
    righe = con.execute(
        """
        WITH f AS (
            SELECT z.id, z.data, z.ramo, z.fonte_uri, vp.partito_id, count(*) AS n_voti
            FROM votazione z JOIN voto_partito vp ON vp.votazione_id = z.id
            WHERE z.tipo IN ('fiducia', 'sfiducia') AND vp.partito_id IS NOT NULL
            GROUP BY ALL)
        SELECT f.partito_id, p.nome, count(DISTINCT f.id) AS n_fiducie, min(f.data) AS prima,
               arg_min(f.fonte_uri, f.data) AS fonte_uri, arg_min(f.ramo, f.data) AS ramo
        FROM f LEFT JOIN partito p ON p.id = f.partito_id
        WHERE NOT EXISTS (
            SELECT 1 FROM partito_governo g
            WHERE g.partito_id = f.partito_id
              AND f.data BETWEEN g.data_inizio AND coalesce(g.data_fine, DATE '9999-12-31'))
        GROUP BY ALL ORDER BY prima, f.partito_id
        """).fetchall()
    cols = ("partito_id", "nome", "n_fiducie", "prima", "fonte_uri", "ramo")
    return [dict(zip(cols, r)) for r in righe]


def gruppi_senza_partito(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """Gruppi e componenti del Misto con voti senza partito (vista `voto_partito`), con il primo voto."""
    righe = con.execute(
        """
        SELECT vp.gruppo_id, vp.componente, any_value(g.nome_ufficiale) AS nome, count(DISTINCT vp.persona_id) AS n_persone,
               string_agg(DISTINCT vp.persona_id, ', ' ORDER BY vp.persona_id) AS persone,
               min(z.data) AS primo_voto, arg_min(z.fonte_uri, z.data) AS fonte_uri
        FROM voto_partito vp JOIN votazione z ON z.id = vp.votazione_id LEFT JOIN gruppo g ON g.id = vp.gruppo_id
        WHERE vp.partito_id IS NULL AND vp.stato_partito IS NULL
        GROUP BY vp.gruppo_id, vp.componente ORDER BY primo_voto
        """).fetchall()
    cols = ("gruppo_id", "componente", "nome", "n_persone", "persone", "primo_voto", "fonte_uri")
    return [dict(zip(cols, r)) for r in righe]


def principali_senza_scheda(con: duckdb.DuckDBPyConnection, dal: date) -> list[dict]:
    righe = con.execute(
        """
        SELECT p.provvedimento_id, min(z.data) AS primo_voto, count(*) AS n_votazioni,
               arg_min(z.oggetto, z.data) AS oggetto, arg_min(z.fonte_uri, z.data) AS fonte_uri
        FROM votazione_principale p JOIN votazione z ON z.id = p.votazione_id
        WHERE z.data >= ?
          AND NOT EXISTS (SELECT 1 FROM scheda_editoriale s WHERE s.provvedimento_id = p.provvedimento_id
                          AND s.stato = 'pubblicata')
        GROUP BY 1 ORDER BY primo_voto, 1
        """, [dal]).fetchall()
    cols = ("provvedimento_id", "primo_voto", "n_votazioni", "oggetto", "fonte_uri")
    return [dict(zip(cols, r)) for r in righe]


def da_controllare(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """Anomalie dell'ultimo run dei controlli da controllare a mano (D-168, punto 1)."""
    righe = con.execute(
        """SELECT controllo, oggetto_id, dettaglio FROM controllo_qualita
           WHERE run_id = (SELECT max(run_id) FROM controllo_qualita) AND starts_with(dettaglio, ?)
           ORDER BY controllo, oggetto_id""", [checks.DA_CONTROLLARE]).fetchall()
    return [{"controllo": c, "oggetto_id": o, "dettaglio": d[len(checks.DA_CONTROLLARE):]} for c, o, d in righe]


def raccogli(con: duckdb.DuckDBPyConnection, dal: date | None = None) -> dict[str, list[dict]]:
    dal = dal or config.SCELTE_EDITORIALI_DAL
    return {
        "provvedimenti_senza_tema": provvedimenti_senza_tema(con, dal),
        "fiducie_senza_posizione": fiducie_senza_posizione(con),
        "gruppi_senza_partito": gruppi_senza_partito(con),
        "principali_senza_scheda": principali_senza_scheda(con, dal),
        "da_controllare": da_controllare(con),
    }


def _c(v) -> str:
    return "" if v is None else str(v).replace("|", "/").replace("\n", " ")


def markdown(casi: dict[str, list[dict]], dal: date, aggiornato: str) -> str:
    """Corpo della issue: elenco dei casi con le fonti. Solo fatti dei dati; nessuna proposta di scelta."""
    n = sum(len(v) for v in casi.values())
    out = [f"Elenco generato dalla procedura notturna (D-131) il {aggiornato}. La procedura non modifica "
           "`data/mappature/*.csv`: i dati sono pubblicati senza tema o con «Dato non disponibile» finché la redazione "
           "non registra una scelta. L'elenco si rigenera a ogni run: un caso sparisce quando la scelta è registrata.",
           "", f"**Casi in attesa: {n}** (votazioni dal {dal.isoformat()} per temi e schede).", ""]
    p = casi["provvedimenti_senza_tema"]
    out += [f"## 1. Provvedimenti senza tema ({len(p)})", "",
            "Senza tema o con più temi possibili (`da_revisionare`, motivo `piu_candidati`: le votazioni restano "
            "senza tema fino alla scelta). Scelta in `data/mappature/override_temi.csv` (D-63).", ""]
    if p:
        out += ["| Provvedimento | Titolo | Primo voto | Votazioni | Principale | Stato | Motivo | Commissioni | Candidati | Fonte |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        out += [f"| {_c(r['provvedimento_id'])} | {_c(r['titolo'])[:120]} | {_c(r['primo_voto'])} | {r['n_votazioni']} | "
                f"{'sì' if r['principale'] else 'no'} | {_c(r['stato'])} | {_c(r['motivo'])} | {_c(r['commissioni'])} | "
                f"{_c(r['candidati'])} | {_c(r['fonte_uri'])} |" for r in p]
    else:
        out.append("Nessuno.")
    f = casi["fiducie_senza_posizione"]
    out += ["", f"## 2. Fiducie con partiti senza posizione rispetto al governo ({len(f)})", "",
            "Scelta in `data/mappature/partiti_governo.csv` (D-49).", ""]
    if f:
        out += ["| Partito | Fiducie | Prima fiducia | Ramo | Fonte della prima |", "|---|---|---|---|---|"]
        out += [f"| {_c(r['nome'])} (`{_c(r['partito_id'])}`) | {r['n_fiducie']} | {_c(r['prima'])} | {_c(r['ramo'])} | "
                f"{_c(r['fonte_uri'])} |" for r in f]
    else:
        out.append("Nessuno.")
    g = casi["gruppi_senza_partito"]
    out += ["", f"## 3. Gruppi o componenti senza partito ({len(g)})", "",
            "Scelta in `data/mappature/gruppi_partiti.csv` o `persone_partiti.csv` (D-49). Il controllo "
            "`voti_senza_partito` è bloccante: finché il caso è aperto l'export si ferma.", ""]
    if g:
        out += ["| Gruppo | Componente | Persone | Primo voto | Fonte |", "|---|---|---|---|---|"]
        out += [f"| {_c(r['nome'])} (`{_c(r['gruppo_id'])}`) | {_c(r['componente'])} | {r['n_persone']}: {_c(r['persone'])} | "
                f"{_c(r['primo_voto'])} | {_c(r['fonte_uri'])} |" for r in g]
    else:
        out.append("Nessuno.")
    s = casi["principali_senza_scheda"]
    out += ["", f"## 4. Votazioni principali senza scheda ({len(s)})", "",
            "Scheda in `data/mappature/schede_editoriali.csv` (D-39, S2-08).", ""]
    if s:
        out += ["| Provvedimento | Primo voto | Votazioni | Oggetto | Fonte |", "|---|---|---|---|---|"]
        out += [f"| {_c(r['provvedimento_id'])} | {_c(r['primo_voto'])} | {r['n_votazioni']} | {_c(r['oggetto'])[:120]} | "
                f"{_c(r['fonte_uri'])} |" for r in s]
    else:
        out.append("Nessuno.")
    d = casi.get("da_controllare", [])
    out += ["", f"## 5. Da controllare: anomalie nei dati pubblicati ({len(d)})", "",
            "Controllo dei membri in carica (D-168): i dati sono online; la differenza non è descritta in "
            "`docs/DATA_NOTES.md` e va verificata. Nessuna scelta da fare nella dashboard.", ""]
    if d:
        out += ["| Controllo | Oggetto | Dettaglio |", "|---|---|---|"]
        out += [f"| {_c(r['controllo'])} | {_c(r['oggetto_id'])} | {_c(r['dettaglio'])} |" for r in d]
    else:
        out.append("Nessuno.")
    return "\n".join(out) + "\n"


def chiavi(casi: dict[str, list[dict]]) -> list[str]:
    """Identificativi stabili dei casi, per dire nella issue quali sono nuovi rispetto al run precedente."""
    campo = {"provvedimenti_senza_tema": ("provvedimento_id",), "fiducie_senza_posizione": ("partito_id",),
             "gruppi_senza_partito": ("gruppo_id", "componente"), "principali_senza_scheda": ("provvedimento_id",),
             "da_controllare": ("controllo", "oggetto_id")}
    return sorted(f"{k}:" + "/".join(_c(r[c]) for c in campo[k]) for k, v in casi.items() for r in v)
