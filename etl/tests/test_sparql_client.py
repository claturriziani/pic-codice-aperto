import json
from datetime import date, timedelta

import httpx
import pytest

import config
import sparql_client


@pytest.fixture
def raw_dir(tmp_path, monkeypatch):
    """Cache isolata per test: la prima chiamata va davvero in rete."""
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    return tmp_path


@pytest.mark.network
@pytest.mark.parametrize("fonte", ["camera", "senato"])
def test_query_reale_e_cache(fonte, raw_dir, monkeypatch):
    q = sparql_client.TEST_QUERIES[fonte]

    rows = sparql_client.query(fonte, q)
    assert len(rows) == 1
    assert rows[0]["nome"] and rows[0]["cognome"]

    path = sparql_client.cache_path(fonte, q)
    assert path.parent == raw_dir / fonte
    assert path.exists() and path.with_suffix(".rq").exists()

    # la seconda chiamata deve arrivare dalla cache: la rete è vietata
    def no_network(*a, **k):
        raise AssertionError("chiamata di rete inattesa")

    monkeypatch.setattr(sparql_client, "_fetch", no_network)
    assert sparql_client.query(fonte, q) == rows


def test_cache_key_ignora_spazi_esterni():
    assert sparql_client.cache_key("SELECT 1") == sparql_client.cache_key("\n  SELECT 1  \n")


def test_fonte_sconosciuta():
    with pytest.raises(ValueError):
        sparql_client.query("regione", "SELECT 1")


def test_paginate_si_ferma_alla_pagina_incompleta(monkeypatch):
    chiamate = []

    def fake_query(fonte, sparql, refresh=False):
        chiamate.append(sparql)
        return [{"i": str(i)} for i in range(3 if len(chiamate) < 3 else 1)]

    monkeypatch.setattr(sparql_client, "query", fake_query)
    rows = sparql_client.paginate("camera", "SELECT ?s WHERE { ?s ?p ?o } ORDER BY ?s", page_size=3)
    assert len(rows) == 7
    assert chiamate[0].endswith("LIMIT 3 OFFSET 0")
    assert chiamate[2].endswith("LIMIT 3 OFFSET 6")


def test_paginate_segnaposti(monkeypatch):
    chiamate = []
    monkeypatch.setattr(sparql_client, "query", lambda f, s, refresh=False: chiamate.append(s) or [])
    sparql_client.paginate("senato", "SELECT * { { SELECT ?s { ?s ?p ?o } ORDER BY ?s LIMIT {limit} OFFSET {offset} } }", page_size=10)
    assert "LIMIT 10 OFFSET 0" in chiamate[0]


@pytest.mark.parametrize("size", [0, 10000])
def test_paginate_rifiuta_pagine_fuori_limite(size):
    with pytest.raises(ValueError):
        sparql_client.paginate("camera", "SELECT ?s { ?s ?p ?o } ORDER BY ?s", page_size=size)


def test_paginate_rifiuta_limit_nel_template():
    with pytest.raises(ValueError):
        sparql_client.paginate("camera", "SELECT ?s { ?s ?p ?o } ORDER BY ?s LIMIT 5")


# ---------- Tetto delle 10.000 righe ---------------------------------------

def _risposta(n):
    return {"head": {"vars": ["s"]}, "results": {"bindings": [{"s": {"type": "literal", "value": str(i)}} for i in range(n)]}}


def test_risposta_al_tetto_e_errore_e_non_va_in_cache(raw_dir, monkeypatch):
    monkeypatch.setattr(sparql_client, "_fetch", lambda f, s: _risposta(sparql_client.SERVER_MAX_ROWS))
    with pytest.raises(sparql_client.TroncamentoError):
        sparql_client.query("camera", "SELECT ?s { ?s ?p ?o }")
    assert not sparql_client.cache_path("camera", "SELECT ?s { ?s ?p ?o }").exists()


def test_cache_al_tetto_e_errore(raw_dir):
    q = "SELECT ?s { ?s ?p ?o }"
    path = sparql_client.cache_path("senato", q)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(_risposta(sparql_client.SERVER_MAX_ROWS)))
    with pytest.raises(sparql_client.TroncamentoError):
        sparql_client.query("senato", q)


