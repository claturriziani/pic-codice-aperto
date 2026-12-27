"""Metriche (prompt S1-06 e T2.5): posizione_gruppo, posizione_partito, statistiche_persona, profilo_tema, affinita;
presenza_mensile (T3.2-dati).

Le formule sono quelle di docs/04_METODOLOGIA.md (vincolanti). Le funzioni pure qui sotto le
scrivono una volta in Python; il calcolo sui dati è in SQL (DuckDB) e i test verificano che le
due versioni diano lo stesso risultato sugli stessi casi.

Perimetro:
- presenze: votazioni nominali, per appello e segrete; escluse verifiche del numero legale e
  controprove. I voti segreti contano per la presenza (D-41);
- posizioni e allineamento: le stesse votazioni senza quelle segrete;
- posizioni di gruppo (D-55), in quest'ordine: tutti i membri in missione → NULL con motivo
  `tutti_in_missione`; presenti sotto la soglia dei membri senza missioni → "assente"; nessun voto
  F/C/A → "non_votante"; poi maggioranza, 50%, 10 punti, pareggio = "diviso" (doc 04);
- voti con `stato_gruppo = 'nessun_gruppo_registrato'` (D-35, D-51): fuori dalle posizioni e
  dall'allineamento, dentro le presenze;
- chi presiede senza voto espresso (`presidente`): presente, fuori da posizioni e allineamento;
  se ha anche un voto espresso, l'espressione è già quel voto (D-45, D-48);
- Presidenti di Assemblea nel periodo della presidenza (D-47, D-50): voti fuori da tutti i
  conteggi; se non ne resta nessuno, conteggi e percentuali NULL con `motivo_non_calcolato`;
- partiti (D-40 d, D-49): vista `voto_partito` alla data del voto, solo `stato_partito = 'partito'` (il Misto senza
  componente è fuori da partiti, coalizioni e affinità tra partiti); stesse regole delle posizioni di gruppo (D-55);
- coalizioni: elettorale 2022 (`partito.coalizione_2022_id`) e maggioranza/opposizione alla data (`partito_governo`);
  un partito senza riga in `partito_governo` alla data non è in nessuna delle due (dato non disponibile, D-49);
- temi (D-65 a): solo il tema primario (`votazione_tema.tema_id`); le votazioni senza tema non entrano nei profili né
  nell'affinità per tema. Votazioni principali (D-39): `votazione.is_principale`, impostato dallo step `principali` (T2.6);
- ramo 'parlamento': le votazioni dei due rami insieme, ogni votazione conta per sé (D-39).

Soglie in config (SOGLIA_MAGGIORANZA_GRUPPO, SOGLIA_DIVARIO_DIVISO, SOGLIA_PRESENZA_GRUPPO),
confrontate in aritmetica esatta (frazioni), mai in virgola mobile.
"""

from __future__ import annotations

import logging
from datetime import datetime
from fractions import Fraction

import duckdb

import config

log = logging.getLogger("metriche")

SCELTE = ("favorevole", "contrario", "astenuto")
PRESENTI = ("favorevole", "contrario", "astenuto", "non_votante", "presidente", "voto_segreto")
TIPI_ESCLUSI = ("verifica_numero_legale", "controprova")
# posizioni nette: le sole che entrano in allineamento e, da S2, in affinità (D-55: mai non_votante)
POSIZIONI_NETTE = SCELTE
MOTIVO_TUTTI_IN_MISSIONE = "tutti_in_missione"
# espressioni della persona che entrano nel profilo per tema (missione e presidente fuori, come dalle posizioni; D-66)
ESPRESSIONI_PROFILO = ("favorevole", "contrario", "astenuto", "non_votante", "assente")
QUOTE_PROFILO = ("favorevole", "contrario", "astenuto", "assente", "non_votante", "diviso")
# partito_governo.ruolo -> coalizione della vista maggioranza/opposizione. Un ruolo che non è qui ferma il calcolo.
COALIZIONI_GOVERNO = {"maggioranza": "maggioranza", "opposizione": "opposizione"}
COALIZIONE_MAGGIORANZA = "maggioranza"


def _frazione(soglia: float) -> Fraction:
    return Fraction(str(soglia))


