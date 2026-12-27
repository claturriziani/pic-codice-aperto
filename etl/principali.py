"""Votazioni principali (T2.6, D-39): regola dichiarativa, raggruppamento per provvedimento, elenco per la revisione.

Regola (D-39, in ciascuna Camera), dalla categoria calcolata in T2.2 (`classificazione_votazione.categoria_d39`):
- questioni di fiducia (comprese quelle su articoli o emendamenti) e mozioni di sfiducia (D-60);
- voti finali sulle leggi: votazione `finale` collegata a un progetto di legge (`votazione_atto`, collegamenti `fonte`
  e `numero_oggetto`, D-56, D-57), compresi conversioni dei decreti, ratifiche e riforme costituzionali;
- voti finali con un riferimento della fonte a un progetto di legge non caricato in `atto` (`atto_non_caricato`);
- voti finali sull'istituzione di commissioni d'inchiesta (Doc. XXII) e sulle modifiche al Regolamento (Doc. II),
  dal numero ufficiale del documento (`votazione_documento`), D-70.
Gli altri voti finali senza progetto di legge (Doc. VIII, Doc. XXIV, mozioni) restano fuori (D-68, D-70). Sezioni a
parte (`votazione.sezione`): mozioni e immunità parlamentari (Doc. IV), D-70.
Nessun file editoriale entra nel calcolo; le votazioni con voti Openpolis (D-27, D-44, D-61) seguono la stessa regola.

Provvedimento (D-39, D-56 punto 2): `atto.id_ddl_senato`, che il Senato assegna a tutte le letture dei due rami; così
fiducia e voto finale dello stesso atto e le letture nei due rami hanno lo stesso id. Una votazione che la fonte
collega a più atti (testo unificato) unisce i loro provvedimenti; l'id è il minore (D-68). Mozioni di sfiducia (e la
mozione di fiducia della Camera): provvedimento a sé dal riferimento della fonte (D-56, aggiunta c). Fiducia iniziale
al Governo senza atto né mozione nella fonte (Senato, 26/10/2022): provvedimento a sé con id dalla votazione (D-69).
Doc. II e Doc. XXII: provvedimento a sé con l'id del documento (D-70).
Le votazioni con voti Openpolis sono collegate in `votazione_atto` (metodo `decisione_documentata`, D-27, D-44, D-61).
Senza collegamento certo il provvedimento resta NULL con il motivo: niente collegamenti indovinati.
"""

from __future__ import annotations

import csv
import logging
import re
from collections import Counter, defaultdict

import duckdb

import config

log = logging.getLogger("principali")

CATEGORIE_PRINCIPALI = ("fiducia", "sfiducia", "finale_legge", "finale_conversione", "finale_ratifica",
                        "finale_costituzionale")

# Regola D-39 in SQL: una riga per votazione principale (usata anche dallo step `temi` per provvedimento_tema.principale).
# D-70: anche i voti finali sull'istituzione di commissioni d'inchiesta (Doc. XXII) e sulle modifiche al Regolamento
# (Doc. II), riconosciuti dal numero ufficiale del documento (`votazione_documento`: osr:Documento del Senato, numero
# nell'oggetto della Camera); un solo documento per votazione. Doc. VIII, Doc. XXIV e mozioni restano fuori.
DOCUMENTI_PRINCIPALI = ("II", "XXII")
SQL_REGOLA = f"""
    WITH legge AS (
        SELECT DISTINCT votazione_id FROM votazione_atto
        WHERE motivo_non_collegato = 'atto_non_caricato' OR metodo = 'numero_oggetto'),
    doc AS (
        SELECT votazione_id, min(numero_romano) AS numero_romano, count(DISTINCT documento_id) AS n
        FROM votazione_documento WHERE numero_romano IN ({", ".join(f"'{d}'" for d in DOCUMENTI_PRINCIPALI)})
        GROUP BY 1)
    SELECT cv.votazione_id,
           CASE WHEN cv.categoria_d39 = 'finale_senza_atto' AND l.votazione_id IS NULL
                THEN 'finale_doc_' || lower(d.numero_romano) ELSE cv.categoria_d39 END AS categoria
    FROM classificazione_votazione cv
    LEFT JOIN legge l ON l.votazione_id = cv.votazione_id
    LEFT JOIN doc d ON d.votazione_id = cv.votazione_id
    WHERE cv.categoria_d39 IN ({", ".join(f"'{c}'" for c in CATEGORIE_PRINCIPALI)})
       OR (cv.categoria_d39 = 'finale_senza_atto' AND (l.votazione_id IS NOT NULL OR d.n = 1))"""

