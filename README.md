# Parlamento in chiaro — codice

Codice della piattaforma pubblica e gratuita che mostra come hanno votato e operato gruppi, partiti e parlamentari di
Camera e Senato nella XIX legislatura, con dati delle sole fonti ufficiali (`dati.camera.it`, `dati.senato.it`).

## Struttura

| Cartella | Contenuto |
|---|---|
| `etl/` | procedura dei dati in Python 3.12 (uv, httpx, DuckDB): estrazione SPARQL, metriche, controlli, export; test in `etl/tests/` |
| `db/schema.sql` | schema del database |
| `data/mappature/` | mappature editoriali (temi, partiti, nomi brevi) usate dalla procedura |
| `web/` | sito Next.js in static export (TypeScript, Tailwind, ECharts, Pagefind) |
| `scripts/` | pubblicazione dell'export e copia dello stato della procedura |
| `.github/workflows/` | aggiornamento quotidiano dei dati e test dopo ogni modifica |

## Comandi

```bash
uv run etl/run.py --all            # procedura completa
uv run pytest etl/tests            # test della procedura
cd web && npm run dev              # sito in locale
cd web && npm run build            # build statica + Pagefind
```

I dati estratti e il database non stanno in questo repository: la procedura li ricrea dalle fonti ufficiali.
