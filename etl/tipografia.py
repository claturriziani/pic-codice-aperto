"""Pulizia tipografica dei testi delle votazioni nell'export del sito (U2, decisioni della redazione del 07/11/2026).

Due passi, entrambi funzioni pure e documentati in docs/DATA_NOTES.md («Pulizia tipografica dei testi, U2»):

1. `decodifica_entita_doppie`: alcune fonti della Camera pubblicano entità HTML codificate due volte
   («&amp;#39;», «&amp;eacute;»). Si decodifica solo questa forma (una entità preceduta da «&amp;»), sostituendola con
   il carattere che rappresenta; le entità scritte una volta e ogni altro carattere restano come pubblicati. Vale per
   oggetti e titoli dell'export del sito; il dataset aperto conserva il testo come pubblicato dalla fonte.

2. `titolo_tipografico`: nel solo `titolo_breve` (mai sull'oggetto ufficiale intero né sul titolo del provvedimento)
   ogni parola scritta tutta in maiuscolo diventa maiuscola solo nella prima lettera (anche dopo un apostrofo:
   «D'ELIA» → «D'Elia»); le parole di una sola lettera isolate tra spazi vanno in minuscolo («E» → «e»), e così le parole dell'elenco
   `config.TITOLI_PAROLE_MINUSCOLE` (articoli, preposizioni, congiunzioni e nomi comuni: «MOZIONE DI SFIDUCIA» →
   «Mozione di sfiducia»), tranne la prima parola del titolo e la prima dopo « - ». Restano invariate: le sigle
   dell'elenco `config.TITOLI_SIGLE_MAIUSCOLE`, i numeri romani di sole I, V, X («II», «XXII»), le lettere attaccate a una
   cifra («M5S»), le lettere singole attaccate ad altri segni («S.», «N.», «2822-B») e ogni parola con cifre o già in maiuscole e minuscole. Infine i nomi dell'elenco `config.TITOLI_NOMI_CON_D_MINUSCOLA`
   prendono la grafia dell'elenco («FRATELLI D'ITALIA» → «Fratelli d'Italia»; U2b). Nessuna parola si aggiunge, si
   toglie o si sposta.
"""

from __future__ import annotations

import html
import re

import config

_ENTITA_DOPPIA = re.compile(r"&amp;(#\d+|#[xX][0-9a-fA-F]+|[a-zA-Z][a-zA-Z0-9]*);")
_PAROLA = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:'[A-Za-zÀ-ÖØ-öø-ÿ]+)*'?")
# numeri romani di sole I, V, X, di almeno due lettere («II», «XIX», «XXII»): «DI» o «MI» restano parole
_ROMANO = re.compile(r"^X{0,3}(IX|IV|V?I{0,3})$")


def decodifica_entita_doppie(testo: str | None) -> str | None:
    if not testo or "&amp;" not in testo:
        return testo

    def sost(m: re.Match) -> str:
        ent = "&" + m.group(1) + ";"
        car = html.unescape(ent)
        return m.group(0) if car == ent else car  # entità sconosciuta: invariata

    return _ENTITA_DOPPIA.sub(sost, testo)


def _maiuscola_iniziale(parola: str) -> str:
    # «D'ELIA» → «D'Elia», «CANTU'» → «Cantu'»: ogni parte separata dall'apostrofo
    return "'".join(p[:1].upper() + p[1:].lower() for p in parola.split("'"))


def titolo_tipografico(testo: str | None, sigle: frozenset[str] | None = None,
                       minuscole: frozenset[str] | None = None) -> str | None:
    if not testo:
        return testo
    sigle = config.TITOLI_SIGLE_MAIUSCOLE if sigle is None else sigle
    minuscole = config.TITOLI_PAROLE_MINUSCOLE if minuscole is None else minuscole
    # posizioni in cui inizia una frase del titolo: la prima parola e la prima dopo « - » restano con l'iniziale maiuscola
    inizi = {m.start() for m in _PAROLA.finditer(testo) if not testo[:m.start()].strip(" \"«(") or testo[:m.start()].rstrip().endswith(" -")}

    def sost(m: re.Match) -> str:
        p = m.group(0)
        lettere = p.replace("'", "")
        if not lettere or p != p.upper() or p == p.lower():
            return p  # già in maiuscole e minuscole, o senza lettere maiuscole
        prima, dopo = testo[m.start() - 1:m.start()], testo[m.end():m.end() + 1]
        if prima.isdigit() or dopo.isdigit():
            return p  # parte di una sigla con cifre («M5S», «COVID-19» resta per l'elenco)
        if p.strip("'") in sigle or (len(lettere) >= 2 and _ROMANO.match(lettere)):
            return p
        if len(lettere) == 1:
            isolata = prima in ("", " ") and dopo in ("", " ")
            return p.lower() if isolata else p  # «E» → «e»; «S.», «(2822-B)» restano
        parti = p.split("'")
        if m.start() not in inizi:
            # «DI» → «di»; «D'INIZIATIVA» → «d'iniziativa» solo se anche la parola dopo l'apostrofo è nell'elenco
            if p.lower() in minuscole:
                return p.lower()
            if len(parti) == 2 and parti[0].lower() in minuscole | {"d", "l", "all", "dell", "nell", "sull", "un"} \
                    and parti[1].lower() in minuscole:
                return p.lower()
        return _maiuscola_iniziale(p)

    return _nomi_con_d_minuscola(_PAROLA.sub(sost, testo))


def _nomi_con_d_minuscola(testo: str, nomi: tuple[str, ...] | None = None) -> str:
    """«Fratelli D'Italia» → «Fratelli d'Italia» per i soli nomi dell'elenco esplicito
    `config.TITOLI_NOMI_CON_D_MINUSCOLA` (U2b): la stessa sequenza di lettere, senza distinguere maiuscole e minuscole, si
    scrive come nell'elenco. Nessuna parola si aggiunge o si toglie; i cognomi («D'Elia») non sono nell'elenco."""
    nomi = config.TITOLI_NOMI_CON_D_MINUSCOLA if nomi is None else nomi
    for nome in nomi:
        rx = re.compile(r"(?<![\wÀ-ÿ'])" + re.escape(nome) + r"(?![\wÀ-ÿ])", re.IGNORECASE)
        testo = rx.sub(nome, testo)
    return testo