# ---------- Funzioni pure (definizione delle regole) -------------------------

def posizione(favorevoli: int, contrari: int, astenuti: int, non_votanti: int, n_membri: int, missioni: int = 0,
              soglia_maggioranza: float = config.SOGLIA_MAGGIORANZA_GRUPPO,
              soglia_divario: float = config.SOGLIA_DIVARIO_DIVISO,
              soglia_presenza: float = config.SOGLIA_PRESENZA_GRUPPO) -> str | None:
    """Posizione di un gruppo in una votazione (doc 04, "Posizione di un gruppo"; D-55).

    `n_membri` comprende assenti e missioni. Presenti = favorevoli + contrari + astenuti + non votanti.
    Nell'ordine: tutti in missione → None (motivo `tutti_in_missione`); presenti sotto la soglia dei
    membri senza missioni → "assente"; nessun voto F/C/A → "non_votante"; la scelta che supera la
    soglia di maggioranza dei presenti; "diviso" se le prime due scelte distano meno della soglia di
    divario (in punti sui presenti); altrimenti la prima scelta.
    """
    if n_membri <= 0:
        raise ValueError("un gruppo senza membri al voto non ha posizione")
    membri = n_membri - missioni
    if membri == 0:
        return None
    presenti = favorevoli + contrari + astenuti + non_votanti
    if presenti < _frazione(soglia_presenza) * membri:
        return "assente"
    if favorevoli + contrari + astenuti == 0:
        return "non_votante"
    ordinate = sorted(zip((favorevoli, contrari, astenuti), SCELTE), reverse=True)
    (primo, scelta), (secondo, _) = ordinate[0], ordinate[1]
    if primo > _frazione(soglia_maggioranza) * presenti:
        return scelta
    if primo - secondo < _frazione(soglia_divario) * presenti:
        return "diviso"
    return scelta


def agreement_index(favorevoli: int, contrari: int, astenuti: int) -> float | None:
    """Agreement Index di Hix–Noury–Roland; None se nessuno ha votato F/C/A."""
    totale = favorevoli + contrari + astenuti
    if totale == 0:
        return None
    m = max(favorevoli, contrari, astenuti)
    return (m - (totale - m) / 2) / totale


def pct_presenza(n_presenze: int, n_votazioni: int, n_missioni: int,
                 missioni_come_assenze: bool = False) -> float | None:
    """Presenza in punti. Variante di default: missioni escluse dal denominatore."""
    denominatore = n_votazioni if missioni_come_assenze else n_votazioni - n_missioni
    return 100 * n_presenze / denominatore if denominatore > 0 else None


def pct_missioni(n_missioni: int, n_votazioni: int) -> float | None:
    """Votazioni in missione in punti, su tutte le votazioni del mandato (D-138 D)."""
    return 100 * n_missioni / n_votazioni if n_votazioni > 0 else None


def pct_allineamento(n_concordi: int, n_confrontabili: int) -> float | None:
    """Allineamento al gruppo in punti, sui voti F/C/A con una posizione F/C/A del gruppo."""
    return 100 * n_concordi / n_confrontabili if n_confrontabili > 0 else None


def quote_profilo(posizioni: list[str | None]) -> dict[str, float] | None:
    """Quote del profilo per tema in punti (doc 04, "Profilo per tema"; D-55 punto 7; D-66).

    Le posizioni None (non calcolate, "tutti in missione") restano fuori dal denominatore. None se non resta nulla:
    mai un profilo a zero."""
    valide = [x for x in posizioni if x is not None]
    if not valide:
        return None
    return {q: 100 * valide.count(q) / len(valide) for q in QUOTE_PROFILO}


def pct_concordanza(a: list[str | None], b: list[str | None]) -> tuple[int, float | None]:
    """Affinità tra due soggetti sulle stesse votazioni (liste allineate): solo le coppie in cui entrambi hanno una
    posizione netta. Restituisce (n_votazioni, percentuale); percentuale None se n_votazioni = 0. Vale anche per la
    concordanza con la maggioranza di governo nel profilo per tema."""
    coppie = [(x, y) for x, y in zip(a, b) if x in POSIZIONI_NETTE and y in POSIZIONI_NETTE]
    if not coppie:
        return 0, None
    return len(coppie), 100 * sum(x == y for x, y in coppie) / len(coppie)


