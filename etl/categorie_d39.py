"""Categorie candidate per D-39 (richiesta della redazione dell'01/11/2026, dopo T2.6): solo conteggi, per decidere le categorie
prima di guardare i voti dei gruppi. Nessuna posizione di gruppo o di partito, nessun esito per gruppo.

Scrive data/processed/qa/categorie_d39_candidate.csv (una riga per categoria e ramo) e
data/processed/qa/categorie_d39_candidate_sedute.csv (risoluzioni distinte per seduta, categorie d ed e).
Il riconoscimento usa, nell'ordine: un campo ufficiale (collegamento in `votazione_atto`, metadati `osr:Documento` del
Senato), altrimenti il testo dell'oggetto ufficiale della votazione; la colonna `riconoscimento` dice quale.
Metadati del Senato: due query SPARQL leggere, con la cache del client (documenti e mozioni della XIX legislatura).
"""

from __future__ import annotations

import csv
import html
import logging
import re
from collections import defaultdict

import duckdb

import config
import sparql_client
from extract_votazioni import leggi_query

log = logging.getLogger("categorie_d39")

Q_MOZIONI_SENATO = """PREFIX osr: <http://dati.senato.it/osr/>
SELECT DISTINCT ?numero ?presentatore WHERE {
  ?s a osr:SindacatoIspettivo ; osr:tipo ?tipo ; osr:numero ?numero ; osr:legislatura ?leg .
  FILTER(str(?leg) = "19" && str(?tipo) = "Mozione")
  OPTIONAL { ?s osr:iniziativa ?i . ?i osr:presentatore ?presentatore } } LIMIT 9000"""

DOC = re.compile(r"\bdocc?\.?\s*([IVXLC]+)\b", re.IGNORECASE)
CONSIGLIO_UE = re.compile(r"consiglio\s+(?:europeo|eu|ue)\b|cons\.\s*europeo", re.IGNORECASE)
RIS_CAMERA = re.compile(r"\b6[-_](\d{5})\b")
RIS_SENATO = re.compile(r"(?:risoluzione|risoluz\.?|risol\.?|ris\.?)\s*n\.?\s*(\d+)", re.IGNORECASE)
MOZ_CAMERA = re.compile(r"/aic\.rdf/aic1_(\d+)_\d+$")
MOZ_SENATO = re.compile(r"mozion\w*\s+(?:n\.\s*)?(?:1-0*)?(\d+)", re.IGNORECASE)
PER_PARTI = re.compile(r"limitatamente|ad eccezione|capovers|premess|dispositiv|per parti|parte restante|lettera|punto",
                       re.IGNORECASE)

COLONNE = ["categoria", "descrizione", "ramo", "n_votazioni", "n_atti_o_documenti_distinti", "collegamento_votazione_atto",
           "riconoscimento", "riconoscibile_con_certezza", "esempio_1", "esempio_2", "esempio_3", "note"]


def _testo(o: str | None) -> str:
    return html.unescape(html.unescape(o or ""))


def _voti(con: duckdb.DuckDBPyConnection) -> list[dict]:
    righe = con.execute("""
        SELECT v.id, v.ramo, v.data, v.seduta_id, v.numero, v.tipo, v.modalita, v.finale_fonte, v.oggetto, v.fonte_uri,
               list(va.atto_uri) FILTER (WHERE va.atto_uri IS NOT NULL),
               list(va.atto_id) FILTER (WHERE va.atto_id IS NOT NULL),
               list(va.motivo_non_collegato) FILTER (WHERE va.motivo_non_collegato IS NOT NULL),
               EXISTS (SELECT 1 FROM voto x WHERE x.votazione_id = v.id
                       AND x.espressione IN ('favorevole', 'contrario', 'astenuto')) AS voti_nominali
        FROM votazione v LEFT JOIN votazione_atto va ON va.votazione_id = v.id
        GROUP BY ALL ORDER BY v.data, v.ramo, v.numero""").fetchall()
    cols = ["id", "ramo", "data", "seduta_id", "numero", "tipo", "modalita", "finale_fonte", "oggetto", "fonte_uri",
            "atto_uris", "atti", "motivi", "voti_nominali"]
    out = []
    for r in righe:
        d = dict(zip(cols, r))
        d["o"] = _testo(d["oggetto"])
        d["atto_uris"], d["atti"], d["motivi"] = d["atto_uris"] or [], d["atti"] or [], d["motivi"] or []
        out.append(d)
    return out


