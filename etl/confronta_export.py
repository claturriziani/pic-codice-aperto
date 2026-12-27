"""Verifica di non regressione dell'export del sito (U1): confronta due cartelle `site/` e segnala ogni valore già
esportato che cambia. I campi nuovi (presenti solo nella cartella nuova) si ignorano; i float si confrontano con
tolleranza (ordine di somma di DuckDB, D-89 (d)); i campi della busta che cambiano a ogni run (`run_controlli`) e la
versione dello schema si ignorano.

I file a blocchi (archivio, indice delle votazioni, catalogo senza tema, mozioni) si confrontano per contenuto e non per
nome del file: aggiungere campi cambia il peso delle voci e quindi i confini dei blocchi.

    uv run python etl/confronta_export.py <cartella_prima> <cartella_dopo>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

IGNORA_CHIAVI = {"run_controlli", "schema_versione"}
TOLLERANZA = 1e-9

# cartella dei blocchi -> (campo con la lista delle voci, chiave di una voce)
BLOCCHI = {
    "votazioni/archivio": ("votazioni", "id"),
    "votazioni/indice": ("provvedimenti", "provvedimento_id"),
    "votazioni_senza_tema": ("votazioni", "votazione_id"),
    "sezioni/mozioni": ("mozioni", "id"),
}
INDICI_DEI_BLOCCHI = {"votazioni/archivio/index.json", "votazioni/index.json", "votazioni_senza_tema/index.json",
                      "sezioni/mozioni.json"}


def differenze(a, b, percorso: str = "") -> list[str]:
    """Differenze di `a` (prima) rispetto a `b` (dopo); le chiavi solo in `b` sono campi nuovi e non contano."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k, v in a.items():
            if k in IGNORA_CHIAVI:
                continue
            if k not in b:
                out.append(f"{percorso}.{k}: campo tolto")
            else:
                out += differenze(v, b[k], f"{percorso}.{k}")
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{percorso}: {len(a)} elementi prima, {len(b)} dopo"]
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out += differenze(x, y, f"{percorso}[{i}]")
        return out
    if isinstance(a, float) and isinstance(b, (int, float)) and not isinstance(b, bool):
        return [] if math.isclose(a, b, rel_tol=TOLLERANZA, abs_tol=TOLLERANZA) else [f"{percorso}: {a} → {b}"]
    return [] if a == b else [f"{percorso}: {a!r} → {b!r}"]


def _voci_dei_blocchi(cartella: Path, sotto: str, campo: str, chiave: str) -> tuple[list, list]:
    voci, testa = [], []
    for f in sorted((cartella / sotto).glob("*.json")):
        if f.name == "index.json":
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        voci += d[campo]
        testa.append({k: v for k, v in d.items() if k not in (campo, "blocco")})
    return voci, testa


def confronta(prima: Path, dopo: Path) -> dict:
    file_prima = {str(p.relative_to(prima)) for p in prima.rglob("*.json")}
    file_dopo = {str(p.relative_to(dopo)) for p in dopo.rglob("*.json")}
    a_blocchi = lambda f: any(f.startswith(s + "/") for s in BLOCCHI) or f in INDICI_DEI_BLOCCHI  # noqa: E731
    errori: list[str] = []
    for f in sorted(file_prima - file_dopo):
        if not a_blocchi(f):
            errori.append(f"{f}: file tolto")
    for f in sorted(file_prima & file_dopo):
        if a_blocchi(f):
            continue
        a = json.loads((prima / f).read_text(encoding="utf-8"))
        b = json.loads((dopo / f).read_text(encoding="utf-8"))
        errori += [f"{f}{d}" for d in differenze(a, b)]
    for sotto, (campo, chiave) in BLOCCHI.items():
        va, ta = _voci_dei_blocchi(prima, sotto, campo, chiave)
        vb, tb = _voci_dei_blocchi(dopo, sotto, campo, chiave)
        if [x[chiave] for x in va] != [x[chiave] for x in vb]:
            errori.append(f"{sotto}: ordine o insieme delle voci diverso ({len(va)} prima, {len(vb)} dopo)")
            continue
        errori += [f"{sotto}/*{d}" for d in differenze(va, vb, f"[{campo}]")]
        # busta dei blocchi: stessi campi in tutti i blocchi, salvo `fonte`, che dipende dalle votazioni del blocco:
        # si confronta l'unione delle fonti di tutti i blocchi
        if ta and tb:
            senza_fonte = lambda t: {k: v for k, v in t.items() if k not in ("fonte", "ramo", "anno")}  # noqa: E731
            errori += [f"{sotto}/* (busta){d}" for d in differenze(senza_fonte(ta[0]), senza_fonte(tb[0]))]
            fa = {json.dumps(f, sort_keys=True) for t in ta for f in t.get("fonte", [])}
            fb = {json.dumps(f, sort_keys=True) for t in tb for f in t.get("fonte", [])}
            if fa != fb:
                errori.append(f"{sotto}/* (busta).fonte: fonti diverse nell'insieme dei blocchi")
    return {"file_prima": len(file_prima), "file_dopo": len(file_dopo),
            "nuovi": sorted(file_dopo - file_prima), "tolti": sorted(file_prima - file_dopo), "errori": errori}


def main() -> int:
    r = confronta(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"file prima: {r['file_prima']}, dopo: {r['file_dopo']}")
    print(f"file nuovi: {len(r['nuovi'])}, tolti: {len(r['tolti'])} (blocchi compresi)")
    for e in r["errori"][:50]:
        print("DIFFERENZA", e)
    print(f"differenze su valori esistenti: {len(r['errori'])}")
    return 1 if r["errori"] else 0


if __name__ == "__main__":
    sys.exit(main())
