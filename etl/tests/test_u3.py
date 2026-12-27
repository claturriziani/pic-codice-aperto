"""U3: nomi brevi leggibili dei nomi storici dei gruppi (D-104, D-106), dal file approvato gruppi_nomi_brevi_2022.csv."""
import csv
import json

import pytest

import config
import export_sito

SITO = config.DATA_DIR / "processed" / "site"


def _sito(rel: str) -> dict:
    f = SITO / rel
    if not f.exists():
        pytest.skip(f"export assente: {rel}")
    return json.loads(f.read_text(encoding="utf-8"))


def test_file_approvato_e_letto():
    righe = list(csv.DictReader(open(config.GRUPPI_NOMI_BREVI_STORICI_CSV, encoding="utf-8")))
    # 5 righe di U2b (D-106), 3 di U4 (D-110, approvate dalla redazione il 09/11/2026) e 1 di senato_gr92 per il
    # periodo 30/10/2024-23/11/2026 (S5-03, approvata dalla redazione il 26/11/2026)
    assert len(righe) == 9 and all(r["stato"].startswith("approvata") for r in righe)
    storici = export_sito.nomi_brevi_storici()
    assert storici[("camera_gr4135", "AZIONE - ITALIA VIVA - RENEW EUROPE")] == "Azione – Italia Viva"
    assert storici[("senato_gr91", "Azione-ItaliaViva-RenewEurope")] == "Azione – Italia Viva"
    assert storici[("camera_gr4211", "ITALIA VIVA-IL CENTRO-RENEW EUROPE")] == "Italia Viva – Il Centro"
    assert storici[("senato_gr91", "Italia Viva - Il Centro - Renew Europe")] == "Italia Viva – Il Centro"
    assert storici[("camera_gr4152", "NOI MODERATI (NOI CON L'ITALIA, CORAGGIO ITALIA, UDC, ITALIA AL CENTRO)-MAIE")] == "Noi Moderati"
    assert len(storici) == 9


def test_solo_righe_approvate(tmp_path):
    f = tmp_path / "x.csv"
    f.write_text("gruppo_id,ramo,denominazione,sigla,nome_breve,stato,criterio\n"
                 "g1,camera,NOME,,Nome,proposta,x\ng2,camera,ALTRO,,Altro,approvata (redazione),x\n", encoding="utf-8")
    assert export_sito.nomi_brevi_storici(f) == {("g2", "ALTRO"): "Altro"}


def test_export_nomi_brevi_alla_data():
    home = _sito("home.json")
    nomi = {g["gruppo_id"]: g for c in home["composizione_2022"] for g in c["gruppi"]}
    assert nomi["camera_gr4135"]["nome_breve"] == "Azione – Italia Viva"
    assert nomi["camera_gr4152"]["nome_breve"] == "Noi Moderati"
    assert nomi["senato_gr91"]["nome_breve"] == "Azione – Italia Viva"
    assert nomi["senato_gr69"]["nome_breve"] == "Per le Autonomie"
    for gid in nomi:
        g = _sito(f"gruppi/{gid}.json")
        for p in g["denominazioni_alla_data"]:
            assert "nome_breve" in p
            attuale = p["origine"] == "attuale" or (p["origine"] == "denominazione" and p["data_fine"] is None)
            if attuale:
                assert p["nome_breve"] == g["nome_breve"], gid