# Sezioni a parte (D-70), fuori dalle principali e dai profili per tema; restano nelle metriche generali.
# immunita: documento ufficiale Doc. IV (IV, IV-bis, IV-ter, IV-quater; osr:Documento o numero nell'oggetto della Camera).
# mozione: Camera dc:type "Mozione", riferimento a una mozione (ocd:rif_aic aic1_…) o voto finale su "Mozione n. 1-…";
# Senato oggetto che inizia con "Mozione" (tipo mozione o voto finale; non gli ordini del giorno sulle mozioni).
SQL_SEZIONE = r"""
    CASE WHEN v.is_principale THEN NULL
         WHEN EXISTS (SELECT 1 FROM votazione_documento d WHERE d.votazione_id = v.id
                      AND regexp_matches(d.numero_romano, '^IV(-|$)')) THEN 'immunita'
         WHEN v.ramo = 'camera' AND (v.tipo_fonte = 'Mozione'
                                     OR list_has_any(list_transform(coalesce(v.atti_fonte, []),
                                                                    u -> regexp_matches(u, '/aic\.rdf/aic1_')), [TRUE])
                                     OR (v.tipo = 'finale' AND regexp_matches(v.oggetto, '(?i)mozione n\. ?1-'))) THEN 'mozione'
         WHEN v.ramo = 'senato' AND v.tipo IN ('mozione', 'finale') AND regexp_matches(v.oggetto, '(?i)^\s*mozion') THEN 'mozione'
    END"""

AIC_CAMERA = re.compile(r"/aic\.rdf/aic(\d+)_(\d+)_\d+$")
MOZIONE_SENATO = re.compile(r"\bmozione\s+n\.\s*(\d+)\b", re.IGNORECASE)
# solo per il conteggio a parte del riepilogo (prompt S2-05): parole del titolo ufficiale, nessuna esclusione
GIORNATE = re.compile(r"giornata nazionale|giornata (?:della|del|dei|delle|per) |celebrazion|anniversari", re.IGNORECASE)


def id_mozione(ramo: str, atto_uris: list[str], oggetto: str | None) -> str | None:
    """Provvedimento di una mozione (D-56 c) dal riferimento della fonte: Camera URI `aic1_00249_19` ->
    `camera_mozione_1-00249`; Senato, che non collega la mozione, numero nell'oggetto ufficiale ("Mozione n.62")
    -> `senato_mozione_62`. None se la fonte non dà un solo riferimento."""
    if ramo == "camera":
        ids = {f"camera_mozione_{m.group(1)}-{m.group(2)}" for u in atto_uris if (m := AIC_CAMERA.search(u))}
    else:
        ids = {f"senato_mozione_{int(n)}" for n in MOZIONE_SENATO.findall(oggetto or "")}
    return ids.pop() if len(ids) == 1 else None


def _chiave_ordine(p: str) -> tuple:
    return (0, int(p), p) if p.isdigit() else (1, 0, p)


