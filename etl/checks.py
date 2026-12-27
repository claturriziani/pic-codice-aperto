"""Controlli di qualità dei dati.

Ogni controllo scrive le anomalie in `controllo_qualita` con una gravità.
Se c'è almeno un'anomalia "bloccante" il run fallisce e il deploy non parte
(docs/02_MODELLO_DATI.md).
"""

from __future__ import annotations

import logging
import re
from typing import Callable

import duckdb

import config
from transform_votazioni import sql_non_contate_subentro

log = logging.getLogger("checks")

# D-168 (punto 1, la redazione 26/11/2026): anomalie che non fermano la pubblicazione ma vanno controllate a mano. Il dettaglio
# comincia con questo testo; notte.py le scrive nel log con lo stesso prefisso e la dashboard della redazione le mostra.
DA_CONTROLLARE = "DA CONTROLLARE: "

# Persone con almeno una firma valida (D-124, D-125): stessa regola di export_sito.SQL_FIRME_VALIDE (contatori del profilo).
SQL_FIRME_VALIDE_PERSONE = """
    SELECT DISTINCT f.persona_id FROM firma_atto f JOIN atto a ON a.id = f.atto_id
    WHERE f.data_ritiro IS NULL
      AND EXISTS (SELECT 1 FROM mandato m WHERE m.persona_id = f.persona_id AND m.ramo = a.ramo)"""


class ControlloBloccanteError(RuntimeError):
    """Almeno un controllo bloccante è fallito."""


def controllo_totali_votazione(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Votazioni nominali: favorevoli/contrari/astenuti ufficiali = conteggi da `voto` (D-23).

    Il confronto è esatto. Ogni discrepanza si classifica:
    - `totali_anomalia_fonte` (warning): i voti individuali come pubblicati dalla fonte
      (`conteggio_fonte`) coincidono con i nostri e differiscono dai totali ufficiali,
      quindi l'incoerenza è già nei dati ufficiali. Su una votazione principale (D-39) è
      bloccante, salvo nota editoriale approvata in `nota_anomalia`;
    - `totali_errore_etl` (bloccante): in tutti gli altri casi, compreso quello in cui
      il conteggio di fonte manca e non si può dimostrare che l'errore sia della fonte.
    Totali ufficiali mancanti: `totali_non_disponibili` (warning), il valore resta NULL.
    """
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        WITH nostri AS (
            SELECT votazione_id,
                   count(*) FILTER (WHERE espressione = 'favorevole') AS fav,
                   count(*) FILTER (WHERE espressione = 'contrario')  AS con,
                   count(*) FILTER (WHERE espressione = 'astenuto')   AS ast
            FROM voto GROUP BY votazione_id
        ),
        confronto AS (
            SELECT v.id, v.is_principale,
                   v.favorevoli AS u_fav, v.contrari AS u_con, v.astenuti AS u_ast,
                   coalesce(n.fav, 0) AS n_fav, coalesce(n.con, 0) AS n_con, coalesce(n.ast, 0) AS n_ast,
                   f.favorevoli AS f_fav, f.contrari AS f_con, f.astenuti AS f_ast,
                   na.stato = 'approvata' AS nota_approvata
            FROM votazione v
            LEFT JOIN nostri n ON n.votazione_id = v.id
            LEFT JOIN conteggio_fonte f ON f.votazione_id = v.id
            LEFT JOIN nota_anomalia na ON na.tipo_oggetto = 'votazione' AND na.oggetto_id = v.id
            -- votazioni con voto individuale palese: elettroniche e per appello nominale (Senato, D-43)
            WHERE v.modalita IN ('nominale', 'appello')
        ),
        classificate AS (
            SELECT *,
                   CASE
                     WHEN u_fav IS NULL OR u_con IS NULL OR u_ast IS NULL THEN 'non_disponibili'
                     WHEN u_fav = n_fav AND u_con = n_con AND u_ast = n_ast THEN 'ok'
                     WHEN f_fav = n_fav AND f_con = n_con AND f_ast = n_ast THEN 'anomalia_fonte'
                     ELSE 'errore_etl'
                   END AS esito
            FROM confronto
        )
        SELECT ?, 'totali_' || esito, id,
               CASE
                 WHEN esito = 'non_disponibili' THEN 'warning'
                 WHEN esito = 'errore_etl' THEN 'bloccante'
                 WHEN is_principale AND NOT coalesce(nota_approvata, FALSE) THEN 'bloccante'
                 ELSE 'warning'
               END,
               CASE
                 WHEN esito = 'non_disponibili' THEN
                   'totali ufficiali non disponibili: confronto impossibile'
                 WHEN esito = 'anomalia_fonte' THEN
                   format('anomalia di fonte: i voti individuali pubblicati danno F/C/A {}/{}/{}, i totali ufficiali {}/{}/{}; l''ETL riproduce i voti individuali della fonte',
                          f_fav, f_con, f_ast, u_fav, u_con, u_ast)
                   || CASE WHEN is_principale AND NOT coalesce(nota_approvata, FALSE)
                           THEN '. Votazione principale senza nota editoriale approvata' ELSE '' END
                 WHEN f_fav IS NULL OR f_con IS NULL OR f_ast IS NULL THEN
                   format('errore ETL: ufficiali F/C/A {}/{}/{}, da voti individuali {}/{}/{}; conteggio di fonte non disponibile, impossibile attribuire l''incoerenza alla fonte',
                          u_fav, u_con, u_ast, n_fav, n_con, n_ast)
                 ELSE
                   format('errore ETL: ufficiali F/C/A {}/{}/{}, voti individuali della fonte {}/{}/{}, dopo la normalizzazione {}/{}/{}',
                          u_fav, u_con, u_ast, f_fav, f_con, f_ast, n_fav, n_con, n_ast)
               END
        FROM classificate
        WHERE esito <> 'ok'
        """,
        [run_id],
    )
    _soglia_anomalie_fonte(con, run_id)


def _soglia_anomalie_fonte(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Se le anomalie di fonte superano la soglia sulle votazioni nominali di un ramo: bloccante."""
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        WITH per_ramo AS (
            SELECT v.ramo,
                   count(*) AS nominali,
                   count(q.oggetto_id) AS anomalie
            FROM votazione v
            LEFT JOIN controllo_qualita q
                   ON q.oggetto_id = v.id AND q.run_id = ? AND q.controllo = 'totali_anomalia_fonte'
            WHERE v.modalita IN ('nominale', 'appello')
            GROUP BY v.ramo
        )
        SELECT ?, 'soglia_anomalie_fonte', ramo, 'bloccante',
               format('{} anomalie di fonte su {} votazioni nominali ({:.2f}%), oltre la soglia del {:.2f}%',
                      anomalie, nominali, 100.0 * anomalie / nominali, 100.0 * ?)
        FROM per_ramo
        WHERE anomalie > nominali * ?
        """,
        [run_id, run_id, config.SOGLIA_ANOMALIE_FONTE, config.SOGLIA_ANOMALIE_FONTE],
    )


def controllo_votazioni_mancanti_fonte(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Votazioni assenti dalla fonte ufficiale (`votazione_mancante_fonte`): warning, mai bloccante.

    Non sono anomalie di totale e non entrano nella soglia di D-23, che conta solo
    `totali_anomalia_fonte`. Una votazione smette di essere segnalata quando compare in
    `votazione` da una fonte ufficiale (fonte_id diverso da 'openpolis').
    """
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        SELECT ?, 'votazioni_mancanti_fonte', m.votazione_id, 'warning',
               format('votazione assente dalla fonte ufficiale ({}): {} del {}, seduta {}, tipo {}; rilevata da {} ({})',
                      m.ramo, coalesce(m.descrizione, 'senza descrizione'), m.data,
                      coalesce(CAST(m.seduta AS TEXT), 'n.d.'), coalesce(m.tipo, 'n.d.'),
                      m.rilevata_da, coalesce(m.id_riscontro, 'n.d.'))
        FROM votazione_mancante_fonte m
        WHERE NOT EXISTS (
            SELECT 1 FROM votazione v
            WHERE v.id = m.votazione_id AND coalesce(v.fonte_id, '') <> 'openpolis'
        )
        """,
        [run_id],
    )


