# Sito — Parlamento in chiaro (Next.js, static export)

Stato: **prototipo T3.1 + design system T3.0 + home T3.2** (D-54, D-73 e D-74 proposte). Home con dati reali e `/parlamentari` in versione minima; le altre route del doc 05 sono segnaposto; `/styleguide` (noindex) con tutti i componenti su dati finti. Il resto arriva con i prompt 04–07 di settimana 3.

## Avviare il sito

```bash
cd web
npm install
npm run dev      # http://localhost:3000
npm run build    # export statico in web/out/
npm test         # test del sito (richiede una build in web/out/ per il test delle route)
```

Next.js 16 (App Router, `output: 'export'`, `trailingSlash: true`), React 19, TypeScript strict, Tailwind 4 sui token, ECharts 6 (non ancora usato). `npm run build` e `npm run dev` eseguono prima `npm run tokens` (vedi sotto).

## Da dove legge i dati

`src/lib/data.ts` legge **in fase di build** i JSON di `../data/processed/site/` (prodotti da `uv run etl/run.py --step export`, doc 02, D-71), con i tipi di `src/types/data.ts`.

- La cartella si cambia con `PIC_DATI_DIR=/percorso/site` (lo usano i test con una copia temporanea).
- `src/types/data.ts` è **generato** da `etl/export_schema.py`: non si modifica a mano.
- **Se un file manca la build fallisce**, con un messaggio `[dati] …` che dice quale file. Oltre ai file letti dalle pagine, `verificaEsportazione()` confronta le cartelle con gli indici e con i conteggi di `meta.json` (627 persone, 793 principali + 46 immunità = 839 pagine di votazione, gruppi e partiti citati dagli indici): un file cancellato non sparisce in silenzio.
- Il numero dei temi non è nel codice: i temi sono i file `temi/*.json` (la classificazione può cambiare, D-67). Nessun nome di tema nei sorgenti (lo verifica un test).
- `meta.json`: `run_controlli` (formato `AAAAMMGGTHHMMSS`) e `aggiornato_il` (`AAAA-MM-GG`) devono essere validi, e ogni file letto deve avere lo stesso `run_controlli` (stesso export). Il footer mostra «Dati aggiornati al gg/mm/aaaa» e il run dei controlli.
- `data/processed/` non è versionata: in CI i dati vanno generati (o scaricati) prima della build.

Valori mancanti: `src/lib/format.ts` (`formatta`, `numero`, `data`, `percentuale`) è l'unico punto di formattazione. `null`/`undefined`/vuoto/NaN → «Dato non disponibile», mai 0. Numeri `1.234,5`, date `gg/mm/aaaa`, percentuali `87,4%` (valori già in scala 0–100).

## Home (T3.2)

`src/app/page.tsx` (server) + `src/components/home/SezioniHome.tsx` (client) + `src/lib/home.ts` (prepara in build i dati delle tre viste di ramo e delle due di coalizione).

