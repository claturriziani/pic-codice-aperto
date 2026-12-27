from datetime import date

import pytest

import config
import sparql_client
import step_atti_cache as ac


def test_mesi_copre_intervallo_senza_buchi():
    f = ac.mesi(date(2022, 10, 13), date(2023, 1, 5))
    assert f == [(date(2022, 10, 13), date(2022, 10, 31)), (date(2022, 11, 1), date(2022, 11, 30)),
                 (date(2022, 12, 1), date(2022, 12, 31)), (date(2023, 1, 1), date(2023, 1, 5))]


def test_stop_al_primo_errore_senza_riprovare(monkeypatch):
    chiamate = []

    def finta(fonte, q, refresh=False):
        chiamate.append(q)
        raise sparql_client.SparqlError("camera: HTTP 502")

    monkeypatch.setattr(sparql_client, "query_una_volta", finta)
    with pytest.raises(sparql_client.SparqlError):
        ac.scarica(date(2023, 1, 1), date(2023, 3, 31))
    assert len(chiamate) == 1


def test_paginazione_fino_a_pagina_incompleta(monkeypatch):
    pagine = iter([[{}] * ac.PAGE_SIZE, [{}] * 3, [{}] * 2])
    monkeypatch.setattr(sparql_client, "query_una_volta", lambda f, q, refresh=False: (next(pagine), False))
    tot = ac.scarica(date(2023, 1, 1), date(2023, 2, 28), files=("atti.rq",))
    assert tot == {"righe": ac.PAGE_SIZE + 5, "pagine": 3, "richieste": 3}


def test_aggiorna_ultimi_riscarica_e_scrive_la_data(monkeypatch, tmp_path):
    """Domenica (D-131): finestre dal primo del mese di 60 giorni fa, sempre dalla fonte; poi la data nel file di stato."""
    chiamate = []
    monkeypatch.setattr(config, "ATTI_CAMERA_FINO_FILE", tmp_path / "fino.txt")
    monkeypatch.setattr(sparql_client, "query_una_volta", lambda f, q, refresh=False: (chiamate.append(refresh) or [], False))
    ac.aggiorna_ultimi(date(2026, 11, 15), 60)
    assert len(chiamate) == 3 * 3 and all(chiamate)  # settembre, ottobre, novembre x 3 query
    assert config.atti_camera_cache_fino() == date(2026, 11, 15)


def test_aggiorna_ultimi_errore_lascia_la_data(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "ATTI_CAMERA_FINO_FILE", tmp_path / "fino.txt")

    def finta(fonte, q, refresh=False):
        raise sparql_client.SparqlError("camera: HTTP 502")

    monkeypatch.setattr(sparql_client, "query_una_volta", finta)
    with pytest.raises(sparql_client.SparqlError):
        ac.aggiorna_ultimi(date(2026, 11, 15), 60)
    assert not (tmp_path / "fino.txt").exists()


# ---------- assegnazioni della Camera (D-58 punto 2, D-134) ----------

def test_scarica_assegnazioni_senza_refresh_tutte_le_finestre_poi_gli_organi(monkeypatch):
    chiamate = []
    monkeypatch.setattr(sparql_client, "query_una_volta", lambda f, q, refresh=False: (chiamate.append((q, refresh)) or [], True))
    tot = ac.scarica_assegnazioni(date(2022, 12, 31))
    assert len(chiamate) == 3 + 1  # ottobre, novembre, dicembre 2022 + denominazioni
    assert not any(r for _, r in chiamate)
    assert "ocd:rif_assegnazione" in chiamate[0][0] and "ocd:organo" in chiamate[-1][0]
    assert tot == {"righe": 0, "pagine": 4, "richieste": 0, "organi": 0}


def test_scarica_assegnazioni_rilegge_solo_le_finestre_recenti(monkeypatch):
    chiamate = []
    monkeypatch.setattr(sparql_client, "query_una_volta", lambda f, q, refresh=False: (chiamate.append(refresh) or [], False))
    ac.scarica_assegnazioni(date(2023, 2, 10), refresh_da=date(2023, 1, 20))
    # ott, nov, dic 2022 dalla cache; gen, feb 2023 e denominazioni dalla fonte
    assert chiamate == [False, False, False, True, True, True]


def test_scarica_assegnazioni_stop_al_primo_errore(monkeypatch):
    chiamate = []

    def finta(fonte, q, refresh=False):
        chiamate.append(q)
        raise sparql_client.SparqlError("camera: HTTP 502")

    monkeypatch.setattr(sparql_client, "query_una_volta", finta)
    with pytest.raises(sparql_client.SparqlError):
        ac.scarica_assegnazioni(date(2023, 6, 30))
    assert len(chiamate) == 1