def controllo_adesioni_buchi(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Giorni senza gruppo tra due adesioni della stessa persona nello stesso ramo.

    Le adesioni sono a intervalli chiusi (transform_anagrafica.normalizza_cambi): c'è un buco se la
    successiva inizia più di un giorno dopo la fine della precedente. Il periodo iniziale tra
    proclamazione e costituzione dei gruppi non è un buco. Un buco che coincide con un periodo di
    `periodo_senza_gruppo` (verificato sulla fonte ufficiale, D-35) è `info`; gli altri `warning`
    (diventano bloccanti se ci cade un voto: controllo_voti_senza_gruppo). Un periodo documentato
    può essere anche **iniziale**: dall'inizio del mandato al giorno prima della prima adesione nel
    ramo (es. un subentrante proclamato il giorno prima di aderire); è `info` se coincide. Un periodo
    documentato che non corrisponde né a un buco né a un periodo iniziale è `warning`: l'elenco va aggiornato.
    Un periodo può essere **aperto** (data_fine vuota, D-155): dal giorno dopo la fine dell'ultima adesione nel ramo,
    con il mandato in corso e nessuna adesione successiva; è `info` se coincide, altrimenti (per esempio la fonte
    registra un nuovo gruppo) è `warning` come periodo superato: va chiuso nel CSV.
    """
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        WITH a AS (
            SELECT a.persona_id, g.ramo, a.gruppo_id, a.data_fine,
                   lead(a.data_inizio) OVER (PARTITION BY a.persona_id, g.ramo ORDER BY a.data_inizio) AS succ,
                   lead(a.gruppo_id) OVER (PARTITION BY a.persona_id, g.ramo ORDER BY a.data_inizio) AS gruppo_succ
            FROM adesione_gruppo a JOIN gruppo g ON g.id = a.gruppo_id
        ),
        buchi AS (
            SELECT persona_id, ramo, gruppo_id, gruppo_succ, data_fine + 1 AS inizio, succ - 1 AS fine
            FROM a WHERE succ > data_fine + 1
        ),
        iniziali AS (  -- dall'inizio del mandato al giorno prima della prima adesione nel ramo
            SELECT m.persona_id, m.ramo, m.data_inizio AS inizio, min(a.data_inizio) - 1 AS fine,
                   arg_min(a.gruppo_id, a.data_inizio) AS gruppo_succ
            FROM mandato m
            JOIN adesione_gruppo a ON a.persona_id = m.persona_id
            JOIN gruppo g ON g.id = a.gruppo_id AND g.ramo = m.ramo
            WHERE a.data_inizio >= m.data_inizio
            GROUP BY m.persona_id, m.ramo, m.data_inizio
            HAVING min(a.data_inizio) > m.data_inizio
        ),
        finali AS (  -- D-155: dopo l'ultima adesione chiusa, mandato in corso e nessuna adesione successiva
            SELECT a.persona_id, a.ramo, a.data_fine + 1 AS inizio, a.gruppo_id
            FROM a
            JOIN mandato m ON m.persona_id = a.persona_id AND m.ramo = a.ramo
                          AND m.data_inizio <= a.data_fine AND m.data_fine IS NULL
            WHERE a.succ IS NULL AND a.data_fine IS NOT NULL
        )
        SELECT ?, 'adesioni_buchi', b.persona_id,
               CASE WHEN p.persona_id IS NULL THEN 'warning' ELSE 'info' END,
               format('{}: nessun gruppo dal {} al {} ({} giorni), tra {} e {}{}',
                      b.ramo, b.inizio, b.fine, b.fine - b.inizio + 1, b.gruppo_id, b.gruppo_succ,
                      CASE WHEN p.persona_id IS NULL THEN '; non documentato in periodi_senza_gruppo.csv'
                           ELSE '; documentato: ' || p.fonte_uri END)
        FROM buchi b
        LEFT JOIN periodo_senza_gruppo p
               ON p.persona_id = b.persona_id AND p.ramo = b.ramo
              AND p.data_inizio = b.inizio AND p.data_fine = b.fine
        UNION ALL
        SELECT ?, 'adesioni_buchi', i.persona_id, 'info',
               format('{}: nessun gruppo dal {} al {} ({} giorni), dall''inizio del mandato alla prima adesione ({}); documentato: {}',
                      i.ramo, i.inizio, i.fine, i.fine - i.inizio + 1, i.gruppo_succ, p.fonte_uri)
        FROM iniziali i
        JOIN periodo_senza_gruppo p
          ON p.persona_id = i.persona_id AND p.ramo = i.ramo AND p.data_inizio = i.inizio AND p.data_fine = i.fine
        UNION ALL
        SELECT ?, 'adesioni_buchi', f.persona_id, 'info',
               format('{}: nessun gruppo dal {}, in corso, dopo {} (nessuna adesione successiva); documentato: {}',
                      f.ramo, f.inizio, f.gruppo_id, p.fonte_uri)
        FROM finali f
        JOIN periodo_senza_gruppo p
          ON p.persona_id = f.persona_id AND p.ramo = f.ramo AND p.data_inizio = f.inizio AND p.data_fine IS NULL
        UNION ALL
        SELECT ?, 'periodo_senza_gruppo_superato', p.persona_id, 'warning',
               format('{}: il periodo documentato dal {} al {} non corrisponde più a un buco tra adesioni',
                      p.ramo, p.data_inizio, coalesce(CAST(p.data_fine AS VARCHAR), 'in corso'))
        FROM periodo_senza_gruppo p
        WHERE NOT EXISTS (SELECT 1 FROM buchi b WHERE b.persona_id = p.persona_id AND b.ramo = p.ramo
                          AND b.inizio = p.data_inizio AND b.fine = p.data_fine)
          AND NOT EXISTS (SELECT 1 FROM iniziali i WHERE i.persona_id = p.persona_id AND i.ramo = p.ramo
                          AND i.inizio = p.data_inizio AND i.fine = p.data_fine)
          AND NOT EXISTS (SELECT 1 FROM finali f WHERE f.persona_id = p.persona_id AND f.ramo = p.ramo
                          AND f.inizio = p.data_inizio AND p.data_fine IS NULL)
          AND EXISTS (SELECT 1 FROM mandato m WHERE m.ramo = p.ramo)  -- solo ad anagrafica caricata
        """,
        [run_id, run_id, run_id, run_id],
    )


def controllo_voti_senza_gruppo(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Ogni voto ha un gruppo, salvo i periodi di "nessun gruppo registrato" ammessi.

    - Periodo documentato in `periodo_senza_gruppo` (D-35): `info`, una riga per periodo.
    - Periodo iniziale non documentato (D-51): voto tra l'inizio del mandato e il giorno prima della
      prima adesione nel ramo, secondo i dati ufficiali. È "nessun gruppo registrato" in automatico:
      `warning`, una riga per persona e periodo, con le fonti del mandato e della prima adesione.
    - Periodo iniziale in corso (D-162): mandato aperto e nessuna adesione nel ramo dall'inizio del mandato
      (parlamentare appena entrato, gruppo non ancora nella fonte): voti dall'inizio del mandato in poi, `warning`
      con la fonte del mandato. Finisce da solo quando la fonte registra la prima adesione (diventa il caso D-51).
    - Ogni altro voto senza gruppo (anche un buco a metà mandato non documentato) è bloccante.
    """
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        WITH iniziali AS (
            SELECT m.persona_id, m.ramo, m.data_inizio AS inizio, min(a.data_inizio) - 1 AS fine,
                   any_value(m.fonte_uri) AS fonte_mandato, arg_min(a.fonte_uri, a.data_inizio) AS fonte_adesione
            FROM mandato m
            JOIN adesione_gruppo a ON a.persona_id = m.persona_id
            JOIN gruppo g ON g.id = a.gruppo_id AND g.ramo = m.ramo
            WHERE a.data_inizio >= m.data_inizio
            GROUP BY m.persona_id, m.ramo, m.data_inizio
            HAVING min(a.data_inizio) > m.data_inizio
        ),
        iniziali_aperti AS (
            SELECT m.persona_id, m.ramo, m.data_inizio AS inizio, any_value(m.fonte_uri) AS fonte_mandato
            FROM mandato m
            WHERE m.data_fine IS NULL AND m.fonte_uri IS NOT NULL AND NOT EXISTS (
                SELECT 1 FROM adesione_gruppo a JOIN gruppo g ON g.id = a.gruppo_id AND g.ramo = m.ramo
                WHERE a.persona_id = m.persona_id AND coalesce(a.data_fine, DATE '9999-12-31') >= m.data_inizio)
            GROUP BY m.persona_id, m.ramo, m.data_inizio
        ),
        senza AS (
            SELECT v.votazione_id, v.persona_id, z.ramo, z.data, p.data_inizio AS p_inizio, p.fonte_uri,
                   i.inizio AS i_inizio, i.fine AS i_fine, i.fonte_mandato, i.fonte_adesione,
                   ia.inizio AS ia_inizio, ia.fonte_mandato AS ia_fonte
            FROM voto v
            JOIN votazione z ON z.id = v.votazione_id
            LEFT JOIN periodo_senza_gruppo p
                   ON p.persona_id = v.persona_id AND p.ramo = z.ramo
                  AND z.data BETWEEN p.data_inizio AND coalesce(p.data_fine, DATE '9999-12-31')  -- D-155: aperto
            LEFT JOIN iniziali i
                   ON i.persona_id = v.persona_id AND i.ramo = z.ramo AND z.data BETWEEN i.inizio AND i.fine
            LEFT JOIN iniziali_aperti ia
                   ON ia.persona_id = v.persona_id AND ia.ramo = z.ramo AND z.data >= ia.inizio
            WHERE v.gruppo_id IS NULL
        )
        SELECT ?, 'voti_senza_gruppo', persona_id || ' ' || votazione_id, 'bloccante',
               format('{}: voto del {} senza gruppo fuori dai periodi documentati in periodi_senza_gruppo.csv '
                      'e dal periodo iniziale del mandato', ramo, data)
        FROM senza WHERE p_inizio IS NULL AND i_inizio IS NULL AND ia_inizio IS NULL
        UNION ALL
        SELECT ?, 'voti_senza_gruppo', persona_id, 'info',
               format('{}: {} voti con "nessun gruppo registrato" nel periodo documentato dal {} ({})',
                      ramo, count(*), p_inizio, fonte_uri)
        FROM senza WHERE p_inizio IS NOT NULL
        GROUP BY persona_id, ramo, p_inizio, fonte_uri
        UNION ALL
        SELECT ?, 'voti_senza_gruppo', persona_id, 'warning',
               format('{}: {} voti con "nessun gruppo registrato" nel periodo iniziale automatico dal {} al {} (D-51); '
                      'fonti: mandato {} e prima adesione {}', ramo, count(*), i_inizio, i_fine, fonte_mandato, fonte_adesione)
        FROM senza WHERE p_inizio IS NULL AND i_inizio IS NOT NULL
        GROUP BY persona_id, ramo, i_inizio, i_fine, fonte_mandato, fonte_adesione
        UNION ALL
        SELECT ?, 'voti_senza_gruppo', persona_id, 'warning',
               format('{}: {} voti con "nessun gruppo registrato" nel periodo iniziale in corso dal {} (D-162): '
                      'nessuna adesione nella fonte; fonte: mandato {}', ramo, count(*), ia_inizio, ia_fonte)
        FROM senza WHERE p_inizio IS NULL AND i_inizio IS NULL AND ia_inizio IS NOT NULL
        GROUP BY persona_id, ramo, ia_inizio, ia_fonte
        """,
        [run_id, run_id, run_id, run_id],
    )