# ---------- Calcolo in DuckDB ------------------------------------------------

def _sql_lista(valori: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in valori)


def _sql_frazione(soglia: float) -> tuple[int, int]:
    f = _frazione(soglia)
    return f.numerator, f.denominator


PERIMETRO_POSIZIONI = f"""z.modalita IN ('nominale', 'appello') AND z.tipo NOT IN ({_sql_lista(TIPI_ESCLUSI)})"""

# Voti che entrano nelle posizioni, con il soggetto in `soggetto_id`: perimetro delle posizioni, niente "presidente"
# senza voto espresso (D-45, D-48). Gruppo: solo gruppo registrato (D-35). Partito: solo stato 'partito' (D-49).
SORGENTE_GRUPPO = f"""
    SELECT v.votazione_id, v.gruppo_id AS soggetto_id, v.espressione
    FROM voto v JOIN votazione z ON z.id = v.votazione_id
    WHERE {PERIMETRO_POSIZIONI} AND v.stato_gruppo = 'registrato' AND v.espressione <> 'presidente'"""

_VOTI_PARTITO = f"""
    FROM voto_partito vp
    JOIN voto v ON v.votazione_id = vp.votazione_id AND v.persona_id = vp.persona_id
    JOIN votazione z ON z.id = v.votazione_id"""
_FILTRO_PARTITO = f"""{PERIMETRO_POSIZIONI} AND vp.stato_partito = 'partito' AND v.espressione <> 'presidente'"""

SORGENTE_PARTITO = f"""
    SELECT v.votazione_id, vp.partito_id AS soggetto_id, v.espressione {_VOTI_PARTITO}
    WHERE {_FILTRO_PARTITO}"""

SORGENTE_COALIZIONE = f"""
    SELECT v.votazione_id, p.coalizione_2022_id AS soggetto_id, v.espressione {_VOTI_PARTITO}
    JOIN partito p ON p.id = vp.partito_id
    WHERE {_FILTRO_PARTITO} AND p.coalizione_2022_id IS NOT NULL
    UNION ALL
    SELECT v.votazione_id, CASE pg.ruolo {" ".join(f"WHEN '{r}' THEN '{c}'" for r, c in COALIZIONI_GOVERNO.items())} END,
           v.espressione {_VOTI_PARTITO}
    JOIN partito_governo pg ON pg.partito_id = vp.partito_id
     AND z.data BETWEEN pg.data_inizio AND coalesce(pg.data_fine, DATE '9999-12-31')
    WHERE {_FILTRO_PARTITO}"""