TEMPLATE = "SELECT ?v { ?v ?p ?d FILTER(?d >= '{da}' && ?d <= '{a}') }"


def _intervallo(sparql):
    da = sparql.split(">= '")[1][:10]
    a = sparql.split("<= '")[1][:10]
    return date.fromisoformat(da), date.fromisoformat(a)


def test_intervallo_al_tetto_si_divide_a_meta(monkeypatch):
    chiamate = []

    def fake_query(fonte, sparql, refresh=False):
        da, a = _intervallo(sparql)
        chiamate.append((da, a))
        if (a - da).days >= 2:  # finestre di 3+ giorni "arrivano al tetto"
            raise sparql_client.TroncamentoError("tetto")
        return [{"giorno": (da + timedelta(days=i)).isoformat()} for i in range((a - da).days + 1)]

    monkeypatch.setattr(sparql_client, "query", fake_query)
    rows = sparql_client.query_per_intervallo("camera", TEMPLATE, date(2023, 1, 1), date(2023, 1, 10))
    assert [r["giorno"] for r in rows] == [f"2023-01-{d:02d}" for d in range(1, 11)]
    assert chiamate[0] == (date(2023, 1, 1), date(2023, 1, 10))
    assert chiamate[1] == (date(2023, 1, 1), date(2023, 1, 5))


def test_giorno_singolo_al_tetto_ferma_l_etl(monkeypatch):
    def sempre_al_tetto(fonte, sparql, refresh=False):
        raise sparql_client.TroncamentoError("tetto")

    monkeypatch.setattr(sparql_client, "query", sempre_al_tetto)
    with pytest.raises(sparql_client.TroncamentoError, match="non si può dividere"):
        sparql_client.query_per_intervallo("senato", TEMPLATE, date(2023, 1, 1), date(2023, 1, 4))


def test_voti_una_query_per_giorno(monkeypatch):
    chiamate = []
    monkeypatch.setattr(sparql_client, "query", lambda f, s, refresh=False: chiamate.append(_intervallo(s)) or [])
    sparql_client.query_per_intervallo(
        "camera", TEMPLATE, date(2023, 2, 27), date(2023, 3, 2), max_giorni=config.VOTI_MAX_GIORNI_PER_QUERY
    )
    assert config.VOTI_MAX_GIORNI_PER_QUERY == 1
    assert chiamate == [(date(2023, 2, d), date(2023, 2, d)) for d in (27, 28)] + [(date(2023, 3, d), date(2023, 3, d)) for d in (1, 2)]


def test_template_senza_segnaposti_date():
    with pytest.raises(ValueError):
        sparql_client.query_per_intervallo("camera", "SELECT ?s { ?s ?p ?o }", date(2023, 1, 1), date(2023, 1, 2))


# ---------- Ban temporaneo del WAF (D-25) ----------------------------------

def _fake_fetch(esiti):
    """`_fetch` finto: per ogni chiamata consuma il prossimo esito (eccezione o risposta)."""
    chiamate = []

    def fetch(fonte, sparql):
        chiamate.append(sparql)
        esito = esiti.pop(0)
        if isinstance(esito, Exception):
            raise esito
        return esito

    return fetch, chiamate


def test_waf_ban_pausa_e_ripresa(monkeypatch):
    monkeypatch.setattr(config, "WAF_MAX_PAUSE", 3)  # valore di D-25: il workflow notturno lo porta a 0 (D-29)
    blocco = sparql_client.WafBloccoError("403")
    fetch, chiamate = _fake_fetch([blocco, blocco, {"ok": 1}])
    monkeypatch.setattr(sparql_client, "_fetch", fetch)
    pause = []
    monkeypatch.setattr(sparql_client.time, "sleep", pause.append)
    assert sparql_client._fetch_con_pausa_waf("senato", "SELECT 1") == {"ok": 1}
    assert chiamate == ["SELECT 1", "ASK {}", "SELECT 1"]
    assert pause == [config.WAF_PAUSA]


