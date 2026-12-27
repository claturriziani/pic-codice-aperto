"""README.md (con il dizionario dei campi) e LICENSE.txt del dataset pubblico (T2.7).

Testi pubblici: solo fatti verificabili, chi sceglie è «la redazione» (regola 10 di CLAUDE.md, D-46). Ogni colonna
esportata deve avere una descrizione qui (test `test_export.py`).
"""

from __future__ import annotations

import config

LICENZA = f"""Dataset {config.PROGETTO_NOME} – XIX legislatura

Licenza: Creative Commons Attribuzione – Condividi allo stesso modo 4.0 Internazionale (CC BY-SA 4.0)
https://creativecommons.org/licenses/by-sa/4.0/deed.it
Testo legale: https://creativecommons.org/licenses/by-sa/4.0/legalcode.it

Il dataset è derivato dai dati aperti di:
- Camera dei Deputati (https://dati.camera.it), dati CC BY-SA 4.0;
- Senato della Repubblica (https://dati.senato.it), dati CC BY 3.0.

Attribuzione richiesta per il riuso: "{config.PROGETTO_NOME}, dati di Camera dei Deputati (CC BY-SA 4.0) e Senato della
Repubblica (CC BY 3.0)". Le opere derivate vanno distribuite con la stessa licenza (CC BY-SA 4.0).
"""

# colonne con lo stesso significato in più file
COMUNI: dict[str, str] = {
    "id": "Identificativo stabile del record",
    "persona_id": "Identificativo della persona (file persone)",
    "votazione_id": "Identificativo della votazione (file votazioni): <ramo>_<anno>_<seduta>_<numero>",
    "gruppo_id": "Identificativo del gruppo parlamentare (file gruppi)",
    "partito_id": "Identificativo del partito (file partiti)",
    "coalizione_id": "Identificativo della coalizione (file coalizioni)",
    "atto_id": "Identificativo dell'atto (file atti); vuoto se l'atto non è nel dataset",
    "provvedimento_id": "Identificativo del provvedimento: codice del Senato che raggruppa le letture (id_ddl_senato), "
                        "numero della mozione, documento (es. camera_doc_XXII_7) o votazione di fiducia iniziale",
    "tema_id": "Identificativo del tema (file temi); vuoto = nessun tema",
    "ramo": "camera | senato (nelle metriche anche parlamento = i due rami insieme, ogni votazione conta per sé)",
    "data": "Data (AAAA-MM-GG)",
    "data_inizio": "Data di inizio (AAAA-MM-GG)",
    "data_fine": "Data di fine (AAAA-MM-GG); vuota = in corso",
    "fonte_id": "Fonte del record (file fonti)",
    "fonte_uri": "Link alla fonte ufficiale del record",
    "nome": "Nome",
    "sigla": "Sigla",
    "nome_breve": "Nome breve usato solo nelle intestazioni e nelle etichette strette del sito; il nome completo resta il dato (D-87). Partiti: scelto dalla redazione. Gruppi: nome leggibile scelto dalla redazione a partire dal nome ufficiale (D-92 (i)); dove manca, la sigla ufficiale pubblicata dalla fonte (colonna sigla). Vuoto = il sito usa il nome completo",
    "tipo": "Tipo",
    "numero": "Numero ufficiale",
    "titolo": "Titolo ufficiale, come pubblicato dalla fonte",
    "componente": "Componente politica del gruppo Misto, come pubblicata dalla Camera",
    "stato_partito": "partito | misto_nessuna_componente (Misto senza componente politica: non è un partito)",
    "favorevoli": "Numero di voti favorevoli",
    "contrari": "Numero di voti contrari",
    "astenuti": "Numero di astenuti",
    "n_membri": "Membri al voto (parlamentari con un voto registrato, compresi assenti e in missione)",
    "non_votanti": "Presenti che non hanno votato",
    "assenti": "Assenti",
    "missione": "In missione",
    "posizione": "favorevole | contrario | astenuto | diviso | assente | non_votante (\"Presenti, non hanno votato\"); "
                 "vuota se non calcolata (motivo_non_calcolato)",
    "agreement_index": "Coesione (Agreement Index, 0-1); vuoto senza voti favorevoli, contrari o astenuti",
    "motivo_non_calcolato": "Perché il valore non è calcolato (es. tutti_in_missione, presidenza_assemblea)",
    "nota": "Nota pubblica approvata dalla redazione",
}