def raggruppa(voti: list[dict]) -> dict[str, dict]:
    """Provvedimento di ogni votazione principale. `voti`: dicts con votazione_id, ramo, tipo, oggetto, provvedimenti
    (id_ddl_senato degli atti collegati), metodi (di quei collegamenti), atto_uris, motivi (motivo_non_collegato).

    Restituisce votazione_id -> {provvedimento_id, metodo_collegamento, motivo_non_collegato}. Provvedimenti citati
    insieme dalla stessa votazione si uniscono (union-find); l'id è il minore."""
    padre: dict[str, str] = {}

    def trova(x: str) -> str:
        padre.setdefault(x, x)
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    def unisci(a: str, b: str) -> None:
        ra, rb = trova(a), trova(b)
        if ra != rb:
            ra, rb = sorted((ra, rb), key=_chiave_ordine)
            padre[rb] = ra

    chiavi, out = {}, {}
    for v in voti:
        provs, metodo, motivo = sorted(set(v["provvedimenti"])), None, None
        if provs:
            metodo = "+".join(sorted(set(v["metodi"])))
        elif len(v.get("documenti", [])) == 1:
            # D-70: Doc. II o Doc. XXII, provvedimento a sé con l'id del documento
            provs, metodo = list(v["documenti"]), "documento_" + v["metodo_documento"]
        elif v["tipo"] in ("sfiducia", "fiducia") and (m := id_mozione(v["ramo"], v["atto_uris"], v["oggetto"])):
            provs, metodo = [m], "riferimento_mozione"
        elif v["tipo"] == "fiducia" and v.get("oggetto_fiducia") == "governo" and not v["atto_uris"]:
            # D-69: fiducia iniziale al Governo senza atto né mozione nella fonte (Senato, 26/10/2022): provvedimento a sé
            provs, metodo = [f"fiducia_{v['votazione_id']}"], "votazione_fiducia_governo"
        else:
            motivo = (sorted(set(v["motivi"]))[0] if v["motivi"] else "nessun_riferimento_all_atto")
        for p in provs:
            trova(p)
        for p in provs[1:]:
            unisci(provs[0], p)
        chiavi[v["votazione_id"]] = provs
        out[v["votazione_id"]] = {"metodo_collegamento": metodo, "motivo_non_collegato": motivo}
    for vid, provs in chiavi.items():
        out[vid]["provvedimento_id"] = trova(provs[0]) if provs else None
    return out


def _voti(con: duckdb.DuckDBPyConnection) -> list[dict]:
    righe = con.execute(f"""
        WITH r AS ({SQL_REGOLA})
        SELECT v.id, v.ramo, v.tipo, v.oggetto, r.categoria, any_value(cv.oggetto_fiducia),
               list(a.id_ddl_senato) FILTER (WHERE a.id_ddl_senato IS NOT NULL),
               list(va.metodo) FILTER (WHERE a.id_ddl_senato IS NOT NULL),
               list(va.atto_uri) FILTER (WHERE va.atto_uri IS NOT NULL),
               list(va.motivo_non_collegato) FILTER (WHERE va.motivo_non_collegato IS NOT NULL),
               (SELECT list(DISTINCT d.documento_id) FROM votazione_documento d WHERE d.votazione_id = v.id
                AND list_contains(?, d.numero_romano)),
               (SELECT any_value(d.metodo) FROM votazione_documento d WHERE d.votazione_id = v.id
                AND list_contains(?, d.numero_romano))
        FROM r JOIN votazione v ON v.id = r.votazione_id
        JOIN classificazione_votazione cv ON cv.votazione_id = v.id
        LEFT JOIN votazione_atto va ON va.votazione_id = v.id LEFT JOIN atto a ON a.id = va.atto_id
        GROUP BY v.id, v.ramo, v.tipo, v.oggetto, r.categoria ORDER BY v.id""",
                        [list(DOCUMENTI_PRINCIPALI)] * 2).fetchall()
    return [{"votazione_id": r[0], "ramo": r[1], "tipo": r[2], "oggetto": r[3], "categoria": r[4], "oggetto_fiducia": r[5],
             "provvedimenti": r[6] or [], "metodi": r[7] or [], "atto_uris": r[8] or [], "motivi": r[9] or [],
             "documenti": r[10] or [], "metodo_documento": r[11]}
            for r in righe]