def _sql_posizioni(sorgente: str, colonna: str,
                   soglia_maggioranza: float = config.SOGLIA_MAGGIORANZA_GRUPPO,
                   soglia_divario: float = config.SOGLIA_DIVARIO_DIVISO,
                   soglia_presenza: float = config.SOGLIA_PRESENZA_GRUPPO) -> str:
    """Posizioni (D-55) dei soggetti di `sorgente` (votazione_id, soggetto_id, espressione), con il soggetto nella
    colonna `colonna`. Stessa regola per gruppi, partiti e coalizioni."""
    if _frazione(soglia_divario) <= 0:
        raise ValueError("SOGLIA_DIVARIO_DIVISO deve essere positiva (i pareggi sono 'diviso')")
    pn, pd = _sql_frazione(soglia_presenza)
    mn, md = _sql_frazione(soglia_maggioranza)
    dn, dd = _sql_frazione(soglia_divario)
    return f"""
        WITH conteggi AS (
            SELECT votazione_id, soggetto_id,
                   count(*) AS n_membri,
                   count(*) FILTER (WHERE espressione = 'favorevole') AS f,
                   count(*) FILTER (WHERE espressione = 'contrario') AS c,
                   count(*) FILTER (WHERE espressione = 'astenuto') AS a,
                   count(*) FILTER (WHERE espressione = 'non_votante') AS nv,
                   count(*) FILTER (WHERE espressione = 'assente') AS ass,
                   count(*) FILTER (WHERE espressione = 'missione') AS mis
            FROM ({sorgente}) s
            GROUP BY ALL
        ), ordinate AS (
            SELECT *, f + c + a + nv AS presenti,
                   greatest(f, c, a) AS primo,
                   f + c + a - greatest(f, c, a) - least(f, c, a) AS secondo,
                   CASE WHEN f >= c AND f >= a THEN 'favorevole'
                        WHEN c >= a THEN 'contrario' ELSE 'astenuto' END AS scelta
            FROM conteggi
        )
        SELECT votazione_id, soggetto_id AS {colonna}, n_membri, f AS favorevoli, c AS contrari, a AS astenuti,
               nv AS non_votanti, ass AS assenti, mis AS missione,
               CASE WHEN n_membri = mis THEN NULL
                    WHEN presenti * {pd} < {pn} * (n_membri - mis) THEN 'assente'
                    WHEN f + c + a = 0 THEN 'non_votante'
                    WHEN primo * {md} > {mn} * presenti THEN scelta
                    WHEN (primo - secondo) * {dd} < {dn} * presenti THEN 'diviso'
                    ELSE scelta END AS posizione,
               CASE WHEN f + c + a > 0 THEN (primo - (f + c + a - primo) / 2) / (f + c + a) END AS agreement_index,
               CASE WHEN n_membri = mis THEN '{MOTIVO_TUTTI_IN_MISSIONE}' END AS motivo_non_calcolato
        FROM ordinate
    """


def sql_posizioni_gruppo(soglia_maggioranza: float = config.SOGLIA_MAGGIORANZA_GRUPPO,
                         soglia_divario: float = config.SOGLIA_DIVARIO_DIVISO,
                         soglia_presenza: float = config.SOGLIA_PRESENZA_GRUPPO) -> str:
    """SELECT delle posizioni di gruppo con le colonne di `posizione_gruppo`. Le soglie sono parametri solo per
    l'analisi di sensibilità (verifica_metodologia.py): le metriche pubblicate usano sempre quelle di config."""
    return _sql_posizioni(SORGENTE_GRUPPO, "gruppo_id", soglia_maggioranza, soglia_divario, soglia_presenza)


COLONNE_POSIZIONE = ("n_membri, favorevoli, contrari, astenuti, non_votanti, assenti, missione, posizione, "
                     "agreement_index, motivo_non_calcolato")


def calcola_posizione_gruppo(con: duckdb.DuckDBPyConnection) -> int:
    con.execute("DELETE FROM posizione_gruppo")
    con.execute(f"""
        INSERT INTO posizione_gruppo (votazione_id, gruppo_id, {COLONNE_POSIZIONE})
        {sql_posizioni_gruppo()}""")
    return con.execute("SELECT count(*) FROM posizione_gruppo").fetchone()[0]


def calcola_posizione_partito(con: duckdb.DuckDBPyConnection) -> int:
    con.execute("DELETE FROM posizione_partito")
    con.execute(f"""
        INSERT INTO posizione_partito (votazione_id, partito_id, {COLONNE_POSIZIONE})
        {_sql_posizioni(SORGENTE_PARTITO, "partito_id")}""")
    return con.execute("SELECT count(*) FROM posizione_partito").fetchone()[0]


def _verifica_partito_governo(con: duckdb.DuckDBPyConnection) -> None:
    """Le coalizioni di governo si ricavano solo da ruoli noti e da righe che non si sovrappongono: altrimenti un voto
    finirebbe in due coalizioni o in nessuna per un ruolo non previsto. Errore, mai un default."""
    ruoli = {r[0] for r in con.execute("SELECT DISTINCT ruolo FROM partito_governo").fetchall()}
    if ruoli - set(COALIZIONI_GOVERNO):
        raise ValueError(f"ruoli di partito_governo senza coalizione: {sorted(ruoli - set(COALIZIONI_GOVERNO))}")
    sovrapposte = con.execute("""
        SELECT a.partito_id FROM partito_governo a JOIN partito_governo b
          ON a.partito_id = b.partito_id AND (a.governo_id, a.data_inizio) < (b.governo_id, b.data_inizio)
         AND a.data_inizio <= coalesce(b.data_fine, DATE '9999-12-31')
         AND b.data_inizio <= coalesce(a.data_fine, DATE '9999-12-31')""").fetchall()
    if sovrapposte:
        raise ValueError(f"righe di partito_governo sovrapposte: {sorted({r[0] for r in sovrapposte})}")