DIZIONARIO: dict[str, tuple[str, dict[str, str]]] = {
    "fonti": ("Fonti dei dati", {"url": "Indirizzo della fonte", "licenza": "Licenza dei dati della fonte",
                                 "attribuzione": "Attribuzione richiesta"}),
    "persone": ("Parlamentari della XIX legislatura", {
        "cognome": "Cognome per la visualizzazione (maiuscolo/minuscolo; correzioni in correzioni_nomi)",
        "nome_fonte": "Nome come pubblicato dalla fonte", "cognome_fonte": "Cognome come pubblicato dalla fonte",
        "genere": "Genere come pubblicato dalla fonte", "data_nascita": "Data di nascita", "luogo_nascita": "Luogo di nascita",
        "foto_url": "Foto ufficiale", "uri_camera": "URI della persona su dati.camera.it",
        "uri_senato": "URI della persona su dati.senato.it"}),
    "mandati": ("Mandati parlamentari", {
        "tipo": "elettivo | a_vita | di_diritto", "motivo_fine": "Motivo della fine del mandato, come pubblicato",
        "circoscrizione": "Circoscrizione", "collegio": "Collegio", "sistema": "uninominale | plurinominale | estero",
        "lista_elezione": "Lista di elezione"}),
    "gruppi": ("Gruppi parlamentari", {"nome_ufficiale": "Denominazione più recente nella XIX legislatura"}),
    "gruppi_denominazioni": ("Denominazioni dei gruppi nel tempo", {}),
    "adesioni": ("Adesioni ai gruppi (intervalli chiusi; nel giorno di un cambio vale il nuovo gruppo)", {}),
    "periodi_senza_gruppo": ("Periodi in cui la fonte ufficiale non registra un gruppo per un parlamentare in carica, "
                             "verificati sulle schede ufficiali", {}),
    "presidenze_assemblea": ("Presidenti di Camera e Senato nel periodo della presidenza (presenza e allineamento non "
                             "calcolati)", {}),
    "incarichi": ("Incarichi (commissioni, uffici di presidenza, governo)", {
        "tipo": "commissione | ufficio_presidenza | presidenza_gruppo | governo | giunta | altro", "organo": "Organo",
        "ruolo": "Ruolo"}),
    "sedute": ("Sedute dell'Assemblea", {}),
    "votazioni": ("Votazioni in aula (solo da fonti ufficiali)", {
        "seduta_id": "Seduta (file sedute)", "oggetto": "Oggetto della votazione come pubblicato",
        "atti_fonte": "URI degli atti collegati dalla fonte, separati da \" | \"",
        "tipo": "finale | fiducia | sfiducia | articolo | emendamento | odg | mozione | risoluzione | pregiudiziale | "
                "procedurale | verifica_numero_legale | controprova | altro (classificazione per regola)",
        "tipo_fonte": "Tipo come pubblicato (Camera dc:type, Senato osr:tipoVotazione)",
        "finale_fonte": "Flag di votazione finale della Camera (vuoto al Senato)",
        "fiducia_fonte": "Flag di richiesta di fiducia della Camera (vuoto al Senato)",
        "modalita": "nominale | segreta | appello", "esito": "approvata | respinta",
        "presenti": "Presenti (totale ufficiale)", "votanti": "Votanti (totale ufficiale)",
        "maggioranza": "Maggioranza richiesta (totale ufficiale)",
        "is_principale": "Votazione principale secondo la regola della metodologia (D-39)",
        "esclusa_dal_conteggio": "Vero per le verifiche del numero legale e le controprove: sono nel dataset ma escluse "
                                 "dal numero delle votazioni svolte e da tutte le metriche (metodologia, §Votazioni "
                                 "considerate)",
        "sezione": "mozione | immunita: sezione a parte (vuota per le altre votazioni)"}),
    "voti_non_attribuiti": ("Voti pubblicati dalla fonte con un identificativo di parlamentare non presente "
                            "nell'anagrafica, conservati come pubblicati", {
        "uri_fonte": "URI del parlamentare come pubblicato", "espressione_fonte": "Espressione come pubblicata",
        "nota_fonte": "Nota come pubblicata", "gruppo_fonte_id": "Gruppo come scritto sul voto"}),
    "voti": ("Voti individuali, in Parquet partizionato per ramo e anno (cartelle ramo=…/anno=…)", {
        "espressione": "favorevole | contrario | astenuto | non_votante | assente | missione | presidente | voto_segreto",
        "gruppo_id": "Gruppo al momento del voto; vuoto con stato_gruppo = nessun_gruppo_registrato",
        "gruppo_fonte_id": "Gruppo come scritto sul voto dalla Camera (vuoto al Senato)",
        "stato_gruppo": "registrato | nessun_gruppo_registrato",
        "presidente_turno": "Presiedeva la seduta in quella votazione"}),
    "atti": ("Progetti di legge (Camera) e fasi dei disegni di legge (Senato)", {
        "tipo": "ddl | dl_conversione | ddl_costituzionale | ddl_bilancio",
        "data_presentazione": "Data di presentazione",
        "iniziativa": "governo | parlamentare | popolare | regionale | cnel; vuota se il valore pubblicato è diverso",
        "iniziativa_fonte": "Iniziativa come pubblicata", "natura_fonte": "Natura dell'atto come pubblicata",
        "stato": "Stato dell'iter più recente (più stati della stessa data separati da \" | \")",
        "atto_collegato_id": "Lettura dello stesso provvedimento nell'altro ramo",
        "id_ddl_senato": "Codice con cui il Senato raggruppa tutte le letture del provvedimento",
        "legge_numero": "Numero della legge", "legge_data": "Data della legge", "url_normattiva": "Link a Normattiva",
        "descrittori": "Descrittori TESEO del Senato, come pubblicati",
        "tipo_fonte_uri": "Provenienza del tipo: per la Camera la fase del Senato (osr:natura) se c'è, altrimenti l'atto "
                          "della Camera"}),
    "atti_commissioni": ("Commissioni di assegnazione degli atti (Senato; Camera dal 12/11/2026)", {
        "commissione_uri": "URI della commissione (organo)",
        "commissione_nome": "Commissione come pubblicata (Camera: denominazione dell'organo)",
        "tipo": "primaria | consultiva (Senato); non_indicato (Camera: la fonte non distingue primaria e consultiva; "
                "commissioni riunite = una riga per commissione)",
        "sede": "Sede (referente, redigente, deliberante…)",
        "data_assegnazione": "Data di assegnazione",
        "fonte_uri": "Senato: URI del ddl; Camera: URI dell'assegnazione"}),
    "firme": ("Firmatari degli atti", {"tipo": "primo_firmatario | cofirmatario", "data_firma": "Data della firma",
                                       "data_ritiro": "Data del ritiro della firma (Senato)"}),
    "votazioni_atti": ("Collegamento votazione → atto: una riga per ogni atto citato", {
        "atto_uri": "URI dell'atto come pubblicato sulla votazione",
        "metodo": "fonte = riferimento pubblicato dalla fonte; numero_oggetto = numero dell'atto scritto nell'oggetto "
                  "ufficiale della votazione (la fonte non riporta il riferimento); decisione_documentata = votazione "
                  "assente dai dati ufficiali, collegamento registrato dalla redazione nel registro delle decisioni "
                  "(D-27, D-44, D-61)",
        "motivo_non_collegato": "Perché l'atto non è collegato (es. atto_non_caricato, atto_indirizzo_controllo)"}),
    "votazioni_documenti": ("Documenti parlamentari delle votazioni (Doc. II, IV, XXII…)", {
        "documento_id": "Identificativo del documento", "numero_romano": "Numero romano del documento (es. IV-ter)",
        "numero": "Numero del documento", "tipo_documento": "Tipo come pubblicato (Senato)",
        "titolo": "Titolo come pubblicato (Senato; alla Camera il testo ufficiale è l'oggetto della votazione)",
        "metodo": "fonte = documento collegato dalla fonte (Senato); numero_oggetto = numero del documento scritto "
                  "nell'oggetto ufficiale (Camera)", "fonte_uri": "URI del documento (Senato)"}),
    "temi": ("Temi (macrotemi)", {"descrizione": "Descrizione del tema", "ordine": "Ordine di visualizzazione"}),
    "provvedimenti_temi": ("Tema di ogni provvedimento (vale per tutte le sue letture e votazioni)", {
        "tema_id": "Tema principale; vuoto = nessun tema (motivo_nullo)",
        "tema_secondario_id": "Secondo tema scelto dalla redazione (non entra nelle metriche)",
        "metodo": "regola_commissione = unico tema possibile della commissione di assegnazione; regola_categoria = tema "
                  "della categoria (Doc. II); override = scelta della redazione; teseo_parole_chiave = punteggio di "
                  "parole chiave (solo ordinamento dei candidati)",
        "stato": "assegnato | da_revisionare | non_assegnato",
        "confidenza": "Quota del punteggio del primo tema candidato (solo teseo_parole_chiave)",
        "motivo_nullo": "Perché il provvedimento non ha tema",
        "tema_fuso_da": "Tema assegnato prima della fusione dei temi del 03/11/2026 (D-76): immigrazione-cittadinanza è "
                        "confluito in istituzioni-riforme, diritti-famiglia in giustizia-sicurezza; vuoto se il tema non è "
                        "cambiato. Il metodo resta quello dell'assegnazione originaria",
        "tema_secondario_fuso_da": "Tema secondario prima della fusione dei temi (D-76); se dopo la fusione era uguale al "
                                   "tema principale, il secondario è stato tolto"}),
    "votazioni_temi": ("Tema di ogni votazione", {
        "metodo": "ereditato = dal provvedimento; numero_odg = dal numero ufficiale dell'ordine del giorno",
        "provvedimento_id": "Provvedimento da cui viene il tema (più id separati da virgola)",
        "motivo_nullo": "Perché la votazione non ha tema"}),
    "votazioni_senza_tema": ("Votazioni senza tema, con il motivo (le stesse del catalogo del sito e del profilo dei "
                             "parlamentari); mozioni in mozioni_votazioni, documenti delle immunità in votazioni_documenti, "
                             "voti individuali in voti", {
        "tipo": "Tipo della votazione (classificazione per regola, file votazioni)",
        "motivo_nullo": "Perché la votazione non ha tema (file votazioni_temi)",
        "sezione": "mozione | immunita: sezione a parte (vuota per le altre votazioni)", "esito": "approvata | respinta"}),
    "temi_tipi_votazione": ("Votazioni di ogni tema per tipo, come nelle pagine dei temi", {
        "tipo": "principale = votazione principale (D-39), conteggiata a parte; altrimenti il tipo della classificazione "
                "per regola (file votazioni); la somma dei tipi è il numero di votazioni del tema",
        "n_votazioni": "Numero di votazioni"}),
    "votazioni_principali": ("Votazioni principali (D-39) e provvedimento a cui appartengono", {
        "categoria": "finale_legge | finale_conversione | finale_ratifica | finale_costituzionale | finale_doc_ii | "
                     "finale_doc_xxii | finale_senza_atto | fiducia | sfiducia",
        "provvedimento_id": "Provvedimento; vuoto se la fonte non permette un collegamento certo",
        "metodo_collegamento": "fonte | numero_oggetto | riferimento_mozione | votazione_fiducia_governo",
        "motivo_non_collegato": "Perché non c'è il provvedimento"}),
    "provvedimenti": ("Provvedimenti delle votazioni principali", {
        "tipo": "ddl | mozione | documento | fiducia_governo",
        "titolo": "Titolo ufficiale (per i disegni di legge quello della lettura presentata per ultima)",
        "titolo_fonte_uri": "Fonte del titolo", "atti": "Atti del provvedimento, separati da \" | \"",
        "votazioni_principali": "Votazioni principali del provvedimento, separate da \" | \""}),
    "schede": ("Schede dei provvedimenti pubblicate dalla redazione", {
        "titolo_chiaro": "Titolo della scheda", "cosa_prevede": "Cosa prevede (2-3 frasi)", "contesto": "Contesto",
        "aggiornata_il": "Data di aggiornamento"}),
    "note_anomalie": ("Note pubbliche su anomalie della fonte", {
        "tipo_oggetto": "votazione | mandato", "oggetto_id": "Identificativo della votazione o del mandato",
        "approvata_il": "Data di approvazione"}),
    "partiti": ("Partiti (scelta della redazione su dati ufficiali, metodologia §Gruppo → partito → coalizione)", {
        "coalizione_2022_id": "Coalizione elettorale 2022"}),
    "coalizioni": ("Coalizioni: elettorali 2022 e maggioranza/opposizione", {
        "tipo": "elettorale_2022 | governo", "ordine": "Ordine di visualizzazione"}),
    "governi": ("Governi della XIX legislatura", {}),
    "partiti_governo": ("Posizione dei partiti rispetto al governo nel tempo", {
        "governo_id": "Governo (file governi)", "ruolo": "maggioranza | opposizione"}),
    "gruppi_partiti": ("Corrispondenza gruppo (e componente del Misto) → partito, con date di validità", {}),
    "persone_partiti": ("Corrispondenza persona → partito (Misto del Senato, dalle schede ufficiali)", {}),
    "posizioni_gruppi": ("Posizione di ogni gruppo in ogni votazione", {}),
    "posizioni_partiti": ("Posizione di ogni partito in ogni votazione", {}),
    "posizioni_coalizioni": ("Posizione di ogni coalizione (due viste) in ogni votazione", {}),
    "statistiche_persone": ("Presenza e allineamento al gruppo per persona e ramo", {
        "n_votazioni": "Votazioni durante il mandato (nominali, per appello e segrete)",
        "n_presenze": "Presenze (favorevole, contrario, astenuto, non votante, presidente, voto segreto)",
        "n_assenze": "Assenze", "n_missioni": "Missioni",
        "pct_presenza": "Presenza % = presenze / (votazioni − missioni)",
        "pct_presenza_missioni_assenze": "Presenza % su tutte le votazioni = presenze / votazioni (missioni contate come non presenza)",
        "pct_missioni": "Votazioni in missione % = missioni / votazioni",
        "n_votazioni_allineamento": "Voti F/C/A con una posizione F/C/A del gruppo",
        "n_voti_diversi_gruppo": "Voti diversi dal proprio gruppo",
        "pct_allineamento_gruppo": "Allineamento al gruppo %"}),
    "presenze_mensili": ("Presenza per persona, ramo e mese, con la formula e i voti di statistiche_persone: la somma "
                         "dei mesi dà i totali del ramo; nessuna riga per i mesi senza votazioni contate", {
        "mese": "Mese (AAAA-MM)", "n_votazioni": "Votazioni del mese durante il mandato (nominali, per appello e segrete)",
        "n_presenze": "Presenze (favorevole, contrario, astenuto, non votante, presidente, voto segreto)",
        "n_assenze": "Assenze", "n_missioni": "Missioni",
        "pct_presenza": "Presenza % = presenze / (votazioni − missioni); vuota se nel mese tutte le votazioni sono missioni"}),
    "composizione_rami": ("Seggi di ogni ramo alla data di aggiornamento (pagina iniziale e pagine di ramo)", {
        "alla_data": "Data della composizione", "in_carica": "Parlamentari in carica",
        "seggi_totali": "Seggi elettivi (Costituzione, artt. 56-57) più i parlamentari non elettivi in carica",
        "seggi_vacanti": "Seggi elettivi meno i parlamentari elettivi in carica",
        "vacanti_dal": "Giorno successivo alla fine dell'ultimo mandato non sostituito, ricavato dai mandati ufficiali "
                       "(metodologia, §Seggi); vuoto senza seggi vacanti o se non ricavabile",
        "vacanti_fonte_uri": "Mandati conclusi dei seggi vacanti, separati da \" | \""}),
    "seggi_gruppi": ("Seggi di ogni gruppo alla data di aggiornamento", {"alla_data": "Data della composizione",
                                                                       "seggi": "Parlamentari in carica nel gruppo"}),
    "composizione_rami_date": ("Seggi di ogni ramo dopo le elezioni 2022 (prima data con adesioni ai gruppi nelle fonti) "
                               "e alla data di aggiornamento, ricostruiti dalle adesioni e dai mandati con date", {
        "data": "Data della composizione (AAAA-MM-GG)",
        "riferimento": "elezioni_2022 (prima data con adesioni ai gruppi nelle fonti) | oggi (data di aggiornamento)",
        "in_carica": "Parlamentari in carica alla data",
        "seggi_totali": "Seggi elettivi (Costituzione, artt. 56-57) più i parlamentari non elettivi in carica alla data",
        "seggi_vacanti": "Seggi elettivi meno i parlamentari elettivi in carica alla data",
        "senza_gruppo": "Parlamentari in carica alla data senza adesione a un gruppo nella fonte (periodi_senza_gruppo); "
                        "seggi dei gruppi + senza_gruppo + seggi_vacanti = seggi_totali"}),
    "composizione_gruppi_date": ("Seggi di ogni gruppo dopo le elezioni 2022 e alla data di aggiornamento, dalle adesioni "
                                 "con date (nel giorno di un cambio vale il nuovo gruppo)", {
        "data": "Data della composizione (AAAA-MM-GG)",
        "riferimento": "elezioni_2022 (prima data con adesioni ai gruppi nelle fonti) | oggi (data di aggiornamento)",
        "nome": "Denominazione ufficiale del gruppo in vigore alla data (file gruppi_denominazioni)",
        "sigla": "Sigla ufficiale del gruppo in vigore alla data",
        "seggi": "Parlamentari in carica nel gruppo alla data"}),
    "kpi_rami": ("Numeri della pagina iniziale per ramo e per il Parlamento", {
        "n_votazioni": "Tutte le votazioni del dataset, comprese verifiche del numero legale e controprove (e le "
                       "votazioni con voti da Openpolis, escluse dal file votazioni)",
        "n_votazioni_aula": "Votazioni in aula: n_votazioni meno verifiche del numero legale e controprove "
                            "(etichetta sul sito: «votazioni svolte»)",
        "n_votazioni_principali": "Votazioni principali (D-39)",
        "n_fiducie": "Questioni di fiducia principali (etichetta sul sito: «votazioni su questioni di fiducia»)",
        "n_leggi": "Leggi con numero di legge pubblicato (etichetta sul sito: «leggi approvate e pubblicate»)",
        "n_leggi_conversione": "Leggi di conversione con numero di legge pubblicato (etichetta sul sito: «decreti legge "
                               "convertiti», tra le leggi approvate)",
        "presenza_mediana": "Mediana della presenza % dei parlamentari (etichetta sul sito: «presenza mediana»)",
        "n_persone_presenza": "Parlamentari con presenza calcolata"}),
    "coesione": ("Coesione media (Agreement Index) di gruppi, partiti e coalizioni, come sul sito (ricalcolabile da "
                 "posizioni_*)", {
        "soggetto_tipo": "gruppo | partito | coalizione", "soggetto_id": "Identificativo del soggetto",
        "media_tutte": "Media su tutte le votazioni in cui è calcolata", "n_votazioni_tutte": "Votazioni della media",
        "media_principali": "Media sulle votazioni principali", "n_votazioni_principali": "Votazioni principali della media"}),
    "persone_partiti_periodi": ("Periodi consecutivi di ogni persona nello stesso partito, dal primo all'ultimo giorno "
                                "di voto (come nei profili del sito; ricalcolabile da voti e corrispondenze)", {
        "dal": "Primo giorno di voto del periodo", "al": "Ultimo giorno di voto del periodo",
        "n_voti": "Voti del periodo"}),
    "soglie": ("Soglie delle posizioni di gruppo e della verifica delle anomalie (metodologia, §Posizione di un gruppo e "
               "§Errori)", {"soglia": "maggioranza_gruppo | divario_diviso | presenza_gruppo | anomalie_fonte",
                            "valore": "Valore (quota tra 0 e 1)"}),
    "profili_tema": ("Profilo per tema (solo righe con almeno una votazione)", {
        "soggetto_tipo": "persona | gruppo | partito | coalizione", "soggetto_id": "Identificativo del soggetto",
        "solo_principali": "Calcolato sulle sole votazioni principali", "n_votazioni": "Votazioni del calcolo",
        "pct_favorevole": "% favorevole", "pct_contrario": "% contrario", "pct_astenuto": "% astenuto",
        "pct_assente": "% assente", "pct_non_votante": "% \"Presenti, non hanno votato\"",
        "pct_diviso": "% diviso (vuoto per le persone)",
        "n_votazioni_maggioranza": "Votazioni con posizione netta del soggetto e della maggioranza di governo",
        "pct_con_maggioranza_governo": "% con la stessa posizione della maggioranza di governo"}),
    "affinita": ("Affinità tra gruppi e tra partiti (entrambi gli ordini della coppia)", {
        "soggetto_tipo": "gruppo | partito", "a_id": "Primo soggetto", "b_id": "Secondo soggetto",
        "tema_id": "Tema; vuoto = tutti i temi", "n_votazioni": "Votazioni con posizione netta di entrambi",
        "pct_concordanza": "% di votazioni con la stessa posizione"}),
    "votazioni_mancanti_fonte": ("Votazioni che risultano svolte ma sono assenti dai dati ufficiali (solo campi "
                                 "ufficiali o del progetto)", {
        "seduta": "Numero della seduta", "rilevata_da": "Come è stata rilevata: openpolis | dump | numerazione",
        "rilevata_il": "Data della rilevazione"}),
    "anomalie_fonte": ("Votazioni in cui i totali ufficiali non coincidono con i voti individuali pubblicati dalla "
                       "stessa fonte", {
        "favorevoli_ufficiali": "Favorevoli (totale ufficiale)", "contrari_ufficiali": "Contrari (totale ufficiale)",
        "astenuti_ufficiali": "Astenuti (totale ufficiale)",
        "favorevoli_voti_individuali": "Favorevoli contati sui voti individuali pubblicati",
        "contrari_voti_individuali": "Contrari contati sui voti individuali pubblicati",
        "astenuti_voti_individuali": "Astenuti contati sui voti individuali pubblicati"}),
    "commissioni_temi": ("Temi possibili per ogni commissione del Senato (elenco della redazione)", {
        "commissione_nome": "Commissione come pubblicata", "temi_candidati": "Temi possibili",
        "corrispondenza": "Corrispondenza tra denominazione e temi", "n_provvedimenti_con_voti":
        "Provvedimenti con votazioni assegnati alla commissione"}),
    "fiducie_da_resoconto": ("Votazioni del Senato classificate come questione di fiducia dal resoconto stenografico "
                             "ufficiale", {"fonte_uri": "Resoconto stenografico ufficiale",
                                           "verificato_il": "Data della verifica della redazione"}),
    "correzioni_nomi": ("Grafia dei cognomi con l'accento al posto dell'apostrofo (metodologia §Nomi dei "
                        "parlamentari)", {"campo": "Campo corretto", "valore_fonte": "Valore pubblicato dalla fonte",
                                          "valore_corretto": "Valore mostrato", "fonte": "Fonte della grafia"}),
    "sensibilita_soglie": ("Quanto contano le soglie: posizioni di gruppo ricalcolate cambiando una soglia alla volta "
                           "(metodologia, §Posizione di un gruppo)", {
        "variante": "Soglia cambiata", "gruppo": "Gruppo (TOTALE = tutto il ramo)", "posizioni": "Posizioni calcolate",
        "cambiate": "Posizioni cambiate", "pct_cambiate": "% di posizioni cambiate",
        "allineamento_base": "Allineamento medio con le soglie della metodologia",
        "allineamento_variante": "Allineamento medio con la variante", "allineamento_delta": "Differenza in punti",
        "affinita_coppie": "Coppie di gruppi confrontate", "affinita_delta_medio": "Differenza media dell'affinità in punti",
        "affinita_delta_max": "Differenza massima dell'affinità in punti"}),
    "mozioni": ("Mozioni votate (sezione a parte): atto di indirizzo al Governo, non è una legge", {
        "mozione_id": "Identificativo della mozione", "titolo_fonte_uri": "Fonte del titolo",
        "primo_firmatario": "Primo firmatario come pubblicato (Camera: ocd:primo_firmatario; Senato: scheda della mozione "
                            "pubblicata da dati.camera.it, perché dati.senato.it non indica il primo firmatario)",
        "primo_firmatario_persona_id": "Persona del primo firmatario (solo Camera)",
        "primo_firmatario_fonte_uri": "Fonte del primo firmatario",
        "motivo_primo_firmatario": "Perché il primo firmatario manca", "testo_uri": "Link al testo",
        "atti_fonte_uri": "URI degli atti della fonte, separati da \" | \""}),
    "mozioni_votazioni": ("Votazioni di ogni mozione", {"mozione_id": "Mozione (file mozioni)"}),
    "mozioni_firmatari_senato": ("Firmatari delle mozioni del Senato come pubblicati da dati.senato.it", {
        "mozione_id": "Mozione (file mozioni)", "atto_uri": "URI dell'atto del Senato",
        "data_presentazione": "Data di presentazione", "firmatario": "Firmatario come pubblicato",
        "senatore_uri": "URI del senatore"}),
}