# Problemi di dato su una votazione principale (prompt S2-05, D-23): votazione assente dalla fonte ufficiale (voti
# Openpolis, D-27/D-44/D-61) o totali ufficiali diversi dai voti individuali / non disponibili.
SQL_PROBLEMI = """
    WITH nostri AS (
        SELECT votazione_id, count(*) FILTER (WHERE espressione = 'favorevole') fav,
               count(*) FILTER (WHERE espressione = 'contrario') con, count(*) FILTER (WHERE espressione = 'astenuto') ast
        FROM voto WHERE votazione_id IN (SELECT votazione_id FROM votazione_principale) GROUP BY 1)
    SELECT p.votazione_id,
           concat_ws('; ',
               CASE WHEN m.votazione_id IS NOT NULL THEN 'votazione_mancante_fonte' ||
                    CASE WHEN v.fonte_id = 'openpolis' THEN ': voti Openpolis (D-27, D-44, D-61)' ELSE '' END END,
               CASE WHEN v.modalita IN ('nominale', 'appello') AND (v.favorevoli IS NULL OR v.contrari IS NULL OR v.astenuti IS NULL)
                    THEN 'totali_non_disponibili' END,
               CASE WHEN v.modalita IN ('nominale', 'appello') AND (v.favorevoli, v.contrari, v.astenuti)
                         <> (coalesce(n.fav, 0), coalesce(n.con, 0), coalesce(n.ast, 0))
                    THEN 'totali_diversi_dai_voti_individuali' ||
                         CASE WHEN na.stato = 'approvata' THEN ' (nota approvata)' ELSE ' (nessuna nota approvata)' END END)
    FROM votazione_principale p JOIN votazione v ON v.id = p.votazione_id
    LEFT JOIN nostri n ON n.votazione_id = v.id
    LEFT JOIN votazione_mancante_fonte m ON m.votazione_id = v.id
    LEFT JOIN nota_anomalia na ON na.tipo_oggetto = 'votazione' AND na.oggetto_id = v.id"""


def _scrivi(con: duckdb.DuckDBPyConnection, voti: list[dict], gruppi: dict[str, dict]) -> None:
    righe = [(v["votazione_id"], v["categoria"], gruppi[v["votazione_id"]]["provvedimento_id"],
              gruppi[v["votazione_id"]]["metodo_collegamento"], gruppi[v["votazione_id"]]["motivo_non_collegato"])
             for v in voti]
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute("DELETE FROM votazione_principale")
        con.executemany("""INSERT INTO votazione_principale (votazione_id, categoria, provvedimento_id,
                           metodo_collegamento, motivo_non_collegato) VALUES (?, ?, ?, ?, ?)""", righe)
        for vid, problema in con.execute(SQL_PROBLEMI).fetchall():
            if problema:
                con.execute("UPDATE votazione_principale SET problema_dati = ? WHERE votazione_id = ?", [problema, vid])
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    # `is_principale` non è una colonna indicizzata: l'UPDATE è permesso anche se `voto` referenzia `votazione`
    con.execute("""UPDATE votazione SET is_principale = (id IN (SELECT votazione_id FROM votazione_principale))
                   WHERE is_principale <> (id IN (SELECT votazione_id FROM votazione_principale))""")
    con.execute(f"""UPDATE votazione v SET sezione = {SQL_SEZIONE}
                    WHERE v.sezione IS DISTINCT FROM ({SQL_SEZIONE})""")
    # provvedimento_tema.principale (step temi): provvedimenti (id_ddl_senato) citati da una votazione principale
    citati = sorted({p for v in voti for p in v["provvedimenti"] + v["documenti"]})
    con.execute("UPDATE provvedimento_tema SET principale = list_contains(?, provvedimento_id)", [citati])


COLONNE_CSV = ["votazione_id", "data", "ramo", "tipo", "categoria", "sottotipo", "oggetto_fiducia", "atto",
               "metodo_collegamento", "provvedimento_id", "motivo_non_collegato", "tema_id", "motivo_nullo", "esito",
               "fonte_id", "problema_dati", "link_fonte"]


def righe_elenco(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """Una riga per votazione principale, in ordine di data (elenco di data/processed/qa/votazioni_principali.csv)."""
    r = con.execute("""
        SELECT p.votazione_id, v.data, v.ramo, v.tipo, p.categoria, cv.sottotipo, cv.oggetto_fiducia,
               (SELECT string_agg(DISTINCT coalesce(va.atto_id, va.atto_uri), ' | ') FROM votazione_atto va
                WHERE va.votazione_id = p.votazione_id),
               p.metodo_collegamento, p.provvedimento_id, p.motivo_non_collegato, vt.tema_id,
               CASE WHEN vt.tema_id IS NULL THEN coalesce(vt.motivo_nullo, '') END, v.esito, v.fonte_id, p.problema_dati,
               v.fonte_uri
        FROM votazione_principale p JOIN votazione v ON v.id = p.votazione_id
        LEFT JOIN classificazione_votazione cv ON cv.votazione_id = p.votazione_id
        LEFT JOIN votazione_tema vt ON vt.votazione_id = p.votazione_id
        ORDER BY v.data, v.ramo, v.numero, p.votazione_id""").fetchall()
    return [dict(zip(COLONNE_CSV, x)) for x in r]


def scrivi_elenco(righe: list[dict]) -> None:
    path = config.VOTAZIONI_PRINCIPALI_CSV
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLONNE_CSV)
        w.writeheader()
        for r in righe:
            w.writerow({k: ("" if r[k] is None else r[k]) for k in COLONNE_CSV})