def controllo_votazioni_fonte_uri(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Nessuna votazione senza `fonte_uri` (lo schema lo impone; il controllo resta come rete di sicurezza)."""
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        SELECT ?, 'votazione_senza_fonte_uri', id, 'bloccante', 'votazione senza fonte_uri'
        FROM votazione WHERE fonte_uri IS NULL OR trim(fonte_uri) = ''
        """,
        [run_id],
    )


def controllo_voto_non_attribuito(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Voti della fonte senza un parlamentare dell'anagrafica. Identificativo non valido nella fonte
    (id numerico 0, es. `d0_19`): warning, è un'anomalia di fonte; qualsiasi altro URI: bloccante,
    perché indica un buco della nostra anagrafica."""
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        SELECT ?, 'voto_non_attribuito', n.uri_fonte,
               CASE WHEN regexp_matches(n.uri_fonte, '/d0_[0-9]+$') THEN 'warning' ELSE 'bloccante' END,
               format('{}: {} voti in {} votazioni dal {} al {} con un parlamentare assente dall''anagrafica{}',
                      z.ramo, count(*), count(DISTINCT n.votazione_id), min(z.data), max(z.data),
                      CASE WHEN regexp_matches(n.uri_fonte, '/d0_[0-9]+$')
                           THEN ' (identificativo non valido nella fonte: voto non attribuito)' ELSE '' END)
        FROM voto_non_attribuito n JOIN votazione z ON z.id = n.votazione_id
        GROUP BY n.uri_fonte, z.ramo
        """,
        [run_id],
    )


def controllo_gruppo_voto_adesioni(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Camera: il gruppo scritto sul voto (`gruppo_fonte_id`) coincide con l'adesione alla data? Warning,
    una riga per persona e coppia di gruppi, con periodo e numero di voti (D-32, D-42)."""
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        WITH ade AS (
            SELECT v.persona_id, v.gruppo_fonte_id, z.data, a.gruppo_id AS gruppo_adesione
            FROM voto v
            JOIN votazione z ON z.id = v.votazione_id AND z.ramo = 'camera'
            LEFT JOIN (SELECT a.* FROM adesione_gruppo a JOIN gruppo g ON g.id = a.gruppo_id AND g.ramo = 'camera') a
                   ON a.persona_id = v.persona_id
                  AND z.data BETWEEN a.data_inizio AND coalesce(a.data_fine, DATE '9999-12-31')
            WHERE v.gruppo_fonte_id IS NOT NULL
        )
        SELECT ?, 'gruppo_voto_adesioni', persona_id, 'warning',
               format('camera: gruppo sul voto {}{} e adesione alla data {} in {} voti dal {} al {}',
                      gruppo_fonte_id,
                      CASE WHEN gruppo_fonte_id NOT IN (SELECT id FROM gruppo) THEN ' (non descritto nella fonte, vale l''adesione: D-42)' ELSE '' END,
                      coalesce(gruppo_adesione, 'nessuna'), count(*), min(data), max(data))
        FROM ade
        WHERE gruppo_adesione IS DISTINCT FROM gruppo_fonte_id
        GROUP BY persona_id, gruppo_fonte_id, gruppo_adesione
        """,
        [run_id],
    )


def controllo_membri_votazione(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Voti per votazione = membri in carica alla data, dai mandati (T1.7; T5.1, D-168).

    Chi presiede l'Assemblea, nel periodo della presidenza (vista presidenza_assemblea), non è atteso; al Senato, nel
    giorno di inizio o fine del mandato, le votazioni non contate di D-62 non sono attese.
    - Camera, giorno di inizio o di fine del mandato, nessuna riga della persona nella votazione: `info`, una riga per
      persona (fatto registrato in DATA_NOTES, 25/11/2026; nessuna regola sulle metriche: senza riga non si conta nulla).
    - Votazioni in config.MEMBRI_SCARTI_DOCUMENTATI (scarto descritto in DATA_NOTES): `warning`, una riga per votazione.
    - Ogni altro scarto tra voti e membri in carica, e ogni voto fuori dal mandato: `warning` con il dettaglio che comincia
      con DA_CONTROLLARE. I dati si pubblicano; la procedura notturna scrive queste righe nel log e la dashboard della
      redazione le mostra in rosso (D-168, punto 1 deciso dalla redazione il 26/11/2026).
    Solo votazioni con voti individuali caricati.
    """
    documentate = list(config.MEMBRI_SCARTI_DOCUMENTATI)
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        WITH con_voti AS (SELECT DISTINCT votazione_id FROM voto),
        attesi AS (
            SELECT z.id, z.ramo, z.data, m.persona_id, m.data_inizio, m.data_fine
            FROM votazione z JOIN con_voti c ON c.votazione_id = z.id
            JOIN mandato m ON m.ramo = z.ramo AND z.data BETWEEN m.data_inizio AND coalesce(m.data_fine, DATE '9999-12-31')
            -- il Presidente di Assemblea nel periodo della presidenza non ha voti registrati (presidenza_assemblea)
            WHERE NOT EXISTS (SELECT 1 FROM presidenza_assemblea p WHERE p.persona_id = m.persona_id AND p.ramo = z.ramo
                              AND z.data BETWEEN p.data_inizio AND coalesce(p.data_fine, DATE '9999-12-31'))
              -- D-62: al Senato, nel giorno di inizio o fine del mandato, le votazioni non contate non sono attese
              AND (z.id, m.persona_id) NOT IN (SELECT votazione_id, persona_id FROM (__NON_CONTATE__))
        ),
        mancanti AS (
            SELECT a.*, coalesce(a.ramo = 'camera' AND (a.data = a.data_inizio OR a.data = a.data_fine), FALSE) AS bordo,
                   a.id IN (SELECT unnest(?::VARCHAR[])) AS documentata
            FROM attesi a
            WHERE NOT EXISTS (SELECT 1 FROM voto v WHERE v.votazione_id = a.id AND v.persona_id = a.persona_id)
        ),
        extra AS (  -- righe di chi non è in carica alla data (il Presidente di Assemblea è in carica: D-50)
            SELECT z.ramo, z.data, v.persona_id FROM voto v JOIN votazione z ON z.id = v.votazione_id
            WHERE NOT EXISTS (SELECT 1 FROM mandato m WHERE m.persona_id = v.persona_id AND m.ramo = z.ramo
                              AND z.data BETWEEN m.data_inizio AND coalesce(m.data_fine, DATE '9999-12-31'))
        ),
        per_votazione AS (
            SELECT z.id, z.ramo, z.data,
                   (SELECT count(*) FROM voto v WHERE v.votazione_id = z.id
                     AND NOT EXISTS (SELECT 1 FROM presidenza_assemblea p WHERE p.persona_id = v.persona_id AND p.ramo = z.ramo
                                     AND z.data BETWEEN p.data_inizio AND coalesce(p.data_fine, DATE '9999-12-31'))) AS voti,
                   (SELECT count(*) FROM attesi a WHERE a.id = z.id) AS in_carica,
                   (SELECT count(*) FROM mancanti x WHERE x.id = z.id AND x.bordo) AS bordo
            FROM votazione z JOIN con_voti c ON c.votazione_id = z.id
        )
        SELECT ?, 'membri_votazione', persona_id, 'info',
               format('{}: nessuna riga nella fonte in {} votazioni del giorno di {} del mandato ({})', ramo, count(*),
                      CASE WHEN any_value(data) = any_value(data_inizio) THEN 'inizio' ELSE 'fine' END, min(data))
        FROM mancanti WHERE bordo AND NOT documentata GROUP BY persona_id, ramo, data
        UNION ALL
        SELECT ?, 'membri_votazione', persona_id, 'warning',
               format('__DA__{}: in carica e senza voto in {} votazioni dal {} al {}', ramo, count(*), min(data), max(data))
        FROM mancanti WHERE NOT bordo AND NOT documentata GROUP BY persona_id, ramo
        UNION ALL
        SELECT ?, 'membri_votazione', persona_id, 'warning',
               format('__DA__{}: voti in {} votazioni fuori dal mandato, dal {} al {}', ramo, count(*), min(data), max(data))
        FROM extra GROUP BY persona_id, ramo
        UNION ALL
        SELECT ?, 'membri_votazione', id, 'warning',
               format(CASE WHEN id IN (SELECT unnest(?::VARCHAR[])) THEN '' ELSE '__DA__' END || '{}: {} voti, {} membri in carica il {} (scarto {}){}', ramo, voti, in_carica - bordo, data,
                      voti - (in_carica - bordo),
                      CASE WHEN id IN (SELECT unnest(?::VARCHAR[])) THEN '; descritto in DATA_NOTES' ELSE '' END)
        FROM per_votazione WHERE voti <> in_carica - bordo
        """.replace("__NON_CONTATE__", sql_non_contate_subentro("voto")).replace("__DA__", DA_CONTROLLARE),
        [documentate, run_id, run_id, run_id, run_id, documentate, documentate],
    )


