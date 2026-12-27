"""Pulizia tipografica dei testi (U2): entità HTML doppie e regola del titolo breve."""

import config
from tipografia import decodifica_entita_doppie, titolo_tipografico


def test_entita_doppie_decodificate():
    assert decodifica_entita_doppie("dell&amp;#39;OIL") == "dell'OIL"
    assert decodifica_entita_doppie("nonch&amp;eacute; citt&amp;agrave;") == "nonché città"
    assert decodifica_entita_doppie("&amp;laquo;x&amp;raquo;") == "«x»"


def test_entita_singole_e_testo_normale_invariati():
    assert decodifica_entita_doppie("A &amp; B") == "A &amp; B"
    assert decodifica_entita_doppie("&#8221;x") == "&#8221;x"
    assert decodifica_entita_doppie("&amp;sconosciuta;") == "&amp;sconosciuta;"
    assert decodifica_entita_doppie(None) is None
    assert decodifica_entita_doppie("Votazione finale") == "Votazione finale"


def test_maiuscolo_reso_in_maiuscole_e_minuscole():
    t = "MOZIONE DI SFIDUCIA 1/00062 presentata da PATUANELLI STEFANO (MOVIMENTO 5 STELLE) in data 05/07/2023"
    assert titolo_tipografico(t) == ("Mozione di sfiducia 1/00062 presentata da Patuanelli Stefano (Movimento 5 Stelle) "
                                     "in data 05/07/2023")
    assert titolo_tipografico("S. 13-B. - PROPOSTA DI LEGGE COSTITUZIONALE D'INIZIATIVA DEI SENATORI IANNONE ed altri") == \
        "S. 13-B. - Proposta di legge costituzionale d'iniziativa dei senatori Iannone ed altri"


def test_apostrofi_e_parole_di_una_lettera():
    assert titolo_tipografico("S. 983. - Senatori D'ELIA ed altri") == "S. 983. - Senatori D'Elia ed altri"
    assert titolo_tipografico("S. 226. - Senatori CANTU' ed altri") == "S. 226. - Senatori Cantu' ed altri"
    assert titolo_tipografico("MELONI E MORRONE") == "Meloni e Morrone"


def test_sigle_romani_abbreviazioni_e_cifre_invariati():
    assert "PNRR" in config.TITOLI_SIGLE_MAIUSCOLE
    assert titolo_tipografico("Piano nazionale di ripresa e resilienza (PNRR)").endswith("(PNRR)")
    assert titolo_tipografico("(DOC. XXII, N. 7)") == "(Doc. XXII, N. 7)"
    assert titolo_tipografico("anti SARS-COV-2 e M5S") == "anti SARS-COV-2 e M5S"
    assert titolo_tipografico("Rionero in Vulture (PZ)") == "Rionero in Vulture (PZ)"
    assert titolo_tipografico("dal Senato) (2822-B)") == "dal Senato) (2822-B)"
    assert titolo_tipografico("S. 13-B. - IANNONE") == "S. 13-B. - Iannone"


def test_nessuna_parola_aggiunta_o_tolta():
    t = "S. 13-B. - PROPOSTA DI LEGGE COSTITUZIONALE D'INIZIATIVA DEI SENATORI IANNONE ed altri"
    r = titolo_tipografico(t)
    assert r.lower() == t.lower() and len(r) == len(t)
    assert titolo_tipografico(None) is None


# ---------- export reale (U2): nomi brevi dei gruppi e testi puliti ----------

import csv  # noqa: E402
import json  # noqa: E402

import pytest  # noqa: E402


def _sito(rel: str) -> dict:
    path = config.SITE_DIR / rel
    if not path.exists():
        pytest.skip("export del sito non presente")
    return json.loads(path.read_text(encoding="utf-8"))


def test_nomi_brevi_dei_gruppi_approvati_nell_export():
    righe = list(csv.DictReader((config.MAPPATURE_DIR / "gruppi_nomi_brevi.csv").open(encoding="utf-8")))
    # D-133: ogni riga approvata e uguale nell'export, senza il numero delle righe (19 al 12/11/2026)
    assert righe and all(r["stato"].startswith("approvata") for r in righe)
    assert {r["gruppo_id"]: r["nome_breve"] for r in righe}["senato_gr92"] == "Civici d'Italia – Noi Moderati"
    for r in righe:
        assert _sito(f"gruppi/{r['gruppo_id']}.json")["nome_breve"] == r["nome_breve"]


def test_nessuna_entita_doppia_nei_testi_del_sito():
    for rel in ("home.json",):
        assert "&amp;" not in json.dumps(_sito(rel), ensure_ascii=False)
    for f in sorted((config.SITE_DIR / "votazioni" / "archivio").glob("*.json")):
        assert "&amp;#" not in f.read_text(encoding="utf-8"), f.name