def calcola_posizione_coalizione(con: duckdb.DuckDBPyConnection) -> int:
    """Posizioni delle coalizioni (due viste): servono al profilo per tema e alla concordanza con la maggioranza di
    governo; tabella derivata `posizione_coalizione`, esportata nei JSON del sito e nel dataset (D-66, punto 7)."""
    _verifica_partito_governo(con)
    con.execute("DELETE FROM posizione_coalizione")
    con.execute(f"""
        INSERT INTO posizione_coalizione (votazione_id, coalizione_id, {COLONNE_POSIZIONE})
        {_sql_posizioni(SORGENTE_COALIZIONE, "coalizione_id")}""")
    return con.execute("SELECT count(*) FROM posizione_coalizione").fetchone()[0]


# Voti che entrano nella presenza (doc 04, §Presenza): votazioni nominali, per appello e segrete, senza verifiche del numero
# legale e controprove, fuori il periodo della presidenza di Assemblea (D-47, D-50). Le votazioni non contate nel giorno
# di inizio e di fine del mandato (D-62) non hanno righe in `voto`. Stessa selezione per statistiche e presenze mensili.
_VOTI_PRESENZA = f"""
            SELECT v.persona_id, z.ramo, v.espressione, v.stato_gruppo, v.gruppo_id, v.votazione_id, z.modalita, z.data
            FROM voto v
            JOIN votazione z ON z.id = v.votazione_id
            WHERE z.modalita IN ('nominale', 'appello', 'segreta')
              AND z.tipo NOT IN ({_sql_lista(TIPI_ESCLUSI)})
              AND NOT EXISTS (
                  SELECT 1 FROM presidenza_assemblea pa
                  WHERE pa.persona_id = v.persona_id AND pa.ramo = z.ramo
                    AND z.data BETWEEN pa.data_inizio AND coalesce(pa.data_fine, DATE '9999-12-31'))"""


