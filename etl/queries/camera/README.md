# Query Camera

Preparate il 2026-10-18 mentre lo SPARQL della Camera era in 502 e **validate lo stesso giorno dopo le 17:02** (vedi docs/DATA_NOTES.md). `votazioni.rq` è corretta ma va in 504 su finestre con molte votazioni: in produzione usarla per seduta o dividerla. `atti.rq` è solo esplorativa.
I nomi delle proprietà vengono dall'ontologia OCD (https://dati.camera.it/ocd-ontologia-della-camera-dei-deputati)
e dai dump analizzati (vedi docs/DATA_NOTES.md, "Dump della Camera"). Quelle segnate `(ipotesi)` vanno
confermate con `00_esplora_voto.rq` prima di usare le altre.

Ordine di validazione (priorità della redazione, 2026-10-18):
1. `00_esplora_voto.rq` — predicati reali di `ocd:voto` su una votazione nota
2. `01_voti_conteggio_anno.rq` — righe di voto per anno (copertura e volumi)
3. `02_sedute_novembre_2024.rq` — votazioni e voti delle sedute 376, 377, 387, 388
4. `voti_individuali.rq` — estrazione per seduta e blocco di votazioni
5. `votazioni.rq`, `deputati_mandati.rq`, `adesioni_gruppi.rq`, `componenti_misto.rq`, `incarichi.rq`, `atti.rq`