# Perimetro di ogni file per manifest.json (U1, D-92 (g)): solo fatti, nessuna valutazione.
_SOLO_UFFICIALI = ("Solo votazioni da fonti ufficiali: escluse le 5 votazioni assenti dai dati ufficiali con voti da "
                   "Openpolis (elenco in votazioni_mancanti_fonte)")
_METRICHE_SITO = ("Valori del sito: comprendono anche le 5 votazioni assenti dai dati ufficiali con voti da Openpolis "
                  "(elenco in votazioni_mancanti_fonte)")
_REDAZIONE = "Scelte della redazione su dati ufficiali, con la fonte di ogni riga"
PERIMETRO: dict[str, str] = {
    "votazioni": _SOLO_UFFICIALI + "; comprese le verifiche del numero legale e le controprove (colonna "
                 "esclusa_dal_conteggio), che non contano tra le votazioni svolte né nelle metriche",
    "voti": _SOLO_UFFICIALI + "; comprese le controprove; le verifiche del numero legale non hanno voti individuali",
    **{t: _SOLO_UFFICIALI for t in ("voti_non_attribuiti", "votazioni_documenti", "votazioni_temi", "votazioni_senza_tema",
                                    "votazioni_principali", "note_anomalie", "posizioni_gruppi", "posizioni_partiti",
                                    "posizioni_coalizioni", "anomalie_fonte", "mozioni_votazioni")},
    "votazioni_atti": "Collegamenti votazione → atto da fonti ufficiali; per le 5 votazioni assenti dai dati ufficiali, "
                      "il collegamento all'atto ufficiale registrato dalla redazione (metodo decisione_documentata)",
    **{t: _METRICHE_SITO for t in ("statistiche_persone", "presenze_mensili", "profili_tema", "affinita",
                                   "temi_tipi_votazione", "kpi_rami", "coesione", "persone_partiti_periodi")},
    **{t: _REDAZIONE for t in ("partiti", "coalizioni", "governi", "partiti_governo", "gruppi_partiti", "persone_partiti",
                               "commissioni_temi", "correzioni_nomi", "schede", "fiducie_da_resoconto")},
}
PERIMETRO_PREDEFINITO = "Dati da fonti ufficiali (Camera dei deputati, Senato della Repubblica), XIX legislatura"
ALTRI_FILE = {"README.md": ("Descrizione del dataset e dizionario dei campi", "Tutti i file del dataset"),
              "LICENSE.txt": ("Licenza del dataset (CC BY-SA 4.0) e attribuzione richiesta", "Tutti i file del dataset")}