def calcola_statistiche_persona(con: duckdb.DuckDBPyConnection) -> int:
    con.execute("DELETE FROM statistiche_persona")
    con.execute(f"""
        INSERT INTO statistiche_persona (persona_id, ramo, n_votazioni, n_presenze, n_assenze, n_missioni,
                                         pct_presenza, pct_presenza_missioni_assenze, pct_missioni,
                                         n_votazioni_allineamento,
                                         n_voti_diversi_gruppo, pct_allineamento_gruppo, motivo_non_calcolato,
                                         calcolato_il)
        WITH persone AS (
            SELECT DISTINCT persona_id, ramo FROM mandato
            UNION SELECT DISTINCT persona_id, 'parlamento' FROM mandato
        ), presidenze AS (
            SELECT DISTINCT persona_id, ramo FROM presidenza_assemblea
            UNION SELECT DISTINCT persona_id, 'parlamento' FROM presidenza_assemblea
        ), voti_ramo AS ({_VOTI_PRESENZA}
        ), voti AS (
            -- 'parlamento': i due rami insieme, ogni votazione conta per sé
            SELECT * FROM voti_ramo
            UNION ALL
            SELECT * REPLACE ('parlamento' AS ramo) FROM voti_ramo
        ), presenze AS (
            SELECT persona_id, ramo,
                   count(*) AS n_votazioni,
                   count(*) FILTER (WHERE espressione IN ({_sql_lista(PRESENTI)})) AS n_presenze,
                   count(*) FILTER (WHERE espressione = 'assente') AS n_assenze,
                   count(*) FILTER (WHERE espressione = 'missione') AS n_missioni
            FROM voti GROUP BY ALL
        ), allineamento AS (
            SELECT x.persona_id, x.ramo,
                   count(*) AS n_confrontabili,
                   count(*) FILTER (WHERE x.espressione = pg.posizione) AS n_concordi
            FROM voti x
            JOIN posizione_gruppo pg ON pg.votazione_id = x.votazione_id AND pg.gruppo_id = x.gruppo_id
            WHERE x.modalita <> 'segreta' AND x.stato_gruppo = 'registrato'
              AND x.espressione IN ({_sql_lista(SCELTE)}) AND pg.posizione IN ({_sql_lista(POSIZIONI_NETTE)})
            GROUP BY ALL
        ), unite AS (
            SELECT p.persona_id, p.ramo, pr.n_votazioni, pr.n_presenze, pr.n_assenze, pr.n_missioni,
                   coalesce(al.n_confrontabili, 0) AS n_confrontabili, coalesce(al.n_concordi, 0) AS n_concordi,
                   pz.persona_id IS NOT NULL AS presidenza
            FROM persone p
            LEFT JOIN presenze pr USING (persona_id, ramo)
            LEFT JOIN allineamento al USING (persona_id, ramo)
            LEFT JOIN presidenze pz USING (persona_id, ramo)
        )
        SELECT persona_id, ramo,
               -- senza voti fuori dalla presidenza i conteggi non esistono: NULL, mai 0 (D-47, D-50)
               CASE WHEN presidenza AND n_votazioni IS NULL THEN NULL ELSE coalesce(n_votazioni, 0) END,
               CASE WHEN presidenza AND n_votazioni IS NULL THEN NULL ELSE coalesce(n_presenze, 0) END,
               CASE WHEN presidenza AND n_votazioni IS NULL THEN NULL ELSE coalesce(n_assenze, 0) END,
               CASE WHEN presidenza AND n_votazioni IS NULL THEN NULL ELSE coalesce(n_missioni, 0) END,
               CASE WHEN n_votazioni - n_missioni > 0 THEN 100.0 * n_presenze / (n_votazioni - n_missioni) END,
               CASE WHEN n_votazioni > 0 THEN 100.0 * n_presenze / n_votazioni END,
               -- D-138 D: missioni sulle stesse votazioni; NULL solo dove non ci sono votazioni (presidenza)
               CASE WHEN n_votazioni > 0 THEN 100.0 * n_missioni / n_votazioni END,
               CASE WHEN presidenza AND n_votazioni IS NULL THEN NULL ELSE n_confrontabili END,
               CASE WHEN presidenza AND n_votazioni IS NULL THEN NULL ELSE n_confrontabili - n_concordi END,
               CASE WHEN n_confrontabili > 0 THEN 100.0 * n_concordi / n_confrontabili END,
               CASE WHEN presidenza THEN 'presidenza_assemblea' END,
               ?
        FROM unite
    """, [datetime.now()])
    return con.execute("SELECT count(*) FROM statistiche_persona").fetchone()[0]


def calcola_presenza_mensile(con: duckdb.DuckDBPyConnection) -> int:
    """Presenza per persona, ramo e mese (AAAA-MM), con la formula di statistiche_persona sugli stessi voti: la somma dei
    mesi è uguale ai totali del ramo. Nessuna riga per i mesi senza votazioni contate per la persona."""
    con.execute("DELETE FROM presenza_mensile")
    con.execute(f"""
        INSERT INTO presenza_mensile (persona_id, ramo, mese, n_votazioni, n_presenze, n_assenze, n_missioni, pct_presenza)
        WITH voti AS ({_VOTI_PRESENZA})
        SELECT persona_id, ramo, strftime(data, '%Y-%m') AS mese, count(*),
               count(*) FILTER (WHERE espressione IN ({_sql_lista(PRESENTI)})),
               count(*) FILTER (WHERE espressione = 'assente'),
               count(*) FILTER (WHERE espressione = 'missione'),
               CASE WHEN count(*) FILTER (WHERE espressione <> 'missione') > 0
                    THEN 100.0 * count(*) FILTER (WHERE espressione IN ({_sql_lista(PRESENTI)}))
                         / count(*) FILTER (WHERE espressione <> 'missione') END
        FROM voti GROUP BY ALL""")
    return con.execute("SELECT count(*) FROM presenza_mensile").fetchone()[0]


