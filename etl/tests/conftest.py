"""Separazione tra test offline e test di rete.

- I test offline (tutti, salvo quelli marcati `network`) non possono chiamare nessun endpoint:
  ogni richiesta httpx fallisce subito con un errore esplicito.
- I test `network` chiamano gli endpoint reali e sono esclusi di default (pyproject: `-m "not network"`);
  si lanciano a parte con `uv run pytest -m network`.
"""

import json

import httpx
import pytest

import config


class ReteVietataError(RuntimeError):
    """Un test offline ha tentato una chiamata di rete."""


@pytest.fixture(autouse=True)
def _niente_rete_nei_test_offline(request, monkeypatch):
    if request.node.get_closest_marker("network"):
        return

    def vietato(self, req, *args, **kwargs):
        raise ReteVietataError(f"test offline: chiamata di rete vietata ({req.method} {req.url})")

    monkeypatch.setattr(httpx.Client, "send", vietato)
    monkeypatch.setattr(httpx.AsyncClient, "send", vietato)


@pytest.fixture
def export_allineato():
    """Salta i confronti tra database ed export quando l'export locale è più vecchio del database (D-133).

    Sul runner database ed export vengono dallo stesso run: l'export è l'ultimo passo e apre il database in sola lettura,
    quindi questi test girano sempre. Sul Mac il database si può aggiornare (es. una rilettura dell'anagrafica) senza
    rigenerare l'export: allora il confronto direbbe solo che l'export locale è vecchio.
    """
    meta = config.SITE_DIR / "meta.json"
    if not config.DB_PATH.exists() or not meta.exists():
        pytest.skip("database o export del sito non presenti")
    import db  # noqa: PLC0415 - solo per i test sui dati reali
    con = db.connect(read_only=True)
    try:
        ultimo = con.execute("SELECT max(run_id) FROM controllo_qualita").fetchone()[0]
    finally:
        con.close()
    run_export = json.loads(meta.read_text(encoding="utf-8")).get("run_controlli")
    if run_export != ultimo or config.DB_PATH.stat().st_mtime > meta.stat().st_mtime:
        pytest.skip(f"export locale più vecchio del database (run dei controlli {run_export} / {ultimo}): rigenerarlo con --step export")