def documenti_senato() -> dict[str, dict]:
    return {r["d"]: r for r in sparql_client.query("senato", leggi_query("senato", "documenti.rq"))}


def mozioni_senato() -> dict[int, set[str]]:
    out = defaultdict(set)
    for r in sparql_client.query("senato", Q_MOZIONI_SENATO):
        m = re.match(r"1-0*(\d+)$", r["numero"])
        if m:
            out[int(m.group(1))].update({r["presentatore"]} if r.get("presentatore") else set())
    return out


def _esempi(voti: list[dict]) -> list[str]:
    return [f"{v['id']} ({v['data']}): {v['o'][:160]} | {v['fonte_uri']}" for v in voti[:3]] + [""] * (3 - min(3, len(voti)))


def _riga(cat: str, descr: str, ramo: str, voti: list[dict], n_distinti, collegamento: str, riconoscimento: str,
          certo: str, note: str = "") -> dict:
    e = _esempi(voti)
    return {"categoria": cat, "descrizione": descr, "ramo": ramo, "n_votazioni": len(voti),
            "n_atti_o_documenti_distinti": n_distinti, "collegamento_votazione_atto": collegamento,
            "riconoscimento": riconoscimento, "riconoscibile_con_certezza": certo, "esempio_1": e[0], "esempio_2": e[1],
            "esempio_3": e[2], "note": note}


def _doc_senato(v: dict, docs: dict[str, dict]) -> list[dict]:
    return [docs[u] for u in v["atto_uris"] if u in docs]


