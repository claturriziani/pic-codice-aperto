"""Apre o aggiorna la issue «Scelte editoriali in attesa» (PIPE, D-131) con `gh`.

Una sola issue aperta con quel titolo. Il corpo è l'elenco completo dei casi (data/processed/qa/scelte_editoriali.md),
con in fondo, in un commento HTML, le chiavi dei casi. Se compaiono casi nuovi rispetto al corpo precedente si aggiunge
un commento che menziona la redazione (così arriva l'email); se l'elenco non cambia la issue non si tocca. Con zero casi e
nessuna issue aperta non si apre nulla. Solo libreria standard: gira con il python3 del runner.

Uso: python3 scripts/issue_scelte_editoriali.py notte.json scelte_editoriali.md
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys

TITOLO = "Scelte editoriali in attesa"
DESTINATARIO = "@claturriziani"  # la redazione: la menzione fa arrivare l'email anche senza «Watch» sul repository
MARCA = re.compile(r"<!-- chiavi:\n(.*?)\n-->", re.S)


def gh(*args: str, input_: str | None = None) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True, input=input_).stdout


def chiavi_precedenti(corpo: str) -> set[str]:
    m = MARCA.search(corpo or "")
    return set(m.group(1).splitlines()) if m else set()


def corpo(testo: str, chiavi: list[str], run_url: str) -> str:
    return f"{testo}\nUltimo run: {run_url}\n\n<!-- chiavi:\n" + "\n".join(chiavi) + "\n-->\n"


def main(notte_json: str, scelte_md: str) -> int:
    notte = json.load(open(notte_json, encoding="utf-8"))
    chiavi = notte.get("scelte_editoriali_chiavi", [])
    testo = open(scelte_md, encoding="utf-8").read()
    run_url = os.environ.get("RUN_URL", "")
    aperte = json.loads(gh("issue", "list", "--state", "open", "--search", f'"{TITOLO}" in:title',
                           "--json", "number,title,body", "--limit", "20"))
    issue = next((i for i in aperte if i["title"] == TITOLO), None)
    if issue is None:
        if not chiavi:
            print("nessun caso e nessuna issue aperta: niente da fare")
            return 0
        url = gh("issue", "create", "--title", TITOLO, "--body-file", "-",
                 input_=corpo(testo, chiavi, run_url) + f"\n{DESTINATARIO}\n").strip()
        print(f"issue aperta: {url} ({len(chiavi)} casi)")
        return 0
    prima = chiavi_precedenti(issue["body"])
    nuove = sorted(set(chiavi) - prima)
    risolte = sorted(prima - set(chiavi))
    if not nuove and not risolte:
        print(f"issue #{issue['number']}: elenco invariato ({len(chiavi)} casi)")
        return 0
    gh("issue", "edit", str(issue["number"]), "--body-file", "-", input_=corpo(testo, chiavi, run_url))
    if nuove:
        elenco = "\n".join(f"- `{k}`" for k in nuove[:50]) + ("\n- …" if len(nuove) > 50 else "")
        gh("issue", "comment", str(issue["number"]), "--body-file", "-",
           input_=f"{DESTINATARIO} {len(nuove)} casi nuovi dalla procedura notturna ({run_url}):\n\n{elenco}\n")
    print(f"issue #{issue['number']} aggiornata: {len(chiavi)} casi, {len(nuove)} nuovi, {len(risolte)} risolti")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