def test_waf_403_su_query_con_endpoint_attivo_e_errore(monkeypatch):
    fetch, chiamate = _fake_fetch([sparql_client.WafBloccoError("403"), {"boolean": True}])
    monkeypatch.setattr(sparql_client, "_fetch", fetch)
    monkeypatch.setattr(sparql_client.time, "sleep", lambda s: pytest.fail("nessuna pausa attesa"))
    with pytest.raises(sparql_client.SparqlError, match="regola sulla query"):
        sparql_client._fetch_con_pausa_waf("senato", "SELECT 1 HAVING")
    assert chiamate == ["SELECT 1 HAVING", "ASK {}"]


def test_waf_ban_si_arrende_dopo_le_pause_massime(monkeypatch):
    blocco = sparql_client.WafBloccoError("403")
    fetch, chiamate = _fake_fetch([blocco] * (2 * (config.WAF_MAX_PAUSE + 1)))
    monkeypatch.setattr(sparql_client, "_fetch", fetch)
    pause = []
    monkeypatch.setattr(sparql_client.time, "sleep", pause.append)
    with pytest.raises(sparql_client.WafBloccoError):
        sparql_client._fetch_con_pausa_waf("senato", "SELECT 1")
    assert len(pause) == config.WAF_MAX_PAUSE


def test_prova_endpoint_tre_query_leggere_per_ramo():
    for fonte, queries in sparql_client.PROVA_ENDPOINT_QUERIES.items():
        assert len(queries) == 3, fonte
        for q in queries:
            assert "LIMIT 1" in q and q.lstrip().upper().startswith("PREFIX")


def test_step_test_sparql_si_ferma_al_blocco_waf(monkeypatch):
    import run

    chiamate = []

    def finto_query(fonte, q, refresh=False):
        chiamate.append(fonte)
        raise sparql_client.WafBloccoError("403")

    monkeypatch.setattr(sparql_client, "query", finto_query)
    with pytest.raises(RuntimeError, match="senato #1"):
        run.step_test_sparql(run.parse_args(["--step", "test-sparql", "--ramo", "senato"]))
    assert chiamate == ["senato"]


def test_i_test_offline_non_chiamano_la_rete():
    # conftest.py: in un test non marcato `network` ogni richiesta httpx fallisce subito
    with pytest.raises(RuntimeError, match="chiamata di rete vietata"):
        httpx.get("https://dati.camera.it/sparql")


def test_diagnosi_risposta_d178():
    # D-178: una risposta vuota o in errore lascia nel log codice, tipo, dimensione, intestazioni utili e inizio del testo
    import httpx
    import sparql_client
    resp = httpx.Response(200, headers={"content-type": "application/sparql-results+json", "server": "Virtuoso",
                                        "x-sql-state": "S1TAT", "set-cookie": "non-serve"},
                          content=b'{"head":{"vars":[]},\n"results":{"bindings":[]}}')
    d = sparql_client.diagnosi(resp, 0.5)
    assert d.startswith("HTTP 200, 0.50s, application/sparql-results+json, 47 byte")
    assert "'server': 'Virtuoso'" in d and "'x-sql-state': 'S1TAT'" in d
    assert "set-cookie" not in d and "\n" not in d


def test_senza_copia_cambia_url_non_la_cache_d178(monkeypatch, tmp_path):
    # D-178: la nuova prova manda una query diversa (salta le copie di CloudFront) ma salva nella cache della query
    import config
    import sparql_client
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    inviate = []
    monkeypatch.setattr(sparql_client, "_fetch_con_pausa_waf",
                        lambda fonte, q: inviate.append(q) or {"results": {"bindings": [{"x": {"value": "1"}}]}})
    q = "SELECT ?x WHERE { ?x ?p ?o }"
    assert sparql_client.query("senato", q, refresh=True, senza_copia=True) == [{"x": "1"}]
    assert inviate[0].startswith(q + "\n# richiesta ") and inviate[0] != q
    assert sparql_client.cache_path("senato", q).exists()
    assert sparql_client.variante_senza_copia(q) != sparql_client.variante_senza_copia(q)