# Votazioni con tema primario nel perimetro delle posizioni (D-65 a), con il flag delle principali (D-39, T2.6).
_VOTAZIONI_TEMA = f"""
    SELECT z.id AS votazione_id, z.ramo, vt.tema_id, z.is_principale AS principale
    FROM votazione z
    JOIN votazione_tema vt ON vt.votazione_id = z.id
    WHERE {PERIMETRO_POSIZIONI} AND vt.tema_id IS NOT NULL"""

# Posizione per soggetto e votazione: gruppi, partiti, coalizioni (posizioni calcolate, NULL fuori) e persone
# (espressioni del profilo, fuori il periodo della presidenza di Assemblea, D-47, D-50; dentro i voti senza gruppo, D-35).
_POSIZIONI_SOGGETTI = f"""
    SELECT 'gruppo' AS soggetto_tipo, gruppo_id AS soggetto_id, votazione_id, posizione
    FROM posizione_gruppo WHERE posizione IS NOT NULL
    UNION ALL
    SELECT 'partito', partito_id, votazione_id, posizione FROM posizione_partito WHERE posizione IS NOT NULL
    UNION ALL
    SELECT 'coalizione', coalizione_id, votazione_id, posizione FROM posizione_coalizione WHERE posizione IS NOT NULL
    UNION ALL
    SELECT 'persona', v.persona_id, v.votazione_id, v.espressione
    FROM voto v JOIN votazione z ON z.id = v.votazione_id
    WHERE {PERIMETRO_POSIZIONI} AND v.espressione IN ({_sql_lista(ESPRESSIONI_PROFILO)})
      AND NOT EXISTS (
          SELECT 1 FROM presidenza_assemblea pa
          WHERE pa.persona_id = v.persona_id AND pa.ramo = z.ramo
            AND z.data BETWEEN pa.data_inizio AND coalesce(pa.data_fine, DATE '9999-12-31'))"""


def calcola_profilo_tema(con: duckdb.DuckDBPyConnection) -> int:
    """Profilo per tema (doc 04; D-55 punto 7; D-65 a; D-66): quote sulle votazioni con una posizione calcolata, sulle
    sole principali e su tutte; concordanza con la posizione netta della coalizione di maggioranza alla data."""
    con.execute("DELETE FROM profilo_tema")
    quote = ",\n".join(
        f"100.0 * count(*) FILTER (WHERE posizione = '{q}') / count(*)" if q != "diviso" else
        f"CASE WHEN soggetto_tipo <> 'persona' THEN 100.0 * count(*) FILTER (WHERE posizione = '{q}') / count(*) END"
        for q in QUOTE_PROFILO)
    con.execute(f"""
        INSERT INTO profilo_tema (soggetto_tipo, soggetto_id, ramo, tema_id, solo_principali, n_votazioni,
                                  pct_favorevole, pct_contrario, pct_astenuto, pct_assente, pct_non_votante, pct_diviso,
                                  n_votazioni_maggioranza, pct_con_maggioranza_governo)
        WITH magg AS (
            SELECT votazione_id, posizione AS posizione_maggioranza FROM posizione_coalizione
            WHERE coalizione_id = '{COALIZIONE_MAGGIORANZA}' AND posizione IN ({_sql_lista(POSIZIONI_NETTE)})
        ), base AS (
            SELECT s.soggetto_tipo, s.soggetto_id, t.ramo, t.tema_id, t.principale, s.posizione, m.posizione_maggioranza
            FROM ({_POSIZIONI_SOGGETTI}) s
            JOIN ({_VOTAZIONI_TEMA}) t USING (votazione_id)
            LEFT JOIN magg m USING (votazione_id)
        ), rami AS (
            SELECT * FROM base
            UNION ALL
            -- i gruppi appartengono a un solo ramo: nessuna riga 'parlamento'
            SELECT * REPLACE ('parlamento' AS ramo) FROM base WHERE soggetto_tipo <> 'gruppo'
        ), insiemi AS (
            SELECT r.*, sp.solo_principali FROM rami r
            JOIN (VALUES (FALSE), (TRUE)) sp(solo_principali) ON NOT sp.solo_principali OR r.principale
        )
        SELECT soggetto_tipo, soggetto_id, ramo, tema_id, solo_principali, count(*),
               {quote},
               count(*) FILTER (WHERE posizione IN ({_sql_lista(POSIZIONI_NETTE)}) AND posizione_maggioranza IS NOT NULL)
                   AS n_magg,
               CASE WHEN n_magg > 0 THEN 100.0 * count(*) FILTER (WHERE posizione = posizione_maggioranza) / n_magg END
        FROM insiemi
        GROUP BY soggetto_tipo, soggetto_id, ramo, tema_id, solo_principali
    """)
    return con.execute("SELECT count(*) FROM profilo_tema").fetchone()[0]