def riepilogo(con: duckdb.DuckDBPyConnection, righe: list[dict]) -> dict:
    """Conteggi del riepilogo (prompt S2-05)."""
    per_ramo_tipo = Counter((r["ramo"], r["tipo"]) for r in righe)
    per_categoria = Counter((r["ramo"], r["categoria"]) for r in righe)
    provv = {r["provvedimento_id"] for r in righe if r["provvedimento_id"]}
    # tema del provvedimento: temi primari delle sue votazioni principali (D-65)
    temi_prov = defaultdict(set)
    for r in righe:
        if r["provvedimento_id"] and r["tema_id"]:
            temi_prov[r["provvedimento_id"]].add(r["tema_id"])
    per_tema = Counter(t for ts in temi_prov.values() for t in ts)
    temi = [t for t, in con.execute("SELECT id FROM tema ORDER BY ordine, id").fetchall()]
    prov_senza_tema = sorted(p for p in provv if p not in temi_prov)
    motivi_nulli = Counter(r["motivo_nullo"] or "(vuoto)" for r in righe if not r["tema_id"])
    # ratifiche e giornate nazionali/celebrazioni, per provvedimento (titolo ufficiale dell'atto più recente)
    titoli = dict(con.execute("""
        SELECT id_ddl_senato, arg_max(titolo, coalesce(data_presentazione, DATE '1900-01-01')) FROM atto GROUP BY 1""").fetchall())
    ratifiche = {r["provvedimento_id"] for r in righe if r["categoria"] == "finale_ratifica" and r["provvedimento_id"]}
    giornate = {p for p in provv if GIORNATE.search(titoli.get(p) or "")}
    return {
        "votazioni": len(righe),
        "per_ramo": Counter(r["ramo"] for r in righe),
        "per_ramo_tipo": per_ramo_tipo,
        "per_categoria": per_categoria,
        "provvedimenti": len(provv),
        "per_tema": {t: per_tema.get(t, 0) for t in temi},
        "temi_sotto_soglia": [t for t in temi if per_tema.get(t, 0) < config.PRINCIPALI_SOGLIA_PROVVEDIMENTI_TEMA],
        "provvedimenti_senza_tema": len(prov_senza_tema),
        "votazioni_senza_tema_per_motivo": motivi_nulli,
        "senza_provvedimento": [r for r in righe if not r["provvedimento_id"]],
        "provvedimenti_navetta": sum(1 for p in provv if len({r["ramo"] for r in righe if r["provvedimento_id"] == p}) == 2),
        "ratifiche": len(ratifiche),
        "giornate_celebrazioni": sorted((p, titoli.get(p)) for p in giornate),
        "problema_dati": [r for r in righe if r["problema_dati"]],
        "metodo_numero_oggetto": sum(1 for r in righe if "numero_oggetto" in (r["metodo_collegamento"] or "")),
    }


def esegui(con: duckdb.DuckDBPyConnection) -> dict:
    """Step `principali`: dopo `tipi` e `temi`. Ricalcola da zero votazione_principale e votazione.is_principale e
    scrive data/processed/qa/votazioni_principali.csv."""
    if not con.execute("SELECT count(*) FROM classificazione_votazione").fetchone()[0]:
        raise RuntimeError("classificazione_votazione vuota: lanciare prima lo step tipi")
    voti = _voti(con)
    gruppi = raggruppa(voti)
    _scrivi(con, voti, gruppi)
    righe = righe_elenco(con)
    scrivi_elenco(righe)
    r = riepilogo(con, righe)
    log.info("principali: %d votazioni (%s), %d provvedimenti, %d senza provvedimento", r["votazioni"],
             dict(r["per_ramo"]), r["provvedimenti"], len(r["senza_provvedimento"]))
    return r