- **KPI**: da `home.json → kpi` con le etichette dell'export (`ETICHETTE_KPI` in `etl/config.py`, D-80); «votazioni svolte» = `n_votazioni` meno verifiche del numero legale e controprove di `meta.json → votazioni_escluse` (D-74 punto 1). Scomposizione Camera/Senato sotto il numero, tranne sulle leggi e sui decreti legge convertiti («tra le leggi approvate»).
- **«Come lo calcoliamo»** (D-81): ogni sezione ha una finestra (`MethodNote` su `Dialog`) con titolo, periodo, «Cosa vedi», «Come leggerlo» (dove serve) e «Approfondisci nella Metodologia →». Le fonti non sono sotto le sezioni (D-82): `SourceNote` senza `fonti` mostra solo «Aggiornato al …»; attribuzione e «Le fonti» sono nel `Footer`.
- **Ancore della Metodologia**: `src/lib/metodologia.ts` (`ANCORE`) è l'unica fonte degli id; `tests/t32b.test.ts` verifica che ogni collegamento esista.
- **Emicicli**: `home.json → composizione`; seggi totali da `src/lib/seggi.ts`, che legge `SEGGI_ELETTIVI` da `../etl/config.py` (l'export non ha seggi totali né vacanti, D-74 punto 2); gruppo → partito da `partiti/*.json`.
- **Card dei temi** (sezione 03, D-85): `GrigliaTemi` di `components/temi/CardTemi.tsx`, lo stesso componente di `/temi`; tre contatori `KpiNumber piccolo` per il ramo scelto, nell'ordine votazioni del tema, votazioni principali, provvedimenti con voto principale (`lib/temi.ts → leggiCarteTemi`).
- **Heatmap** (sezione 04, D-85, D-86): quattro viste delle colonne con `ControlloSoggetti` (coalizioni 2022, `?coalizioni=governo`, `?soggetti=partiti`, `?soggetti=gruppi` solo con Camera o Senato; segmentato da 640 px, menu a tendina sotto); partiti e gruppi da `home.ts → heatmapSoggetti` (profili per tema di `temi/*.json`, nomi da `partiti/` e `gruppi/`, ordine alfabetico del nome breve mostrato, D-89); intestazioni con `nome_breve` (D-87; per i gruppi è la sigla ufficiale) e nome completo in `title`, `data-nome` e testo per le tecnologie assistive; colonne senza nessun valore nella vista nascoste e elencate sotto la tabella; prima colonna fissa. `home.json → heatmap` per le principali e, con `?voti=tutte` (`ControlloVoti`), i profili per tema delle coalizioni con `solo_principali` falso di `temi/*.json`; riga di contesto da `n_votazioni_tema_per_tipo`; celle sotto `meta.json → soglie.pochi_dati` con «Pochi dati». Componente `components/data/Heatmap.tsx` (una tinta, `--seq-*`).
- **Ultime votazioni principali**: `votazioni/index.json` + `votazioni/<id>.json → posizioni_coalizioni`; 5 provvedimenti per vista; barra completa (presenti non votanti compresi, D-90); titolo senza collegamento finché la pagina della votazione non esiste (`lib/rotte.ts`).
- Le sezioni che cambiano con `?ramo=` e `?coalizioni=` sono in `Suspense`: nell'HTML statico c'è la vista predefinita (Parlamento, coalizioni 2022), con tutti i valori.
- Sotto la piega le sezioni hanno `content-visibility: auto` (prestazioni).

## Pagine dei temi (T3.3)

`src/app/temi/page.tsx` (indice: `GrigliaTemi`, una card per tema dell'export) e `src/app/temi/[tema]/page.tsx` (una pagina per file `temi/<id>.json`), con `src/lib/temi.ts` (dati preparati in build) e `src/components/temi/SezioniTema.tsx` (client, viste dall'URL con `components/vista.tsx → conVista`).

- **Intestazione**: nome (serif), descrizione da `temi.csv` tramite l'export, tre numeri con contatore (`NumeriDelTema`).
- **01 Posizioni**: profili per tema (`temi/<id>.json → profili`) con `PositionBar tipo="quote"` (sei categorie, `LegendaPosizioni`), quattro viste (`ControlloSoggetti`), `?voti=tutte` con riga di contesto per tipo, «Pochi dati» sotto `meta.json → soglie.pochi_dati`, `?ordine=favorevole` (`ControlloOrdine`), «Senza votazioni in questa vista».
- **02 Votazioni principali**: provvedimenti dal più recente nel ramo scelto, votazioni in ordine di data; posizioni da `votazioni/<id>.json` codificate con una lettera per soggetto (`lib/codici.ts`); «Fonte ↗»; collegamento alla votazione solo con `lib/rotte.ts → PAGINE_ATTIVE.votazione` (T3.6).
- **03 Chi vota con chi**: `affinita.json` → `affinita/<ramo>_<tipo>.json` filtrato sul tema, matrice con `Heatmap`; `?affinita=gruppi` (`ControlloAffinita`, gruppi solo con Camera o Senato).
- Ogni sezione riceve solo i dati che usa (payload piccolo). Finestre con ancore `tema`, `tema-posizioni`, `tema-votazioni`, `tema-affinita` della Metodologia. Test: `tests/t33.test.ts`.

`/parlamentari`: DataTable da `parlamentari/index.json` con filtri `?gruppo=<gruppo_id>` e `?ramo=` (`components/data/ElencoParlamentari.tsx`); è la destinazione del collegamento «Parlamentari del gruppo» degli emicicli.

## Pagine istituzionali, /dati e controllo di produzione (U5)

- **Testi provvisori** (D-113): ogni pagina con un testo in bozza mostra l'etichetta «Testo provvisorio», un solo componente (`src/components/TestoProvvisorio.tsx`, classe `.testo-provvisorio` con i token). Le parti non documentate usano `InPreparazione` (stesso file): «In preparazione: …» con il segnaposto `[DA SCRIVERE]`, visibile in sviluppo e sullo staging.
- **Controllo di produzione**: `npm run build` esegue dopo `next build` lo script `scripts/controlla-produzione.mjs`. Con `PIC_PRODUZIONE=1` la build **fallisce** se una pagina contiene `[DA SCRIVERE]` o se il modulo di «Segnala un errore» non è configurato, e scrive le pagine da completare; senza la variabile (sviluppo, staging della beta) il controllo non blocca.
- **Modulo «Segnala un errore»** (`/segnala`): l'indirizzo del modulo Tally si legge dalla variabile d'ambiente **`NEXT_PUBLIC_TALLY_URL`** (per esempio in `web/.env.local` o nelle variabili del progetto su Vercel), incorporato con un `iframe` senza script di terze parti. Senza la variabile la pagina scrive «Modulo non ancora configurato».
- **Dataset aperto** (`/dati`): la pagina legge `../data/processed/open/manifest.json` e `LICENSE.txt` (cartella cambiabile con `PIC_OPEN_DIR`); `run_controlli` deve essere quello di `meta.json`. I file del dataset (circa 82 MB) **non** si copiano nella build: i collegamenti di download sono `DATI_BASE_URL` (in `src/lib/site.ts`) + il percorso del file nel manifest. Con la costante vuota i file sono elencati senza collegamento, con la riga «Download disponibile dalla pubblicazione» (B7).
- **Foto dei parlamentari**: un solo testo in `src/content/foto.ts`, usato dalla Metodologia e da `/note-legali`.
- **Domande frequenti**: `src/content/faq.ts` → `src/components/Faq.tsx`, nella home e in `/metodologia#domande-frequenti`.
- **Correzioni**: `/metodologia#correzioni` legge la tabella di `../docs/CHANGELOG_DATI.md` in fase di build.
- **Codice su GitHub** nel piè di pagina: compare solo con `REPOSITORY_PUBBLICO = true` in `src/lib/site.ts` (al lancio, dopo i passi della checklist S5-06).

## Token, font, colori dei partiti

- Fonte unica dei token: `design-tokens.css` (nessun `@import` di font esterni: se compare, `sync-tokens.mjs` fallisce). `scripts/sync-tokens.mjs` ne ricava `src/app/tokens.generated.css` e `src/lib/tokens.generated.json`; entrambi sono generati e non versionati.
- Font Instrument Serif e Inter self-hosted con `next/font` (nessuna richiesta a Google a runtime). `globals.css` sostituisce `--serif` e `--sans` con le variabili dei font.
- `src/lib/partiti.ts`: mappa partito → token `--party-*` (nessun valore di colore nel codice; se un token non esiste nel file dei token la build fallisce). I partiti senza token proprio usano `--party-altri`. Il colore sta sempre accanto a sigla o etichetta e mai nello stesso grafico della posizione di voto.

## Vista nell'URL

`?ramo=camera|senato` (default `parlamento`, il parametro non compare), `?coalizioni=governo` (default `2022`), `?soggetti=partiti|gruppi`, `?voti=tutte` (default principali) e, nelle pagine dei temi, `?ordine=favorevole` e `?affinita=gruppi`. Il controllo di ramo è nell'header (`Controlli`); quello delle coalizioni è locale (`ControlloCoalizioni`, nelle sole pagine che mostrano coalizioni). I link del menù e del footer conservano entrambe le scelte.

## Ricerca (T3.7)

`npm run build` esegue `pagefind --site out` dopo `next build` (Pagefind 1.5.2, versione fissata): l'indice va in `out/pagefind/`. Si indicizzano solo le pagine con `data-pagefind-body`, messo sull'intestazione da `attributiRicerca()` di `src/lib/ricerca.ts`: profili dei parlamentari, gruppi, temi, votazioni principali e partiti (1.465 pagine all'11/11/2026). Titolo del risultato = nome breve leggibile (meta `title`), più `ramo` e, per le votazioni, `data`; filtro `tipo`. Il componente `src/components/ui/Ricerca.tsx` (campo «Cerca» nell'header, scorciatoia «/», frecce, Esc; a tutta pagina sotto 768 px) carica `/pagefind/pagefind.js` alla prima apertura: con `npm run dev` l'indice non c'è e la finestra scrive «La ricerca non è disponibile in questo momento.». Evento `ricerca` (doc 12) in `src/lib/analytics.ts`: solo `lunghezza` e `n_risultati`, mai il testo; attivo quando S5-04 aggiunge Umami. Test: `tests/ricerca.test.ts` (Playwright).

## Test

`npm test` (Vitest): formattazione, mappa dei token dei partiti, route (ogni route del doc 05 esiste in `web/out/`: eseguire prima `npm run build`) e la build che **deve fallire** se manca un file dati o se `run_controlli` non è valido (usa una copia temporanea della cartella dati e una build in cartella separata `.test-build-*`; non tocca `data/processed/site` né `web/out/`). I test di build durano circa un minuto.

## Componenti (T3.0)

Si vedono tutti in `/styleguide` (build: `web/out/styleguide/`). Solo token, nessun esadecimale in `src/components/` (lo verifica un test). Stili in `src/app/componenti.css`.

`src/components/ui/`
- `Dialog` (T3.2b, proposto D-83): finestra modale centrata su Radix (Esc, clic fuori, focus trap e ritorno del focus, scroll bloccato, max 520 px, 16 px di margine su mobile).
- `SiteHeader`: brand, menù slash con voce attiva (`aria-current`), toggle «Parlamento / Camera / Senato» (`Controlli`), sfocatura, linea allo scroll, menù mobile scorrevole con sfumatura.
- `ThemesMegaMenu`: griglia dei temi (3×4 da 900 px), Esc / clic fuori / Tab per chiuderlo; si apre dalla freccia accanto a «Temi».
- `SectionHead`: `01` + `/ Titolo` + sottotitolo + linea. `Card`: raggio 8, ombra solo all'hover.
- `KpiNumber`, `Ring`: valore finale nell'HTML; animazione una volta all'ingresso in vista, mai da 0 (D-73). Valore `null` → `EmptyState`.
- `HomeTitle`: h1 unico completo, parole `aria-hidden` animate una volta; «Tutti.» con `--gradient-tutti` nelle lettere.
- `Chips` (`PartyChip`, `CoalitionChip`): pallino + sigla, nome nel tooltip. `Tooltip`, `Drawer`, `Dialog`, `MethodNote` («Come lo calcoliamo», nella finestra).
- `DataTable` (ordinabile, ricerca, cifre tabulari), `FilterPills`, `SegmentedControl`, `SourceNote` (data; con `fonti` anche «Fonte ↗»), `EmptyState` («Dato non disponibile» + motivo), `Reveal` (comparsa una sola volta, termina a piena opacità).

`src/components/data/`
- `Hemicycle` + `SelezioneEmiciclo`: un punto per seggio, base neutra, colore del gruppo al passaggio, clic per fissare, legenda da tastiera (`aria-pressed`), selezione condivisa tra i rami. Riceve `seggiTotali` e `gruppo → partito` dai dati; i vacanti sono totali meno attribuiti.
- `PositionBar`: solo `--vote-*`; il gruppo sta nel nome; tabella alternativa per le tecnologie assistive.
- `Heatmap` (T3.2): una sola tinta in 4 classi, valore nella cella, numero di votazioni nel `title` e nel testo per le tecnologie assistive; intestazioni senza colori.
- `ElencoParlamentari` (T3.2): tabella dei parlamentari con i filtri dell'URL.

Non realizzati: Ticker (nemmeno in home, per scelta del prompt T3.2), proposte del §10 dell'addendum v2. La ricerca nell'header è `Ricerca` (T3.7, sezione «Ricerca»).

### Aggiungere un componente
1. Crea il file in `components/ui/` (o `components/data/` se mostra dati); usa i tipi di `src/types/data.ts` (generato, non si modifica) o un loro sottoinsieme.
2. Stili: classi in `src/app/componenti.css` o utility Tailwind sui token; mai colori, font o `vw` scritti a mano. Un colore di partito passa da `lib/partiti.ts`, uno di coalizione da `lib/coalizioni.ts`.
3. Valori mancanti: `EmptyState` con il motivo, mai 0. Testo piccolo, fonti e date in `--gray-2`. Ogni colore ha sigla o etichetta.
4. Mostralo in `src/app/styleguide/` con dati finti marcati `Esempio`, e aggiungi un test in `tests/`.
5. `npm test` e `npm run build`.

### Test dei componenti
`tests/design-system.test.ts` (regole sui sorgenti), `tests/componenti.test.tsx` (Vitest + jsdom + Testing Library: HTML statico, h1, seggi, tastiera, selezione condivisa), `tests/styleguide-build.test.ts`, `tests/home-build.test.ts` (valori dei KPI nell'HTML statico, h1 completo, seggi degli emicicli dai dati, card dei temi, nessun nome di tema nel codice; con Playwright: filtri di `/parlamentari`, collegamento dell'emiciclo, `?ramo=senato`) e `tests/t32f.test.ts` (nomi brevi nell'export e nelle intestazioni, colonne nascoste solo se vuote), `tests/t32e.test.ts` (viste per ramo, «Gruppi» assente con Parlamento, ordine alfabetico, indirizzo, colonna fissa a 390 e 1280 px, nessun nome di partito, gruppo o tema nel codice), `tests/t32d.test.ts` (ordine delle sezioni, interruttore e `?voti=tutte`, riga di contesto, «Pochi dati», collegamento a `#perche-principali`), `tests/t32b.test.ts` (etichette, nessuna riga «Fonte:», piè di pagina in tutte le pagine, finestra con tastiera/mouse/focus/390 px/reduced-motion, ancore della Metodologia) e `tests/mobile-margini.test.ts` (Playwright a 390 px: margini, scorrimento orizzontale, ancore; richiedono `npm run build` e `npx playwright install chromium`).
