"""D-179: blocchi di voti del Senato in errore 5xx divisi a metà; sospensione annunciata di una fonte. Nessuna rete."""

from datetime import date

import httpx
import pytest

import config
import extract_votazioni as ex
import notte
import sparql_client

SEDUTA = "http://dati.senato.it/sedutaassemblea/24393"


def _errore(codice):
    req = httpx.Request("GET", "https://dati.senato.it/sparql")
    return httpx.HTTPStatusError(str(codice), request=req, response=httpx.Response(codice, request=req))


def _finta(monkeypatch, fallisce, codice=502):
    chiamate = []
    monkeypatch.setattr(ex, "leggi_query", lambda ramo, file: "{seduta} {da_num} {a_num}")

    def query(fonte, q, refresh=False):
        _, a, b = q.split()
        a, b = int(a), int(b)
        chiamate.append((a, b))
        if fallisce(a, b):
            raise _errore(codice)
        return [{"votazione": n} for n in range(a, b + 1)]

    monkeypatch.setattr(sparql_client, "query", query)
    monkeypatch.setattr(config, "VOTI_ATTESA_DIVISIONE", 0)
    return chiamate


def test_blocco_502_si_divide_senza_perdere_votazioni(monkeypatch):
    chiamate = _finta(monkeypatch, lambda a, b: b - a + 1 > 10)
    righe = ex._voti_blocco_senato(SEDUTA, 1, 40, True)
    assert [r["votazione"] for r in righe] == list(range(1, 41))
    assert chiamate == [(1, 40), (1, 20), (1, 10), (11, 20), (21, 40), (21, 30), (31, 40)]


@pytest.mark.parametrize("codice", [503, 429])
def test_altri_errori_non_si_dividono(monkeypatch, codice):
    chiamate = _finta(monkeypatch, lambda a, b: True, codice)
    with pytest.raises(httpx.HTTPStatusError):
        ex._voti_blocco_senato(SEDUTA, 1, 40, True)
    assert chiamate == [(1, 40)]


def test_fonte_giu_poche_richieste(monkeypatch):
    chiamate = _finta(monkeypatch, lambda a, b: True)
    with pytest.raises(httpx.HTTPStatusError):
        ex._voti_blocco_senato(SEDUTA, 1, 10, True)
    assert chiamate == [(1, 10), (1, 5), (1, 3), (1, 2), (1, 1)]


def test_blocchi_senato_da_10(monkeypatch):
    chiamate = _finta(monkeypatch, lambda a, b: False)
    voti = [{"seduta": SEDUTA, "numero": str(n)} for n in range(1, 26)]
    righe = [r["votazione"] for blocco in ex.voti_senato(voti, True) for r in blocco]
    assert chiamate == [(1, 10), (11, 20), (21, 30)] and set(range(1, 26)) <= set(righe)


def test_singola_votazione_in_errore_ferma_il_ramo(monkeypatch):
    """Nessun dato parziale: se una votazione da sola resta in errore, l'errore della fonte arriva a D-29."""
    _finta(monkeypatch, lambda a, b: a <= 7 <= b)
    with pytest.raises(httpx.HTTPStatusError):
        ex._voti_blocco_senato(SEDUTA, 1, 40, True)


def test_sospensione_non_fa_fallire_il_run():
    stato = notte.leggi_stato(config.ROOT / "inesistente.json")
    stato["notti_senza_aggiornamento"]["camera"] = 20
    fine = config.SOSPENSIONI_FONTE["camera"][1]
    assert notte.aggiorna_contatori(stato, {"camera": False, "senato": True}, fine) == []
    assert stato["notti_senza_aggiornamento"]["camera"] == 21
    assert notte.aggiorna_contatori(stato, {"camera": False, "senato": True}, date(2027, 1, 26)) == ["camera"]


def test_sospensione_vale_solo_per_il_ramo_annunciato():
    assert config.fonte_sospesa("camera", date(2027, 1, 25))
    assert not config.fonte_sospesa("camera", date(2027, 1, 26))
    assert not config.fonte_sospesa("camera", date(2026, 12, 26))
    assert not config.fonte_sospesa("senato", date(2026, 12, 28))