def calcola_affinita(con: duckdb.DuckDBPyConnection) -> int:
    """Affinità tra gruppi e tra partiti (doc 04): votazioni in cui entrambi hanno una posizione netta, generale
    (tema_id NULL) e per tema primario (D-65 a). Entrambi gli ordini della coppia e la coppia con sé stesso."""
    con.execute("DELETE FROM affinita")
    con.execute(f"""
        INSERT INTO affinita (soggetto_tipo, a_id, b_id, ramo, tema_id, n_votazioni, pct_concordanza)
        WITH nette AS (
            SELECT 'gruppo' AS soggetto_tipo, gruppo_id AS soggetto_id, votazione_id, posizione FROM posizione_gruppo
            WHERE posizione IN ({_sql_lista(POSIZIONI_NETTE)})
            UNION ALL
            SELECT 'partito', partito_id, votazione_id, posizione FROM posizione_partito
            WHERE posizione IN ({_sql_lista(POSIZIONI_NETTE)})
        ), base AS (
            SELECT n.*, z.ramo, vt.tema_id
            FROM nette n
            JOIN votazione z ON z.id = n.votazione_id
            LEFT JOIN votazione_tema vt ON vt.votazione_id = n.votazione_id
        ), rami AS (
            SELECT * FROM base
            UNION ALL
            SELECT * REPLACE ('parlamento' AS ramo) FROM base WHERE soggetto_tipo = 'partito'
        ), ambiti AS (
            SELECT * REPLACE (NULL::TEXT AS tema_id) FROM rami
            UNION ALL
            SELECT * FROM rami WHERE tema_id IS NOT NULL
        )
        SELECT a.soggetto_tipo, a.soggetto_id, b.soggetto_id, a.ramo, a.tema_id, count(*),
               100.0 * count(*) FILTER (WHERE a.posizione = b.posizione) / count(*)
        FROM ambiti a
        JOIN ambiti b ON b.soggetto_tipo = a.soggetto_tipo AND b.votazione_id = a.votazione_id AND b.ramo = a.ramo
                     AND b.tema_id IS NOT DISTINCT FROM a.tema_id
        GROUP BY ALL
    """)
    return con.execute("SELECT count(*) FROM affinita").fetchone()[0]


def votazioni_senza_tema(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Votazioni del perimetro delle posizioni escluse dai profili per tema perché senza tema primario (D-65 a)."""
    return dict(con.execute(f"""
        SELECT z.ramo, count(*) FROM votazione z
        LEFT JOIN votazione_tema vt ON vt.votazione_id = z.id
        WHERE {PERIMETRO_POSIZIONI} AND vt.tema_id IS NULL
        GROUP BY ALL ORDER BY ALL""").fetchall())


def esegui(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Ricalcola da zero tutte le tabelle derivate delle metriche. Idempotente."""
    con.execute("BEGIN TRANSACTION")
    try:
        conteggi = {
            "posizione_gruppo": calcola_posizione_gruppo(con),
            "posizione_partito": calcola_posizione_partito(con),
            "posizione_coalizione": calcola_posizione_coalizione(con),
            "statistiche_persona": calcola_statistiche_persona(con),
            "presenza_mensile": calcola_presenza_mensile(con),
            "profilo_tema": calcola_profilo_tema(con),
            "affinita": calcola_affinita(con),
        }
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    log.info("metriche: %s; votazioni senza tema fuori dai profili: %s",
             ", ".join(f"{k}={n}" for k, n in conteggi.items()), votazioni_senza_tema(con))
    return conteggi