def calcola(con: duckdb.DuckDBPyConnection, docs: dict[str, dict], moz_senato: dict[int, set[str]]) -> tuple[list[dict], list[dict]]:
    voti = _voti(con)
    cam = [v for v in voti if v["ramo"] == "camera"]
    sen = [v for v in voti if v["ramo"] == "senato"]
    righe, sedute = [], []

    def doc_cam(v):
        return {m.upper() for m in DOC.findall(v["o"])}

    def doc_sen(v):
        return {d.get("numeroRomano") for d in _doc_senato(v, docs)}

    def legge(v):  # riferimento a un progetto di legge (regola di T2.6)
        return bool(v["atti"]) or "atto_non_caricato" in v["motivi"]

    # a) commissioni d'inchiesta della sola Camera (Doc. XXII), voti finali
    a = [v for v in cam if v["tipo"] == "finale" and "XXII" in doc_cam(v) and not legge(v)]
    righe.append(_riga("a", "Voti finali su istituzione di commissioni d'inchiesta della Camera (Doc. XXII)", "camera", a,
                       len(a), "no (nessun riferimento nella fonte)", "testo dell'oggetto (\"Doc. XXII\"); votazione "
                       "finale = flag ocd:votazioneFinale", "no: il numero del documento è solo nel testo dell'oggetto",
                       "un documento per votazione"))

    # b) Regolamento (Doc. II) e bilancio interno (Doc. VIII), voti finali
    for numero, descr in (("II", "modifiche al Regolamento (Doc. II)"), ("VIII", "bilancio interno (Doc. VIII)")):
        bc = [v for v in cam if v["tipo"] == "finale" and numero in doc_cam(v) and not legge(v)]
        righe.append(_riga("b", f"Voti finali su {descr}", "camera", bc, len(bc), "no (nessun riferimento nella fonte)",
                           f"testo dell'oggetto (\"Doc. {numero}\"); votazione finale = flag ocd:votazioneFinale",
                           "no: il numero del documento è solo nel testo dell'oggetto"))
        bs = [v for v in sen if v["tipo"] == "finale" and numero in doc_sen(v)]
        righe.append(_riga("b", f"Voti finali su {descr}", "senato", bs,
                           len({u for v in bs for u in v["atto_uris"]}), "sì (osr:Documento)",
                           "votazione_atto → osr:Documento con osr:numeroRomano; votazione finale = \"Votazione finale\" "
                           "nell'oggetto", "sì (documento dalla fonte)"))
        if numero == "VIII":
            altre = [v for v in sen if v["tipo"] != "finale"
                     and re.search(r"bilancio interno|rendiconto", v["o"], re.IGNORECASE)]
            righe.append(_riga("b", "Altre votazioni sul bilancio interno o sul rendiconto del Senato (non \"Votazione "
                                    "finale\")", "senato", altre, "", "no", "testo dell'oggetto", "no",
                               "il Senato non ha votazioni con oggetto \"Votazione finale\" su un Doc. VIII collegato"
                               if not bs else ""))

    # c) le 4 votazioni del Senato "Votazione finale" senza atto, collegate a un osr:Documento
    c = [v for v in sen if v["tipo"] == "finale" and not legge(v) and "documento_senato" in v["motivi"]]
    for v in c:
        d = _doc_senato(v, docs)
        descr = "; ".join(f"Doc. {x.get('numeroRomano')}, n. {x.get('numeroDoc')} ({x.get('tipoDoc')}): {x.get('titolo')}"
                          for x in d) or "documento non trovato nei metadati del Senato"
        righe.append(_riga("c", "Votazione del Senato \"Votazione finale\" senza progetto di legge", "senato", [v],
                           len(d), "sì (osr:Documento)", "votazione_atto → osr:Documento (osr:numeroRomano, osr:numeroDoc, "
                           "osr:tipoDoc, osr:titolo)", "sì" if d else "no", descr))

    # d) risoluzioni sui documenti di finanza pubblica e sulle relazioni per lo scostamento
    def finanza_senato(v):
        return any(x.get("numeroRomano") == "LVII" or re.search(r"scostamento", x.get("titolo") or "", re.I)
                   for x in _doc_senato(v, docs))

    d_cam = [v for v in cam if v["tipo"] == "risoluzione" and "LVII" in doc_cam(v)]
    d_sen_campo = [v for v in sen if v["tipo"] == "risoluzione" and finanza_senato(v)]
    d_sen_testo = [v for v in sen if v["tipo"] == "risoluzione" and not finanza_senato(v)
                   and ("LVII" in doc_cam(v) or re.search(r"scostamento|relazione al ?parlamento", v["o"], re.I))]
    righe.append(_riga("d", "Risoluzioni su DEF, NADEF, PSB, DFP e relazioni per lo scostamento", "camera", d_cam,
                       len({m for v in d_cam for m in RIS_CAMERA.findall(v["o"] + " ".join(v["atto_uris"]))}),
                       "solo verso la risoluzione (ocd:rif_aic), non verso il documento", "testo dell'oggetto (\"Doc. LVII\")",
                       "no: alla Camera l'oggetto delle risoluzioni di solito non nomina il documento; il titolo "
                       "dell'atto di indirizzo (SPARQL Camera) non è stato verificabile l'01/11/2026 (endpoint non "
                       "raggiungibile)", "conteggio parziale: solo le votazioni con \"Doc. LVII\" nell'oggetto"))
    righe.append(_riga("d", "Risoluzioni su DEF, NADEF, PSB, DFP e relazioni per lo scostamento", "senato",
                       d_sen_campo + d_sen_testo,
                       len({u for v in d_sen_campo for u in v["atto_uris"]}),
                       f"sì per {len(d_sen_campo)} votazioni (osr:Documento), no per {len(d_sen_testo)}",
                       "votazione_atto → osr:Documento Doc. LVII o titolo con \"scostamento\"; altrimenti testo "
                       "dell'oggetto (\"LVII\", \"Relazione al Parlamento\", \"scostamento\")",
                       "sì per le votazioni con documento collegato; no per le altre",
                       "documenti distinti: solo quelli collegati dalla fonte"))

    # e) risoluzioni sulle comunicazioni prima dei Consigli europei
    e_cam = [v for v in cam if v["tipo"] == "risoluzione" and CONSIGLIO_UE.search(v["o"])]
    e_sen = [v for v in sen if v["tipo"] == "risoluzione" and CONSIGLIO_UE.search(v["o"])]
    righe.append(_riga("e", "Risoluzioni sulle comunicazioni del Presidente del Consiglio prima dei Consigli europei",
                       "camera", e_cam, "", "solo verso la risoluzione (ocd:rif_aic)", "testo dell'oggetto",
                       "no: l'oggetto delle risoluzioni della Camera non nomina le comunicazioni; titolo dell'atto di "
                       "indirizzo non verificabile l'01/11/2026", "non riconoscibili dai dati caricati"))
    righe.append(_riga("e", "Risoluzioni sulle comunicazioni del Presidente del Consiglio prima dei Consigli europei",
                       "senato", e_sen, "", "no", "testo dell'oggetto (\"Consiglio europeo\", \"Consiglio EU\", "
                       "\"Cons. europeo\")", "no: solo dal testo dell'oggetto"))
    for cat, gruppo, rx in (("d", d_cam, RIS_CAMERA), ("d", d_sen_campo + d_sen_testo, RIS_SENATO),
                            ("e", e_cam, RIS_CAMERA), ("e", e_sen, RIS_SENATO)):
        per_seduta = defaultdict(list)
        for v in gruppo:
            per_seduta[(v["ramo"], v["seduta_id"], v["data"])].append(v)
        for (ramo, seduta, data), vs in sorted(per_seduta.items(), key=lambda x: (x[0][0], x[0][2])):
            numeri = {m for v in vs for m in rx.findall(v["o"] + " " + " ".join(v["atto_uris"]))}
            sedute.append({"categoria": cat, "ramo": ramo, "seduta_id": seduta, "data": data, "n_votazioni": len(vs),
                           "n_risoluzioni_distinte": len(numeri) if numeri else "",
                           "numeri_risoluzioni": " ".join(sorted(numeri)),
                           "collegamento_documento": "osr:Documento" if any(finanza_senato(v) for v in vs) else "testo dell'oggetto"})

    # f) mozioni
    moz_c = [v for v in cam if any(MOZ_CAMERA.search(u) for u in v["atto_uris"])]
    distinte_c = {MOZ_CAMERA.search(u).group(1) for v in moz_c for u in v["atto_uris"] if MOZ_CAMERA.search(u)}
    parti_c = sum(1 for v in moz_c if PER_PARTI.search(v["o"]))
    righe.append(_riga("f", "Mozioni (votazioni per parti e intere)", "camera", moz_c, len(distinte_c),
                       "sì: ocd:rif_aic verso l'atto di indirizzo (aic1_…)", "votazione_atto (atto di indirizzo 1-…)",
                       "sì (riferimento ufficiale)",
                       f"per parti (testo dell'oggetto: \"limitatamente\", \"ad eccezione\", capoverso, premessa, "
                       f"dispositivo…) {parti_c}, intere {len(moz_c) - parti_c}. Titolo e primo firmatario: dataset AIC "
                       f"della Camera (ocd:aic, dc:title, firmatari), non verificabile l'01/11/2026 (SPARQL Camera non "
                       f"raggiungibile)"))
    moz_s = [v for v in sen if v["tipo"] in ("mozione", "odg", "finale", "sfiducia") and re.match(r"\s*mozion", v["o"], re.I)]
    num_s = {int(m) for v in moz_s for m in MOZ_SENATO.findall(v["o"][:60])}
    trovate = {n for n in num_s if n in moz_senato}
    con_pres = {n for n in trovate if moz_senato[n]}
    parti_s = sum(1 for v in moz_s if PER_PARTI.search(v["o"]))
    righe.append(_riga("f", "Mozioni (votazioni per parti e intere)", "senato", moz_s, len(num_s),
                       "no (la fonte non collega la votazione alla mozione)", "testo dell'oggetto (\"Mozione n. …\")",
                       "no: numero della mozione solo nel testo dell'oggetto",
                       f"per parti (testo dell'oggetto) {parti_s}, intere {len(moz_s) - parti_s}; ordini del giorno su "
                       f"mozioni {sum(1 for v in moz_s if v['tipo'] == 'odg')}. Numeri trovati tra le mozioni della XIX "
                       f"pubblicate dal Senato (osr:SindacatoIspettivo, osr:tipo \"Mozione\", osr:numero): {len(trovate)} "
                       f"su {len(num_s)}; primo firmatario (osr:iniziativa → osr:presentatore) per {len(con_pres)}; "
                       f"titolo: non pubblicato nello SPARQL del Senato (solo osr:URLTesto)"))

    # g) questioni pregiudiziali
    for ramo, vs in (("camera", cam), ("senato", sen)):
        g = [v for v in vs if v["tipo"] == "pregiudiziale"]
        righe.append(_riga("g", "Questioni pregiudiziali", ramo, g, len({a for v in g for a in v["atti"]}),
                           f"sì per {sum(1 for v in g if v['atti'])} votazioni (progetto di legge)",
                           "tipo della votazione (Camera dc:type \"Pregiudiziali\"; Senato testo dell'oggetto, T2.2)",
                           "sì alla Camera (campo dc:type); al Senato dal testo dell'oggetto",
                           f"segrete {sum(1 for v in g if v['modalita'] == 'segreta')}; atti distinti = progetti di legge collegati"))

    # h) autorizzazioni a procedere e insindacabilità (Doc. IV)
    h_c = [v for v in cam if "IV" in doc_cam(v)]
    h_s = [v for v in sen if "IV" in doc_sen(v) or "IV" in doc_cam(v)
           or re.search(r"insindacabil|autorizzazione a procedere|autorizzazione all.utilizz", v["o"], re.I)]
    for ramo, h in (("camera", h_c), ("senato", h_s)):
        segrete = sum(1 for v in h if v["modalita"] == "segreta")
        nominali = sum(1 for v in h if v["modalita"] != "segreta" and v["voti_nominali"])
        righe.append(_riga("h", "Autorizzazioni a procedere e insindacabilità (Doc. IV)", ramo, h,
                           "", "sì (osr:Documento)" if ramo == "senato" and any(doc_sen(v) for v in h) else "no",
                           "testo dell'oggetto (\"Doc. IV\", \"insindacabilità\", \"autorizzazione\")"
                           + ("; al Senato anche osr:Documento Doc. IV" if ramo == "senato" else ""),
                           "no: dal testo dell'oggetto",
                           f"con voti individuali nominali {nominali}; a scrutinio segreto {segrete}; senza voti "
                           f"individuali né segrete {len(h) - nominali - segrete}"))
    return righe, sedute


def esegui(con: duckdb.DuckDBPyConnection) -> list[dict]:
    righe, sedute = calcola(con, documenti_senato(), mozioni_senato())
    path = config.CATEGORIE_D39_CSV
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLONNE)
        w.writeheader()
        w.writerows(righe)
    with open(config.CATEGORIE_D39_SEDUTE_CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["categoria", "ramo", "seduta_id", "data", "n_votazioni", "n_risoluzioni_distinte",
                                          "numeri_risoluzioni", "collegamento_documento"])
        w.writeheader()
        w.writerows(sedute)
    log.info("categorie D-39 candidate: %d righe, %d sedute", len(righe), len(sedute))
    return righe