def controllo_openpolis_totali(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """D-05: totali F/C/A della Camera confrontati con Openpolis su un campione riproducibile (warning).

    Una richiesta per votazione (in cache dopo la prima volta): nel caricamento storico solo un
    campione di config.OPENPOLIS_CAMPIONE_TOTALI votazioni.
    """
    import openpolis_client  # import locale: i controlli senza dati Camera non toccano la rete

    campione = con.execute(
        "SELECT id, fonte_uri, favorevoli, contrari, astenuti FROM votazione "
        "WHERE ramo = 'camera' AND fonte_id = 'camera_sparql' AND modalita = 'nominale' AND contains(fonte_uri, '/vs19_') "
        "ORDER BY md5(id || ?) LIMIT ?",
        [str(config.OPENPOLIS_SEED), config.OPENPOLIS_CAMPIONE_TOTALI]).fetchall()
    righe = []
    for vid, uri, f, c, a in campione:
        try:
            d = openpolis_client.votazione(uri.rsplit("/", 1)[-1])
        except Exception as exc:  # noqa: BLE001 - verifica esterna: un errore non ferma i controlli
            righe.append((run_id, "openpolis_totali", vid, "info", f"Openpolis non disponibile: {type(exc).__name__}"))
            continue
        op = (d.get("n_ayes"), d.get("n_nos"), d.get("n_abstained"))
        if op != (f, c, a):
            righe.append((run_id, "openpolis_totali", vid, "warning",
                          f"totali F/C/A ufficiali {f}/{c}/{a}, Openpolis {op[0]}/{op[1]}/{op[2]}"))
    if righe:
        con.executemany("INSERT INTO controllo_qualita VALUES (?, ?, ?, ?, ?)", righe)
    log.info("openpolis_totali: %d votazioni confrontate, %d differenze", len(campione),
             sum(1 for r in righe if r[3] == "warning"))


def controllo_openpolis_missioni(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """D-05: missioni per deputato confrontate con Openpolis (warning oltre la tolleranza di config).

    Openpolis conta su un universo di votazioni simile ma non identico (DATA_NOTES): piccoli scarti
    sono attesi."""
    if not con.execute("SELECT count(*) FROM voto v JOIN votazione z ON z.id = v.votazione_id "
                       "WHERE z.ramo = 'camera'").fetchone()[0]:
        return
    import openpolis_client

    nostri = dict(con.execute(
        "SELECT p.uri_camera, count(*) FILTER (WHERE v.espressione = 'missione') FROM voto v "
        "JOIN votazione z ON z.id = v.votazione_id AND z.ramo = 'camera' JOIN persona p ON p.id = v.persona_id "
        "GROUP BY p.uri_camera").fetchall())
    persone = dict(con.execute("SELECT uri_camera, id FROM persona WHERE uri_camera IS NOT NULL").fetchall())
    righe = []
    for m in openpolis_client.membri("camera"):
        num = (m.get("ocd_identifier") or "").rsplit("/p", 1)[-1]
        uri = f"http://dati.camera.it/ocd/deputato.rdf/d{num}_19"
        if uri not in nostri or m.get("n_mission") is None:
            continue
        noi, loro = nostri[uri], m["n_mission"]
        if abs(noi - loro) > max(config.OPENPOLIS_TOLLERANZA_MISSIONI_ASSOLUTA, config.OPENPOLIS_TOLLERANZA_MISSIONI * loro):
            righe.append((run_id, "openpolis_missioni", persone[uri], "warning",
                          f"camera: {noi} missioni nei dati ufficiali, {loro} su Openpolis"))
    if righe:
        con.executemany("INSERT INTO controllo_qualita VALUES (?, ?, ?, ?, ?)", righe)


def controllo_voti_senza_partito(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Ogni voto con gruppo ha un partito o lo stato esplicito 'misto_nessuna_componente' (D-49).

    Un voto senza mappatura (vista `voto_partito`) è bloccante: mai un NULL silenzioso. Il Misto
    senza componente è `info`, una riga per persona."""
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        SELECT ?, 'voti_senza_partito', persona_id || ' ' || gruppo_id || coalesce(' ' || componente, ''), 'bloccante',
               format('{} voti senza partito né stato in gruppi_partiti.csv / persone_partiti.csv (es. {})',
                      count(*), min(votazione_id))
        FROM voto_partito WHERE stato_partito IS NULL
        GROUP BY persona_id, gruppo_id, componente
        UNION ALL
        SELECT ?, 'voti_senza_partito', persona_id, 'info',
               format('{} voti con stato "Misto – nessuna componente"', count(*))
        FROM voto_partito WHERE stato_partito = 'misto_nessuna_componente'
        GROUP BY persona_id
        """,
        [run_id, run_id],
    )


def controllo_mappe_partito_sovrapposte(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Due righe di mappatura per la stessa chiave non devono sovrapporsi nelle date (bloccante):
    il partito di un voto deve essere uno solo."""
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        SELECT ?, 'mappe_partito_sovrapposte', a.gruppo_id || coalesce(' ' || a.componente, ''), 'bloccante',
               format('gruppi_partiti.csv: {} dal {} e {} dal {} si sovrappongono',
                      coalesce(a.partito_id, a.stato_partito), a.data_inizio, coalesce(b.partito_id, b.stato_partito), b.data_inizio)
        FROM mappa_gruppo_partito a JOIN mappa_gruppo_partito b
          ON a.gruppo_id = b.gruppo_id AND a.componente IS NOT DISTINCT FROM b.componente AND a.data_inizio < b.data_inizio
         AND b.data_inizio <= coalesce(a.data_fine, DATE '9999-12-31')
        UNION ALL
        SELECT ?, 'mappe_partito_sovrapposte', a.persona_id, 'bloccante',
               format('persone_partiti.csv: {} dal {} e {} dal {} si sovrappongono',
                      coalesce(a.partito_id, a.stato_partito), a.data_inizio, coalesce(b.partito_id, b.stato_partito), b.data_inizio)
        FROM mappa_persona_partito a JOIN mappa_persona_partito b
          ON a.persona_id = b.persona_id AND a.data_inizio < b.data_inizio
         AND b.data_inizio <= coalesce(a.data_fine, DATE '9999-12-31')
        """,
        [run_id, run_id],
    )


def controllo_openpolis_partiti(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """D-05: per i parlamentari in carica, gruppo attuale e sostegno alla maggioranza confrontati con
    Openpolis (`latest_group`, `supports_majority`). Solo warning: Openpolis non ha partiti né
    componenti del Misto, quindi si confrontano il gruppo e il ruolo del nostro partito oggi.

    Le sigle dei gruppi su Openpolis possono essere vecchie (es. "IV-C-RE"): ogni gruppo Openpolis
    si fa corrispondere al nostro gruppo più frequente tra i suoi membri, e si segnalano le persone
    che stanno in un altro gruppo."""
    import collections

    import openpolis_client

    righe_db = con.execute(
        """
        SELECT p.id, g.ramo, p.uri_camera, p.uri_senato, a.gruppo_id,
               coalesce(mp.stato_partito, mg.stato_partito) AS stato,
               coalesce(mp.partito_id, mg.partito_id) AS partito_id, pg.ruolo
        FROM adesione_gruppo a
        JOIN gruppo g ON g.id = a.gruppo_id
        JOIN persona p ON p.id = a.persona_id
        JOIN mandato m ON m.persona_id = p.id AND m.ramo = g.ramo AND m.data_fine IS NULL
        LEFT JOIN mappa_persona_partito mp ON mp.persona_id = p.id AND mp.data_fine IS NULL
        LEFT JOIN mappa_gruppo_partito mg ON mp.persona_id IS NULL AND mg.gruppo_id = a.gruppo_id
             AND mg.componente IS NOT DISTINCT FROM a.componente AND mg.data_fine IS NULL
        LEFT JOIN partito_governo pg ON pg.partito_id = coalesce(mp.partito_id, mg.partito_id) AND pg.data_fine IS NULL
        WHERE a.data_fine IS NULL
        """
    ).fetchall()
    nostri = {}
    for pid, ramo, uri_c, uri_s, gruppo, stato, partito, ruolo in righe_db:
        chiave = (uri_c or "").rsplit("/d", 1)[-1].split("_")[0] if ramo == "camera" else (uri_s or "").rsplit("/", 1)[-1]
        nostri[(ramo, chiave)] = (pid, gruppo, stato, partito, ruolo)

    coppie = []
    righe = []
    for m in openpolis_client.membri("camera"):  # l'API restituisce entrambi i rami (DATA_NOTES)
        if not m.get("is_active"):
            continue
        if m.get("assembly", "").startswith("ASS-CAMERA"):
            ramo, chiave = "camera", (m.get("ocd_identifier") or "").rsplit("/p", 1)[-1]
        else:
            ramo, chiave = "senato", str(m.get("osr_identifier") or "").rstrip("/").rsplit("/", 1)[-1]
        if (ramo, chiave) not in nostri:
            righe.append((run_id, "openpolis_partiti", m.get("slug"), "warning",
                          f"{ramo}: in carica su Openpolis, senza adesione aperta nei dati ufficiali"))
            continue
        pid, gruppo, stato, partito, ruolo = nostri[(ramo, chiave)]
        gruppo_op = ((m.get("latest_group") or {}).get("group") or {}).get("acronym")
        coppie.append((ramo, gruppo_op, gruppo, pid, partito or stato))
        sostiene = m.get("supports_majority")
        nostro = {"maggioranza": True, "opposizione": False}.get(ruolo)
        if sostiene is not None and nostro is not None and sostiene != nostro:
            righe.append((run_id, "openpolis_partiti", pid, "warning",
                          f"{ramo}: supports_majority={sostiene} su Openpolis, partito {partito} {ruolo} da noi"))
        elif (sostiene is None) != (nostro is None):
            righe.append((run_id, "openpolis_partiti", pid, "info",
                          f"{ramo}: supports_majority={sostiene} su Openpolis, da noi {partito or stato} "
                          f"{ruolo or 'dato non disponibile'}"))

    frequenze = collections.Counter((r, op, g) for r, op, g, _, _ in coppie)
    modale = {}
    for (r, op, g), n in frequenze.most_common():
        modale.setdefault((r, op), g)
    for r, op, g, pid, partito in coppie:
        if modale[(r, op)] != g:
            righe.append((run_id, "openpolis_partiti", pid, "warning",
                          f"{r}: gruppo Openpolis {op} (corrisponde a {modale[(r, op)]}), nostro {g} (partito {partito})"))
    if righe:
        con.executemany("INSERT INTO controllo_qualita VALUES (?, ?, ?, ?, ?)", righe)


def controllo_atti(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """T2.1: nessun atto senza `fonte_uri` (bloccante); collegamenti votazione -> atto verso righe che non
    esistono (bloccante: `votazione_atto` non ha FK, vedi schema)."""
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        SELECT ?, 'atto_senza_fonte_uri', id, 'bloccante', 'atto senza fonte_uri'
        FROM atto WHERE fonte_uri IS NULL OR trim(fonte_uri) = ''
        UNION ALL
        SELECT ?, 'votazione_atto_orfani', l.votazione_id || ' -> ' || l.atto_uri, 'bloccante',
               CASE WHEN v.id IS NULL THEN 'votazione inesistente' ELSE 'atto inesistente: ' || l.atto_id END
        FROM votazione_atto l LEFT JOIN votazione v ON v.id = l.votazione_id LEFT JOIN atto a ON a.id = l.atto_id
        WHERE v.id IS NULL OR (l.atto_id IS NOT NULL AND a.id IS NULL)
        """,
        [run_id, run_id],
    )


def finali_con_atto(con: duckdb.DuckDBPyConnection) -> list[tuple[str, str, int, int, int]]:
    """(ramo, definizione di votazione finale, votazioni finali, collegate a un atto dal riferimento ufficiale,
    collegate contando anche i collegamenti incerti dal numero nell'oggetto).

    Camera: due definizioni finché T2.2 non decide (dc:type "Finale atto Camera" e flag ocd:votazioneFinale).
    Senato: provvisoria, oggetto con "votazione finale" (il tipo del Senato si classifica in T2.2).
    """
    return con.execute(
        """
        WITH f AS (
            SELECT id, 'camera' AS ramo, 'dc:type Finale atto Camera' AS definizione FROM votazione
             WHERE ramo = 'camera' AND tipo_fonte = 'Finale atto Camera'
            UNION ALL SELECT id, 'camera', 'flag ocd:votazioneFinale' FROM votazione WHERE ramo = 'camera' AND finale_fonte
            UNION ALL SELECT id, 'senato', 'oggetto "votazione finale" (provvisoria)' FROM votazione
             WHERE ramo = 'senato' AND oggetto ILIKE '%votazione finale%')
        SELECT ramo, definizione, count(*),
               count(*) FILTER (WHERE EXISTS (SELECT 1 FROM votazione_atto l WHERE l.votazione_id = f.id
                                              AND l.atto_id IS NOT NULL AND l.metodo = 'fonte')),
               count(*) FILTER (WHERE EXISTS (SELECT 1 FROM votazione_atto l WHERE l.votazione_id = f.id AND l.atto_id IS NOT NULL))
        FROM f GROUP BY ALL ORDER BY ALL
        """).fetchall()


def controllo_finali_con_atto(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Copertura delle votazioni finali collegate a un atto sotto config.SOGLIA_FINALI_CON_ATTO: warning. Contano
    anche i collegamenti dal numero nell'oggetto (D-57 b); nel dettaglio la copertura con i soli riferimenti della fonte."""
    if not con.execute("SELECT count(*) FROM atto").fetchone()[0]:
        return  # atti non ancora caricati
    righe = [(run_id, "finali_con_atto", f"{ramo}: {defin}", "warning",
              f"{tot} su {n} votazioni finali collegate a un atto ({100 * tot / n:.1f}%), di cui dal riferimento "
              f"della fonte {coll} ({100 * coll / n:.1f}%); soglia {100 * config.SOGLIA_FINALI_CON_ATTO:.0f}%")
             for ramo, defin, n, coll, tot in finali_con_atto(con) if n and tot / n < config.SOGLIA_FINALI_CON_ATTO]
    if righe:
        con.executemany("INSERT INTO controllo_qualita VALUES (?, ?, ?, ?, ?)", righe)


def controllo_fiducie_sfiducie(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """T2.2: fiducie e sfiducie riconosciute su tutto l'universo caricato (bloccante). Una votazione con
    ocd:richiestaFiducia (Camera) o con 'fiducia' nell'oggetto (Senato) deve avere tipo 'fiducia' o 'sfiducia';
    con 'sfiducia' nell'oggetto o la mozione dell'art. 115, comma 3, del Regolamento della Camera, 'sfiducia'.
    Si applica solo dopo lo step `tipi` (classificazione_votazione non vuota)."""
    if not con.execute("SELECT count(*) FROM classificazione_votazione").fetchone()[0]:
        return
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        SELECT ?, 'tipo_fiducia_sfiducia', id, 'bloccante', format('tipo {} per: {}', tipo, left(oggetto, 120))
        FROM votazione
        WHERE (((ramo = 'camera' AND fiducia_fonte) OR (ramo = 'senato' AND regexp_matches(lower(oggetto), '\bs?fiducia\b')))
               AND tipo NOT IN ('fiducia', 'sfiducia'))
           OR ((regexp_matches(lower(oggetto), '\bsfiducia\b')
                OR (ramo = 'camera' AND tipo_fonte = 'Mozione' AND fiducia_fonte
                    AND lower(oggetto) LIKE '%articolo 115, comma 3, del regolamento%'))
               AND tipo <> 'sfiducia')
        """,
        [run_id],
    )


def controllo_votazioni_principali(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """T2.6 (D-39, D-65 b). Bloccanti: votazione principale senza `fonte_uri`; con tema NULL e `motivo_nullo` vuoto;
    `is_principale` diverso da `votazione_principale`; mozione di sfiducia senza provvedimento (D-56 c).
    Warning: tema NULL con un motivo (una riga per votazione, il motivo nel dettaglio); provvedimento non collegato
    (collegamento non certo); provvedimenti principali senza scheda (una riga: si mostra il titolo ufficiale).
    Si applica solo dopo lo step `principali` (votazione_principale non vuota)."""
    if not con.execute("SELECT count(*) FROM votazione_principale").fetchone()[0]:
        return
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        SELECT ?, 'principale_senza_fonte_uri', v.id, 'bloccante', 'votazione principale senza fonte_uri'
        FROM votazione_principale p JOIN votazione v ON v.id = p.votazione_id
        WHERE v.fonte_uri IS NULL OR trim(v.fonte_uri) = ''
        UNION ALL
        SELECT ?, 'principale_is_principale', v.id, 'bloccante', 'is_principale incoerente con votazione_principale'
        FROM votazione v LEFT JOIN votazione_principale p ON p.votazione_id = v.id
        WHERE v.is_principale <> (p.votazione_id IS NOT NULL)
        UNION ALL
        SELECT ?, 'principale_tema', p.votazione_id,
               CASE WHEN vt.motivo_nullo IS NULL OR trim(vt.motivo_nullo) = '' THEN 'bloccante' ELSE 'warning' END,
               CASE WHEN vt.motivo_nullo IS NULL OR trim(vt.motivo_nullo) = '' THEN 'votazione principale senza tema e senza motivo'
                    ELSE 'votazione principale senza tema: ' || vt.motivo_nullo END
        FROM votazione_principale p LEFT JOIN votazione_tema vt ON vt.votazione_id = p.votazione_id
        WHERE vt.tema_id IS NULL
        UNION ALL
        SELECT ?, 'principale_senza_provvedimento', p.votazione_id,
               CASE WHEN v.tipo = 'sfiducia' THEN 'bloccante' ELSE 'warning' END,
               format('{} senza provvedimento: {}', v.tipo, coalesce(p.motivo_non_collegato, 'motivo non indicato'))
        FROM votazione_principale p JOIN votazione v ON v.id = p.votazione_id
        WHERE p.provvedimento_id IS NULL
        UNION ALL
        SELECT ?, 'principale_senza_scheda', 'provvedimenti principali', 'warning',
               format('{} provvedimenti principali su {} senza scheda editoriale: si mostra il titolo ufficiale',
                      count(*) FILTER (WHERE s.provvedimento_id IS NULL), count(*))
        FROM (SELECT DISTINCT provvedimento_id FROM votazione_principale WHERE provvedimento_id IS NOT NULL) p
        LEFT JOIN scheda_editoriale s USING (provvedimento_id)
        HAVING count(*) FILTER (WHERE s.provvedimento_id IS NULL) > 0
        """,
        [run_id] * 5,
    )


def votazione_attuale_openpolis(con: duckdb.DuckDBPyConnection, nostro: str) -> str | None:
    """Id con cui è caricata oggi una votazione di config.ATTO_VOTAZIONI_OPENPOLIS (D-27, D-44, D-61).

    Se la fonte ufficiale la pubblica, `completezza` toglie il record Openpolis e restano i dati ufficiali: con lo
    stesso id (vs19_376_006 e _017, 16/11/2026) oppure con un id diverso (fiducia su C.705: `camera_2022_0029_150`
    dal 29/11/2026). Nel secondo caso è la votazione ufficiale dello stesso ramo e della stessa seduta collegata allo
    stesso atto, con lo stesso tipo se il nostro id lo dice (fiducia). None se non c'è o se ce n'è più di una."""
    if con.execute("SELECT 1 FROM votazione WHERE id = ?", [nostro]).fetchone():
        return nostro
    m = re.fullmatch(r"(camera|senato)_\d{4}_(\d{4})_.*", nostro)
    if not m:
        return None
    atto_id = config.ATTO_VOTAZIONI_OPENPOLIS[nostro][0]
    righe = con.execute(f"""
        SELECT DISTINCT v.id FROM votazione v JOIN seduta s ON s.id = v.seduta_id
        JOIN votazione_atto va ON va.votazione_id = v.id AND va.atto_id = ?
        WHERE v.ramo = ? AND s.numero = ? AND v.fonte_id = ? {"AND v.tipo = 'fiducia'" if "_fiducia_" in nostro else ""}""",
        [atto_id, m.group(1), int(m.group(2)), f"{m.group(1)}_sparql"]).fetchall()
    return righe[0][0] if len(righe) == 1 else None


def controllo_note_anomalie_votazioni(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Note approvate (note_anomalie.csv) su votazioni di config.ATTO_VOTAZIONI_OPENPOLIS che ora hanno i dati della
    fonte ufficiale, con lo stesso id o con un altro: la nota dice che i voti vengono da Openpolis. Warning, mai
    bloccante: la nota è un testo approvato e la decide la redazione (29/11/2026)."""
    righe = []
    for oggetto_id, esiste, fonte_id in con.execute("""
            SELECT n.oggetto_id, v.id IS NOT NULL, v.fonte_id FROM nota_anomalia n LEFT JOIN votazione v ON v.id = n.oggetto_id
            WHERE n.tipo_oggetto = 'votazione' AND n.stato = 'approvata' ORDER BY 1""").fetchall():
        if oggetto_id not in config.ATTO_VOTAZIONI_OPENPOLIS or fonte_id == "openpolis":
            continue
        if not esiste:
            attuale = votazione_attuale_openpolis(con, oggetto_id)
            if attuale is None:
                continue  # non caricata (D-28): nessuna conclusione
            dettaglio = f"votazione pubblicata dalla fonte ufficiale come {attuale}: la nota non è più collegata a una pagina"
        else:
            dettaglio = f"la votazione ora ha i dati della fonte ufficiale ({fonte_id}) ma la nota dice che i voti vengono da Openpolis"
        righe.append((run_id, "note_anomalie_votazioni", oggetto_id, "warning", f"{dettaglio}; rivedere note_anomalie.csv"))
    if righe:
        con.executemany("INSERT INTO controllo_qualita VALUES (?, ?, ?, ?, ?)", righe)


def controllo_totali_resoconto(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """D-27, D-44, D-61: per le votazioni di config.TOTALI_RESOCONTO i totali caricati sono quelli del resoconto
    ufficiale verificato dalla redazione, sì/no/astenuti coincidono con i voti individuali e, alla Camera, presenti = sì + no
    + astenuti e votanti = sì + no. Bloccante. Una votazione non caricata si salta (la segnala `votazioni_mancanti_fonte`, D-28)."""
    sql_totali = """SELECT presenti, votanti, favorevoli, contrari, astenuti, maggioranza,
                           (SELECT count(*) FILTER (WHERE espressione = 'favorevole') FROM voto WHERE votazione_id = ?),
                           (SELECT count(*) FILTER (WHERE espressione = 'contrario') FROM voto WHERE votazione_id = ?),
                           (SELECT count(*) FILTER (WHERE espressione = 'astenuto') FROM voto WHERE votazione_id = ?)
                    FROM votazione WHERE id = ?"""
    righe = []
    for vid, r in config.TOTALI_RESOCONTO.items():
        v = con.execute(sql_totali, [vid] * 4).fetchone()
        if v is None:
            # pubblicata dalla fonte ufficiale con un altro id (C.705, 29/11/2026): stesso confronto, solo warning,
            # perché i dati sono quelli della fonte ufficiale e una differenza va segnalata, non blocca la notte
            attuale = votazione_attuale_openpolis(con, vid)
            if attuale is None or attuale == vid:
                continue
            v = con.execute(sql_totali, [attuale] * 4).fetchone()
            errori = errori_totali_resoconto(r, v)
            if errori:
                righe.append((run_id, "totali_resoconto", attuale, "warning", f"pubblicata come {attuale} (prima {vid}): "
                              + "; ".join(errori) + f" (resoconto: {r['fonte_uri']})"))
            continue
        errori = errori_totali_resoconto(r, v)
        if errori:
            righe.append((run_id, "totali_resoconto", vid, "bloccante", "; ".join(errori) + f" (resoconto: {r['fonte_uri']})"))
    if righe:
        con.executemany("INSERT INTO controllo_qualita VALUES (?, ?, ?, ?, ?)", righe)


def errori_totali_resoconto(r: dict, v: tuple | None) -> list[str]:
    """Differenze tra i totali del resoconto `r` e la votazione `v` (presenti, votanti, F, C, A, maggioranza, F/C/A dai voti)."""
    if v is None:
        return ["votazione non caricata"]
    pres, vot, fav, con_, ast, magg, n_fav, n_con, n_ast = v
    errori = [f"{k} {x} invece di {r[k]}" for k, x in zip(
        ("presenti", "votanti", "favorevoli", "contrari", "astenuti", "maggioranza"), (pres, vot, fav, con_, ast, magg))
        if k in r and x != r[k]]
    if r.get("ramo", "camera") == "camera":  # al Senato votanti comprende gli astenuti e presenti chi presiede
        if None not in (pres, fav, con_, ast) and pres != fav + con_ + ast:
            errori.append(f"presenti {pres} diversi da sì + no + astenuti {fav + con_ + ast}")
        if None not in (vot, fav, con_) and vot != fav + con_:
            errori.append(f"votanti {vot} diversi da sì + no {fav + con_}")
    if (n_fav, n_con, n_ast) != (fav, con_, ast):
        errori.append(f"voti individuali {n_fav}/{n_con}/{n_ast} diversi dai totali {fav}/{con_}/{ast}")
    return errori


def controllo_partito_governo_fonte_uri(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Ogni riga di `partito_governo` ha `fonte_uri` (D-40 c, D-49 punto 7): la maggioranza di governo entra nel
    profilo per tema (`pct_con_maggioranza_governo`). Bloccante."""
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        SELECT ?, 'partito_governo_fonte_uri', partito_id || ' ' || governo_id || ' ' || data_inizio, 'bloccante',
               'riga di partiti_governo.csv senza fonte_uri'
        FROM partito_governo WHERE fonte_uri IS NULL OR trim(fonte_uri) = ''
        """,
        [run_id],
    )


# Invarianti delle tabelle derivate (T2.5): (nome, query che restituisce oggetto_id e dettaglio delle righe che le violano)
_INVARIANTI_METRICHE = {
    "percentuali_0_100": """
        SELECT 'statistiche_persona ' || persona_id || ' ' || ramo, 'percentuale fuori da 0-100'
        FROM statistiche_persona
        WHERE NOT (coalesce(pct_presenza, 0) BETWEEN 0 AND 100 AND coalesce(pct_presenza_missioni_assenze, 0) BETWEEN 0 AND 100
                   AND coalesce(pct_missioni, 0) BETWEEN 0 AND 100
                   AND coalesce(pct_allineamento_gruppo, 0) BETWEEN 0 AND 100)
        UNION ALL
        SELECT 'profilo_tema ' || soggetto_tipo || ' ' || soggetto_id || ' ' || ramo || ' ' || tema_id, 'percentuale fuori da 0-100'
        FROM profilo_tema
        WHERE NOT (pct_favorevole BETWEEN 0 AND 100 AND pct_contrario BETWEEN 0 AND 100 AND pct_astenuto BETWEEN 0 AND 100
                   AND pct_assente BETWEEN 0 AND 100 AND pct_non_votante BETWEEN 0 AND 100
                   AND coalesce(pct_diviso, 0) BETWEEN 0 AND 100 AND coalesce(pct_con_maggioranza_governo, 0) BETWEEN 0 AND 100)
        UNION ALL
        SELECT 'affinita ' || a_id || ' ' || b_id || ' ' || ramo, 'percentuale fuori da 0-100'
        FROM affinita WHERE NOT pct_concordanza BETWEEN 0 AND 100""",
    "somma_quote_100": """
        SELECT 'profilo_tema ' || soggetto_tipo || ' ' || soggetto_id || ' ' || ramo || ' ' || tema_id || ' ' || solo_principali,
               format('somma delle quote {}', round(pct_favorevole + pct_contrario + pct_astenuto + pct_assente
                                                    + pct_non_votante + coalesce(pct_diviso, 0), 3))
        FROM profilo_tema
        WHERE abs(pct_favorevole + pct_contrario + pct_astenuto + pct_assente + pct_non_votante + coalesce(pct_diviso, 0) - 100) > 0.1
        UNION ALL
        -- D-138 D: presenza su tutte le votazioni + assenze su tutte + missioni = 100
        SELECT 'statistiche_persona ' || persona_id || ' ' || ramo,
               format('presenza su tutte + assenze + missioni {}',
                      round(pct_presenza_missioni_assenze + 100.0 * n_assenze / n_votazioni + pct_missioni, 3))
        FROM statistiche_persona
        WHERE n_votazioni > 0
          AND abs(pct_presenza_missioni_assenze + 100.0 * n_assenze / n_votazioni + pct_missioni - 100) > 0.1""",
    "nessuna_riga_a_zero_votazioni": """
        SELECT 'profilo_tema ' || soggetto_tipo || ' ' || soggetto_id || ' ' || ramo || ' ' || tema_id, 'n_votazioni non positivo'
        FROM profilo_tema WHERE NOT coalesce(n_votazioni, 0) > 0
        UNION ALL
        SELECT 'affinita ' || a_id || ' ' || b_id || ' ' || ramo, 'n_votazioni non positivo'
        FROM affinita WHERE NOT coalesce(n_votazioni, 0) > 0
        UNION ALL
        SELECT 'profilo_tema ' || soggetto_tipo || ' ' || soggetto_id, 'pct_con_maggioranza_governo senza votazioni di confronto'
        FROM profilo_tema WHERE (pct_con_maggioranza_governo IS NULL) <> (coalesce(n_votazioni_maggioranza, 0) = 0)""",
    "affinita_simmetrica": """
        SELECT 'affinita ' || a.a_id || ' ' || a.b_id || ' ' || a.ramo || coalesce(' ' || a.tema_id, ''),
               'affinità diversa nell''ordine inverso o coppia inversa mancante'
        FROM affinita a LEFT JOIN affinita b
          ON (b.soggetto_tipo, b.a_id, b.b_id, b.ramo) = (a.soggetto_tipo, a.b_id, a.a_id, a.ramo)
         AND b.tema_id IS NOT DISTINCT FROM a.tema_id
        WHERE b.a_id IS NULL OR (a.n_votazioni, a.pct_concordanza) <> (b.n_votazioni, b.pct_concordanza)""",
    "affinita_con_se_stesso_100": """
        SELECT 'affinita ' || a_id || ' ' || ramo || coalesce(' ' || tema_id, ''), format('affinità con sé stesso {}', pct_concordanza)
        FROM affinita WHERE a_id = b_id AND pct_concordanza <> 100""",
    "affinita_unica": """
        SELECT 'affinita ' || a_id || ' ' || b_id || ' ' || ramo || coalesce(' ' || tema_id, ''), format('{} righe', count(*))
        FROM affinita GROUP BY soggetto_tipo, a_id, b_id, ramo, tema_id HAVING count(*) > 1""",
}


def controllo_metriche_invarianti(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """Invarianti delle metriche (T2.5): percentuali tra 0 e 100, somma delle quote del profilo per tema = 100 ± 0,1,
    nessuna riga a zero votazioni, affinità simmetrica e con sé stesso = 100. Bloccante: una violazione è un errore di
    elaborazione."""
    for nome, query in _INVARIANTI_METRICHE.items():
        con.execute(
            f"""
            INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
            SELECT ?, 'metriche_invarianti', oggetto, 'bloccante', ? || ': ' || dettaglio
            FROM ({query}) t(oggetto, dettaglio)
            """,
            [run_id, nome],
        )


def presenze_senato_openpolis(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """Presenza (missioni escluse) di ogni senatore nei nostri dati e su Openpolis, con la stessa formula sui due lati:
    presenti / (votazioni − missioni); Openpolis da `memberships` (n_present, n_voting, n_mission). Solo verifica (D-05)."""
    import openpolis_client

    nostri = {r[0]: r[1:] for r in con.execute("""
        SELECT p.uri_senato, s.persona_id, s.pct_presenza, s.motivo_non_calcolato
        FROM statistiche_persona s JOIN persona p ON p.id = s.persona_id
        WHERE s.ramo = 'senato' AND p.uri_senato IS NOT NULL""").fetchall()}
    out = []
    for m in openpolis_client.membri("senato"):
        uri = m.get("osr_identifier")
        if uri not in nostri:
            continue
        pid, noi, motivo = nostri[uri]
        n_voting, n_present, n_mission = m.get("n_voting"), m.get("n_present"), m.get("n_mission")
        loro = (100 * n_present / (n_voting - n_mission)
                if None not in (n_voting, n_present, n_mission) and n_voting - n_mission > 0 else None)
        out.append({"persona_id": pid, "slug_openpolis": m.get("slug"), "pct_presenza": noi,
                    "pct_presenza_openpolis": loro, "motivo_non_calcolato": motivo,
                    "differenza": None if noi is None or loro is None else noi - loro})
    return out


def controllo_openpolis_presenze_senato(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """D-05, doc 04 "Verifica esterna": presenza di tutti i senatori confrontata con Openpolis; warning sopra
    config.OPENPOLIS_SOGLIA_WARNING punti. Le assenze al Senato le ricaviamo noi (in carica e senza espressione)."""
    righe = []
    for r in presenze_senato_openpolis(con):
        if r["differenza"] is None:
            righe.append((run_id, "openpolis_presenze_senato", r["persona_id"], "info",
                          f"presenza non confrontabile: nostra {r['pct_presenza']}, Openpolis {r['pct_presenza_openpolis']}"
                          + (f" ({r['motivo_non_calcolato']})" if r["motivo_non_calcolato"] else "")))
        elif abs(r["differenza"]) > config.OPENPOLIS_SOGLIA_WARNING:
            righe.append((run_id, "openpolis_presenze_senato", r["persona_id"], "warning",
                          f"presenza {r['pct_presenza']:.2f}% nei nostri dati, {r['pct_presenza_openpolis']:.2f}% su "
                          f"Openpolis (scarto {r['differenza']:+.2f} punti)"))
    if righe:
        con.executemany("INSERT INTO controllo_qualita VALUES (?, ?, ?, ?, ?)", righe)


def controllo_duplicati(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """T5.1: nessun duplicato (bloccante). Persone con stessi nome, cognome e data di nascita sotto due id; votazioni con
    stessi ramo, seduta e numero; atti con stessi ramo, tipo e numero. Gli id sono chiavi primarie: qui si cercano gli
    stessi oggetti caricati due volte con id diversi."""
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        SELECT ?, 'duplicati', string_agg(id, ', ' ORDER BY id), 'bloccante',
               format('persona: {} id per {} {} nato/a il {}', count(*), any_value(nome), any_value(cognome), data_nascita)
        FROM persona WHERE data_nascita IS NOT NULL
        GROUP BY lower(nome), lower(cognome), data_nascita HAVING count(*) > 1
        UNION ALL
        SELECT ?, 'duplicati', string_agg(id, ', ' ORDER BY id), 'bloccante',
               format('votazione: {} id per {} seduta {} numero {}', count(*), ramo, seduta_id, numero)
        FROM votazione WHERE seduta_id IS NOT NULL AND numero IS NOT NULL
        GROUP BY ramo, seduta_id, numero HAVING count(*) > 1
        UNION ALL
        SELECT ?, 'duplicati', string_agg(id, ', ' ORDER BY id), 'bloccante',
               format('atto: {} id per {} {} numero {}', count(*), ramo, tipo, numero)
        FROM atto WHERE numero IS NOT NULL
        GROUP BY ramo, tipo, numero HAVING count(*) > 1
        """,
        [run_id, run_id, run_id],
    )


def controllo_atti_zero(con: duckdb.DuckDBPyConnection, run_id: str) -> None:
    """S5-01 (punto 3 del prompt, 10/11/2026): prima di pubblicare 0 progetti di legge presentati (primo firmatario e
    cofirmatario, firme valide di D-124 e D-125) si controlla che lo 0 abbia un riscontro nei dati: un incarico di governo
    o una presidenza dell'Assemblea durante il mandato. Negli altri casi: warning da rivedere (non bloccante). Il dettaglio
    riporta solo fatti dei dati, nessun motivo. Senza firme caricate (atti non ancora estratti) il controllo non parte."""
    if not con.execute("SELECT count(*) FROM firma_atto").fetchone()[0]:
        return
    con.execute(
        """
        INSERT INTO controllo_qualita (run_id, controllo, oggetto_id, gravita, dettaglio)
        WITH valide AS (""" + SQL_FIRME_VALIDE_PERSONE + """),
        zero AS (
            SELECT m.persona_id, m.ramo, min(m.data_inizio) AS dal FROM mandato m
            WHERE m.persona_id NOT IN (SELECT persona_id FROM valide)
            GROUP BY ALL
        ),
        riscontro AS (
            SELECT z.persona_id, z.ramo,
                   EXISTS (SELECT 1 FROM incarico i JOIN mandato m ON m.persona_id = i.persona_id AND m.ramo = z.ramo
                           WHERE i.persona_id = z.persona_id AND i.tipo = 'governo'
                             AND coalesce(i.data_inizio, DATE '1900-01-01') <= coalesce(m.data_fine, DATE '9999-12-31')
                             AND coalesce(i.data_fine, DATE '9999-12-31') >= m.data_inizio) AS governo,
                   EXISTS (SELECT 1 FROM presidenza_assemblea p WHERE p.persona_id = z.persona_id AND p.ramo = z.ramo) AS presidenza
            FROM zero z
        )
        SELECT ?, 'atti_zero', z.persona_id, CASE WHEN r.governo OR r.presidenza THEN 'info' ELSE 'warning' END,
               format('{}: 0 progetti di legge presentati (firme valide); mandato dal {}; incarico di governo nel '
                      'mandato: {}; presidenza dell''Assemblea: {}', z.ramo, z.dal, CASE WHEN r.governo THEN 'sì' ELSE 'no' END,
                      CASE WHEN r.presidenza THEN 'sì' ELSE 'no' END)
        FROM zero z JOIN riscontro r USING (persona_id, ramo)
        """,
        [run_id],
    )


def _ha_voti_camera(con: duckdb.DuckDBPyConnection) -> bool:
    return bool(con.execute("SELECT count(*) FROM votazione WHERE ramo = 'camera' AND fonte_id = 'camera_sparql'").fetchone()[0])


CONTROLLI: dict[str, Callable[[duckdb.DuckDBPyConnection, str], None]] = {
    "totali_votazione": controllo_totali_votazione,
    "votazioni_mancanti_fonte": controllo_votazioni_mancanti_fonte,
    "adesioni_buchi": controllo_adesioni_buchi,
    "voti_senza_gruppo": controllo_voti_senza_gruppo,
    "votazioni_fonte_uri": controllo_votazioni_fonte_uri,
    "voto_non_attribuito": controllo_voto_non_attribuito,
    "gruppo_voto_adesioni": controllo_gruppo_voto_adesioni,
    "membri_votazione": controllo_membri_votazione,
    "voti_senza_partito": controllo_voti_senza_partito,
    "mappe_partito_sovrapposte": controllo_mappe_partito_sovrapposte,
    "atti": controllo_atti,
    "finali_con_atto": controllo_finali_con_atto,
    "fiducie_sfiducie": controllo_fiducie_sfiducie,
    "votazioni_principali": controllo_votazioni_principali,
    "totali_resoconto": controllo_totali_resoconto,
    "note_anomalie_votazioni": controllo_note_anomalie_votazioni,
    "partito_governo_fonte_uri": controllo_partito_governo_fonte_uri,
    "metriche_invarianti": controllo_metriche_invarianti,
    "duplicati": controllo_duplicati,
    "atti_zero": controllo_atti_zero,
}

# Confronti con Openpolis (D-05): solo se ci sono votazioni Camera caricate; possono usare la rete.
CONTROLLI_OPENPOLIS: dict[str, Callable[[duckdb.DuckDBPyConnection, str], None]] = {
    "openpolis_totali": controllo_openpolis_totali,
    "openpolis_missioni": controllo_openpolis_missioni,
    "openpolis_partiti": controllo_openpolis_partiti,
    "openpolis_presenze_senato": controllo_openpolis_presenze_senato,
}


def esegui_controlli(con: duckdb.DuckDBPyConnection, run_id: str) -> dict[str, int]:
    """Esegue tutti i controlli; solleva ControlloBloccanteError se ci sono anomalie bloccanti."""
    con.execute("DELETE FROM controllo_qualita WHERE run_id = ?", [run_id])
    for nome, controllo in CONTROLLI.items():
        controllo(con, run_id)
    if _ha_voti_camera(con):
        for nome, controllo in CONTROLLI_OPENPOLIS.items():
            controllo(con, run_id)
    per_gravita = dict(
        con.execute(
            "SELECT gravita, count(*) FROM controllo_qualita WHERE run_id = ? GROUP BY gravita", [run_id]
        ).fetchall()
    )
    log.info("controlli %s: %s", run_id, per_gravita or "nessuna anomalia")
    if per_gravita.get("bloccante", 0):
        raise ControlloBloccanteError(
            f"{per_gravita['bloccante']} anomalie bloccanti (SELECT * FROM controllo_qualita WHERE run_id = '{run_id}')"
        )
    return per_gravita