def voce_manifest(file: str, colonne: dict[str, list[str]]) -> dict:
    """descrizione, perimetro e colonne (nome e significato) di un file del dataset, per manifest.json."""
    if file in ALTRI_FILE:
        d, p = ALTRI_FILE[file]
        return {"descrizione": d, "perimetro": p, "colonne": []}
    t = _tabella(file)
    cols = next((cs for f, cs in colonne.items() if _tabella(f) == t), [])
    if t == "voti":
        cols = [c for c in cols if c not in ("ramo", "anno")]
    return {"descrizione": DIZIONARIO.get(t, ("", {}))[0] or None, "perimetro": PERIMETRO.get(t, PERIMETRO_PREDEFINITO),
            "colonne": [{"nome": c, "significato": descrizione(t, c)} for c in cols]}


def descrizione(tabella: str, colonna: str) -> str | None:
    specifiche = DIZIONARIO.get(tabella, ("", {}))[1]
    return specifiche.get(colonna) or COMUNI.get(colonna)


def _data(d) -> str:
    return f"{d:%d/%m/%Y}" if d else "Dato non disponibile"


def _tabella(file: str) -> str:
    return "voti" if file.startswith("voti/") else file.rsplit(".", 1)[0]


def readme(ctx, manifest: list[dict], colonne: dict[str, list[str]], op: dict) -> str:
    righe_per = {}
    for v in manifest:
        righe_per.setdefault(_tabella(v["file"]), 0)
        if v["file"].endswith(".parquet") and v["righe"] is not None:
            righe_per[_tabella(v["file"])] += v["righe"]
    cols_per = {}
    for f, cs in colonne.items():
        cols_per.setdefault(_tabella(f), cs)
    l = [
        f"# {config.PROGETTO_NOME} – dataset della XIX legislatura", "",
        "Voti, votazioni, parlamentari, gruppi e partiti di Camera e Senato nella XIX legislatura, con le metriche "
        "pubblicate sul sito. Formule e regole: pagina Metodologia del sito.", "",
        f"- Dati aggiornati al {_data(ctx.aggiornato_il)}; ultima votazione: Camera "
        f"{_data(ctx.ultimo_dato['camera'])}, Senato {_data(ctx.ultimo_dato['senato'])}.",
        f"- Controlli di qualità superati: run `{ctx.run_id}`.",
        "- Licenza CC BY-SA 4.0 (LICENSE.txt). Fonti: Camera dei Deputati, dati CC BY-SA 4.0; Senato della Repubblica, "
        "dati CC BY 3.0.",
        "- Elenco dei file con righe, dimensione e sha256: `manifest.json`.", "",
        "## Solo dati da fonti ufficiali", "",
        f"Il dataset contiene solo dati pubblicati da Camera e Senato. Sono escluse {op['n_votazioni']} votazioni "
        f"({op['per_ramo']['camera']['votazioni']} della Camera e {op['per_ramo']['senato']['votazioni']} del Senato) "
        f"assenti dai dati ufficiali, i cui {op['n_voti']} voti individuali sul sito vengono da Openpolis "
        "(licenza non compatibile con questo dataset). Per queste votazioni non ci sono righe in votazioni, voti, "
        "posizioni, temi, votazioni principali e note; restano nell'elenco `votazioni_mancanti_fonte` e, in "
        "`votazioni_atti`, il collegamento all'atto ufficiale registrato dalla redazione (metodo "
        "`decisione_documentata`). "
        "Le metriche e i conteggi aggregati (`statistiche_persone`, `presenze_mensili`, `profili_tema`, `affinita`, "
        "`temi_tipi_votazione`, `kpi_rami`) sono quelli del sito e comprendono anche queste votazioni e i loro voti.", "",
        "La redazione ha verificato i totali di ciascuna sul resoconto stenografico ufficiale della seduta.", "",
        "| Votazione | Ramo | Data | Voti esclusi | Resoconto stenografico ufficiale |", "|---|---|---|---|---|",
        *[f"| `{v['id']}` | {v['ramo']} | {_data(v['data'])} | {v['voti']} | {v['resoconto'] or 'Dato non disponibile'} |"
          for v in op["votazioni"]],
        "",
        "## Limiti dei dati", "",
        f"- Votazioni assenti dai dati ufficiali: `votazioni_mancanti_fonte` ({righe_per.get('votazioni_mancanti_fonte', 0)} righe).",
        f"- Votazioni con totali ufficiali diversi dai voti individuali pubblicati: `anomalie_fonte` "
        f"({righe_per.get('anomalie_fonte', 0)} righe), dati riportati come pubblicati.",
        "- Voti segreti: la fonte pubblica chi ha partecipato, non come ha votato (`espressione = voto_segreto`).",
        "- Le votazioni per alzata di mano non sono nei dati aperti di Camera e Senato.",
        "- Verifiche del numero legale e controprove: sono nel file `votazioni` con `esclusa_dal_conteggio` vero e non "
        "contano tra le votazioni svolte né nelle metriche; le controprove hanno i voti individuali in `voti`, le "
        "verifiche del numero legale no.", "",
        "## Scelte della redazione", "",
        "Partiti, coalizioni e corrispondenze gruppo → partito (`partiti`, `coalizioni`, `partiti_governo`, "
        "`gruppi_partiti`, `persone_partiti`), temi possibili delle commissioni (`commissioni_temi`) e correzioni dei "
        "nomi (`correzioni_nomi`) sono scelte della redazione su dati ufficiali, con la fonte di ogni riga. Nei temi "
        "(`provvedimenti_temi`) il metodo `override` indica un tema scelto dalla redazione.", "",
        "## File", "", "| File | Righe | Contenuto |", "|---|---|---|",
    ]
    for t, (descr, _) in DIZIONARIO.items():
        if t in righe_per:
            formato = "Parquet (`voti/ramo=…/anno=…/*.parquet`)" if t == "voti" else f"`{t}.csv`, `{t}.parquet`"
            n = f"{righe_per[t]:,}".replace(",", ".")
            l.append(f"| {formato} | {n} | {descr} |")
    l += ["", "## Dizionario dei campi", ""]
    for t, (descr, _) in DIZIONARIO.items():
        if t not in cols_per:
            continue
        l += [f"### {t}", "", descr + ".", "", "| Campo | Descrizione |", "|---|---|"]
        if t == "voti":
            l.append("| ramo, anno | Partizione (nome della cartella) |")
        for c in cols_per[t]:
            l.append(f"| `{c}` | {descrizione(t, c)} |")
        l.append("")
    return "\n".join(l) + "\n"
