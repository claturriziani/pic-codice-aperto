# ETL

| File | Cosa fa |
|---|---|
| `config.py` | Endpoint, throttling (da `.env`), legislatura, soglie metodologiche (doc 04) |
| `sparql_client.py` | `query()`, `paginate()` e `query_per_intervallo()` con throttling, retry/backoff e cache in `data/raw/<fonte>/`. Una risposta al tetto di 10.000 righe è un errore |
| `db.py` | Connessione DuckDB e `init_db()` (schema + tabelle editoriali da `data/mappature/`) |
| `checks.py` | Controlli di qualità in `controllo_qualita` (totali: errore ETL o anomalia di fonte, D-23; votazioni mancanti, D-28; giorni senza gruppo tra due adesioni); un'anomalia bloccante fa fallire il run |
| `extract_anagrafica.py` | Download grezzo dell'anagrafica con le query di `queries/<ramo>/` (T1.5/T1.6) |
| `transform_anagrafica.py` | Normalizzazione ocd/osr su `persona`, `mandato`, `gruppo`, `gruppo_denominazione`, `adesione_gruppo`, `incarico`; caricamento idempotente per ramo |
| `extract_votazioni.py` | Download grezzo di votazioni (Camera per mese in 2 query leggere, Senato per anno) e voti individuali per seduta e blocchi di numeri (Camera 20, Senato 40), dimezzati al tetto (T1.7/T1.8) |
| `transform_votazioni.py` | Normalizzazione di sedute, votazioni, voti (mappe esplicite in `config.py`), `conteggio_fonte`, gruppo al voto; caricamento idempotente per periodo |
| `completezza.py` | Camera: votazioni assenti dalla fonte (numerazione, Openpolis, dump `votazione-19`, D-26/D-28) e voti Openpolis di D-27 |
| `openpolis_client.py` | API Openpolis con cache in `data/raw/openpolis/` (solo verifica, D-05, e D-27) |
| `step_votazioni.py` | Step `votazioni`: periodo (`--anno AAAA|auto`, `--since`), scaricamento riprendibile, caricamento, sync_log, export Parquet, riepilogo |
| `metrics.py` | Metriche di base (prompt 06): `posizione_gruppo` e `statistiche_persona` (presenza in due varianti, allineamento), funzioni pure + calcolo SQL; regole in doc 04 e D-55. Anche `presenza_mensile` (stessi voti della presenza, T3.2-dati) |
| `mozioni.py` | Mozioni della sezione a parte (D-70): numero, titolo e primo firmatario da dati.camera.it (anche per il Senato, schede `_S`, D-71), firmatari del Senato da dati.senato.it |
| `export_schema.py` | Schema dei JSON del sito (pydantic) e generatore di `web/src/types/data.ts` (`uv run python etl/export_schema.py`) |
| `export_sito.py` | Step `export`, JSON del sito in `data/processed/site/` (T2.7): solo dall'ultimo run dei controlli senza bloccanti (D-54), schema validato, nessun file sopra 300.000 byte. T3.2-dati: seggi vacanti (D-38), votazioni in aula, tipi per tema, presenze mensili, votazioni senza tema (`votazioni_senza_tema/`, `parlamentari/<id>-senza-tema.json`, D-67) |
| `export_open.py`, `export_dizionario.py` | Step `export`, dataset pubblico in `data/processed/open/` (CSV e Parquet, voti partizionati), senza le votazioni Openpolis; README con il dizionario dei campi, LICENSE, manifest |
| `run.py` | CLI: `--all`, `--step init|test-sparql|anagrafica|votazioni|metriche|controlli`, `--ramo`, `--anno`, `--since`, `--refresh` |

```bash
uv run etl/run.py --step init        # crea/aggiorna il DB
uv run etl/run.py --step anagrafica --ramo camera   # persone, mandati, gruppi, adesioni, incarichi
uv run etl/run.py --step votazioni --ramo camera            # tutta la legislatura (cache riusata)
uv run etl/run.py --step votazioni --ramo senato --anno auto # un anno per sera, riprende da dove si è fermato
uv run etl/run.py --step metriche                            # posizioni di gruppo e statistiche per persona
uv run etl/run.py --step controlli                           # controlli di qualità sull'intero DB
uv run etl/run.py --step export                              # JSON del sito e dataset pubblico (fallisce con bloccanti)
uv run etl/sparql_client.py --test   # query minima su Camera e Senato
uv run pytest etl/tests              # test offline (default): nessuna chiamata di rete, bloccata da tests/conftest.py
uv run pytest etl/tests -m network   # solo test di rete: chiamano gli endpoint reali (rispettare le regole sulle fonti)
```

## Caricamento del Senato, un anno per sera (T1.8)

Dal Terminale, senza Claude Code aperto (il Mac non va in stop grazie a `caffeinate`; il DB non deve essere aperto da altri programmi):

```bash
cd ~/Desktop/chimirappresenta && for t in 1 2 3; do caffeinate -i uv run etl/run.py --step votazioni --ramo senato --anno auto && break; echo "Interrotto: riprendo tra 20 minuti"; sleep 1200; done 2>&1 | tee -a data/raw/senato_serale.log
```

`--anno auto` sceglie il primo anno non ancora caricato (sync_log). Le query già fatte restano in cache: se il firewall blocca o la rete cade, il ciclo riprova fino a 3 volte a 20 minuti di distanza, ripartendo dall'ultimo blocco salvato; il giorno dopo lo stesso comando riprende l'anno interrotto o passa al successivo. Ordine e durata stimata: 2022 (16 blocchi, ~3 min), 2023 (134, ~25 min), 2024 (133, ~22 min), 2025 (99, ~12 min), 2026 (62, ~6 min); più fino a 3 pause da 10 minuti se il WAF blocca (D-25). Alla fine: `uv run etl/run.py --step controlli`.
