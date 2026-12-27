"""Campione per il controllo manuale dei totali (S5-01, prepara T5.2).

Scrive `data/processed/qa/controllo_manuale_30.csv`: 30 votazioni nominali da fonte ufficiale (15 Camera, 15 Senato),
5 principali e 10 non principali per ramo, stratificate per anno e tipo. Per ogni votazione: i totali calcolati dai voti
individuali (come nel sito, D-23), quelli pubblicati dalla fonte, il link alla fonte ufficiale e una pagina leggibile
con i totali (`link_leggibile`, vedi `link_leggibili`). Le colonne «verificato_*»
restano vuote: le compila la redazione confrontando con la fonte.

Il campione è riproducibile (seme fisso in config.CONTROLLO_MANUALE_SEME): rilanciare sullo stesso DB dà lo stesso file.

Uso:
    uv run etl/controllo_manuale.py
"""

from __future__ import annotations

import csv
import random
from collections import defaultdict

import duckdb

import config
import db
import sparql_client

N_PER_RAMO = 15
N_PRINCIPALI_PER_RAMO = 5
COLONNE = ["id", "ramo", "data", "tipo", "principale", "oggetto", "favorevoli", "contrari", "astenuti",
           "favorevoli_fonte", "contrari_fonte", "astenuti_fonte", "link_fonte", "link_leggibile",
           "verificato_favorevoli", "verificato_contrari", "verificato_astenuti", "note"]


def _stratificato(righe: list[dict], n: int, rnd: random.Random) -> list[dict]:
    """n righe distribuite a rotazione sugli strati (anno, tipo), in ordine casuale dentro ogni strato."""
    strati: dict[tuple, list[dict]] = defaultdict(list)
    for r in righe:
        strati[(r["data"].year, r["tipo"])].append(r)
    for v in strati.values():
        rnd.shuffle(v)
    chiavi = sorted(strati)
    rnd.shuffle(chiavi)
    scelte: list[dict] = []
    while len(scelte) < n and any(strati.values()):
        for k in chiavi:
            if strati[k] and len(scelte) < n:
                scelte.append(strati[k].pop())
    return scelte


def campione(con: duckdb.DuckDBPyConnection, seme: int) -> list[dict]:
    rnd = random.Random(seme)
    righe = con.execute(
        """
        SELECT z.id, z.ramo, z.data, z.tipo, z.is_principale AS principale, z.oggetto,
               count(*) FILTER (WHERE v.espressione = 'favorevole') AS favorevoli,
               count(*) FILTER (WHERE v.espressione = 'contrario') AS contrari,
               count(*) FILTER (WHERE v.espressione = 'astenuto') AS astenuti,
               z.favorevoli AS favorevoli_fonte, z.contrari AS contrari_fonte, z.astenuti AS astenuti_fonte,
               z.fonte_uri AS link_fonte
        FROM votazione z JOIN voto v ON v.votazione_id = z.id
        WHERE z.modalita IN ('nominale', 'appello') AND z.fonte_id <> 'openpolis'
          AND z.tipo NOT IN ('verifica_numero_legale', 'controprova')
        GROUP BY ALL ORDER BY z.id
        """).fetchall()
    nomi = ["id", "ramo", "data", "tipo", "principale", "oggetto", "favorevoli", "contrari", "astenuti",
            "favorevoli_fonte", "contrari_fonte", "astenuti_fonte", "link_fonte"]
    tutte = [dict(zip(nomi, r)) for r in righe]
    out: list[dict] = []
    for ramo in ("camera", "senato"):
        del_ramo = [r for r in tutte if r["ramo"] == ramo]
        princ = _stratificato([r for r in del_ramo if r["principale"]], N_PRINCIPALI_PER_RAMO, rnd)
        altre = _stratificato([r for r in del_ramo if not r["principale"]], N_PER_RAMO - len(princ), rnd)
        out += sorted(princ + altre, key=lambda r: (r["data"], r["id"]))
    return out


def link_leggibili(righe: list[dict]) -> dict[str, str]:
    """URI della fonte -> pagina leggibile con i totali. Camera: la scheda della votazione che la fonte stessa indica
    in dc:relation (documenti.camera.it). Senato: la fonte non collega la votazione a una pagina di senato.it; si usa la
    pagina HTML di dati.senato.it (LodView), che mostra favorevoli, contrari e astenuti. Niente indirizzi dedotti."""
    out = {r["link_fonte"]: r["link_fonte"].replace("http://", "https://", 1) + ".html"
           for r in righe if r["ramo"] == "senato"}
    camera = [r["link_fonte"] for r in righe if r["ramo"] == "camera"]
    if camera:
        q = ("SELECT ?v ?rel WHERE { VALUES ?v { " + " ".join(f"<{u}>" for u in camera)
             + " } ?v <http://purl.org/dc/elements/1.1/relation> ?rel }")
        out.update({x["v"]: x["rel"] for x in sparql_client.query("camera", q)})
    return out


def main() -> None:
    con = db.connect(read_only=True)
    righe = campione(con, config.CONTROLLO_MANUALE_SEME)
    con.close()
    leggibili = link_leggibili(righe)
    for r in righe:
        r["link_leggibile"] = leggibili.get(r["link_fonte"])
    percorso = config.CONTROLLO_MANUALE_CSV
    percorso.parent.mkdir(parents=True, exist_ok=True)
    with percorso.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLONNE)
        w.writeheader()
        for r in righe:
            w.writerow({**r, "data": r["data"].isoformat(), "principale": "sì" if r["principale"] else "no"})
    print(f"{percorso}: {len(righe)} votazioni")


if __name__ == "__main__":
    main()
