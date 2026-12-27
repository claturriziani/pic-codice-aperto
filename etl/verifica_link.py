"""Link alla fonte raggiungibili (S5-01, T5.1): campione di config.VERIFICA_LINK_N `fonte_uri`.

Campione riproducibile (seme config.VERIFICA_LINK_SEME): 60% votazioni e 40% atti, metà Camera e metà Senato. Una
richiesta GET per link, in sequenza, con le pause di CLAUDE.md per host (Senato almeno 2 s, Camera almeno 1 s) e i
tentativi di tenacity su errore di rete o timeout. Nessun contenuto si salva: solo codice HTTP e indirizzo finale.
Esito in config.VERIFICA_LINK_CSV. Non entra nella procedura notturna (usa la rete e non deve rallentarla): si lancia a
mano prima del lancio e dopo cambi delle fonti.

Uso:
    uv run etl/verifica_link.py
"""

from __future__ import annotations

import csv
import random
import time
from urllib.parse import urlparse

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

import config
import db

PAUSA_SENATO = 2.0
PAUSA_ALTRI = 1.0
QUOTE = [("votazione", "camera", 0.3), ("votazione", "senato", 0.3), ("atto", "camera", 0.2), ("atto", "senato", 0.2)]


def campione(con, n: int, seme: int) -> list[tuple[str, str, str, str]]:
    """[(tabella, ramo, id, fonte_uri)]"""
    rnd = random.Random(seme)
    out = []
    for tabella, ramo, quota in QUOTE:
        filtro = "AND fonte_id <> 'openpolis'" if tabella == "votazione" else ""
        righe = con.execute(f"SELECT id, fonte_uri FROM {tabella} WHERE ramo = ? AND fonte_uri IS NOT NULL {filtro} ORDER BY id",
                            [ramo]).fetchall()
        k = min(round(n * quota), len(righe))
        out += [(tabella, ramo, i, u) for i, u in rnd.sample(righe, k)]
    return out


@retry(retry=retry_if_exception_type(httpx.TransportError), stop=stop_after_attempt(3),
       wait=wait_exponential(multiplier=2, min=2, max=20), reraise=True)
def _get(client: httpx.Client, url: str) -> httpx.Response:
    return client.get(url)


def main() -> None:
    con = db.connect(read_only=True)
    righe = campione(con, config.VERIFICA_LINK_N, config.VERIFICA_LINK_SEME)
    con.close()
    esiti = []
    ultimo: dict[str, float] = {}
    with httpx.Client(follow_redirects=True, timeout=30, headers={"User-Agent": "parlamentoinchiaro-verifica-link"}) as client:
        for tabella, ramo, oid, url in righe:
            host = urlparse(url).hostname or ""
            pausa = PAUSA_SENATO if "senato" in host else PAUSA_ALTRI
            attesa = ultimo.get(host, 0) + pausa - time.monotonic()
            if attesa > 0:
                time.sleep(attesa)
            try:
                r = _get(client, url)
                codice, finale, errore = r.status_code, str(r.url), ""
            except httpx.HTTPError as e:
                codice, finale, errore = "", "", type(e).__name__
            ultimo[host] = time.monotonic()
            esiti.append({"tabella": tabella, "ramo": ramo, "id": oid, "fonte_uri": url, "codice": codice,
                          "url_finale": finale, "errore": errore})
            print(f"{codice or errore:>5} {url}")
    config.VERIFICA_LINK_CSV.parent.mkdir(parents=True, exist_ok=True)
    with config.VERIFICA_LINK_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(esiti[0]))
        w.writeheader()
        w.writerows(esiti)
    ok = sum(1 for e in esiti if e["codice"] == 200)
    print(f"{config.VERIFICA_LINK_CSV}: {ok}/{len(esiti)} con risposta 200")


if __name__ == "__main__":
    main()
