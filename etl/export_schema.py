"""Schema dei JSON del sito (prompt S2-06, contratto con il frontend: docs/02_MODELLO_DATI.md, §Export per il sito).

Ogni file si valida qui prima di essere scritto: se non rispetta lo schema lo step `export` fallisce. I tipi TypeScript
equivalenti sono in web/src/types/data.ts (stessi nomi di modelli e campi; il test `test_export.py` li confronta).

Regole comuni:
- ogni file ha `fonte`, `aggiornato_il`, `ultimo_dato` e `run_controlli` (D-54);
- un dato mancante è `null` con il campo `motivo` accanto (mai 0): `ConMotivo` lo verifica per i campi elencati in
  `_campi_motivati`;
- nessun colore: solo id (partito, coalizione, gruppo, posizione), che il sito risolve con web/design-tokens.css.
"""

from __future__ import annotations

from datetime import date
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, model_validator

SCHEMA_VERSIONE = 1

Ramo = Literal["camera", "senato"]
RamoMetrica = Literal["camera", "senato", "parlamento"]
Posizione = Literal["favorevole", "contrario", "astenuto", "diviso", "assente", "non_votante"]
Espressione = Literal["favorevole", "contrario", "astenuto", "non_votante", "assente", "missione", "presidente",
                      "voto_segreto"]
Motivo = Literal["presidenza_assemblea", "tutti_in_missione", "nessun_gruppo_registrato", "misto_nessuna_componente",
                 "dato_non_disponibile", "voto_segreto", "nessuna_posizione_calcolata", "fonte_non_raggiungibile",
                 "primo_firmatario_non_indicato_dalla_fonte", "numero_non_riconosciuto", "atto_non_caricato",
                 "nessun_riferimento_all_atto", "nessuna_votazione", "solo_missioni"]
# perché una votazione non ha titolo_breve (U1, D-92 (c))
MotivoTitolo = Literal["provvedimento_senza_titolo", "nessun_atto_collegato", "piu_atti_collegati", "atto_senza_titolo"]


class Modello(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConMotivo(Modello):
    """Se uno dei campi elencati nel modello Python (`_campi_motivati`) è null, `motivo` dice perché."""
    _campi_motivati: ClassVar[tuple[str, ...]] = ()
    motivo: Motivo | None = None

    @model_validator(mode="after")
    def _motivo_se_null(self):
        if self.motivo is None and any(getattr(self, c) is None for c in self._campi_motivati):
            raise ValueError(f"{type(self).__name__}: valore null senza motivo ({', '.join(self._campi_motivati)})")
        return self


# ---------- Comuni ------------------------------------------------------------------------------------------------

class Fonte(Modello):
    id: str
    nome: str
    url: str | None
    licenza: str | None


class UltimoDato(Modello):
    camera: date | None
    senato: date | None


class Busta(Modello):
    schema_versione: int
    fonte: list[Fonte]
    aggiornato_il: date
    ultimo_dato: UltimoDato
    run_controlli: str


class VotazioniEscluse(Modello):
    """Votazioni escluse da una metrica e perché (per ramo)."""
    ramo: RamoMetrica
    motivo: Literal["verifica_numero_legale", "controprova", "voto_segreto", "senza_tema", "assente_dalla_fonte"]
    n_votazioni: int
    escluse_da: str


class PosizioneSoggetto(ConMotivo):
    """Riga di posizione_gruppo / posizione_partito / posizione_coalizione."""
    _campi_motivati = ("posizione",)
    soggetto_id: str
    n_membri: int
    favorevoli: int
    contrari: int
    astenuti: int
    non_votanti: int
    assenti: int
    missione: int
    posizione: Posizione | None
    agreement_index: float | None


class Coesione(ConMotivo):
    """Media dell'Agreement Index (doc 04, §Coesione) sulle votazioni con almeno un voto F/C/A."""
    _campi_motivati = ("media_tutte",)
    ramo: RamoMetrica
    media_tutte: float | None
    n_votazioni_tutte: int
    media_principali: float | None
    n_votazioni_principali: int


class Profilo(Modello):
    """Riga di profilo_tema (solo righe con n_votazioni > 0: una riga mancante è "Dato non disponibile")."""
    soggetto_tipo: Literal["persona", "gruppo", "partito", "coalizione"]
    soggetto_id: str
    ramo: RamoMetrica
    tema_id: str
    solo_principali: bool
    n_votazioni: int
    pct_favorevole: float
    pct_contrario: float
    pct_astenuto: float
    pct_assente: float
    pct_non_votante: float
    pct_diviso: float | None
    n_votazioni_maggioranza: int
    pct_con_maggioranza_governo: float | None


class Affinita(Modello):
    """Coppia (a_id <= b_id: la matrice è simmetrica, doc 04); tema_id null = tutti i temi."""
    soggetto_tipo: Literal["gruppo", "partito"]
    a_id: str
    b_id: str
    ramo: RamoMetrica
    tema_id: str | None
    n_votazioni: int
    pct_concordanza: float


class Collegamento(ConMotivo):
    """Riga di votazione_atto (D-56, D-57, D-69): il metodo c'è sempre; testo_pubblico per i metodi che lo richiedono."""
    _campi_motivati = ()
    atto_uri: str
    atto_id: str | None
    metodo: Literal["fonte", "numero_oggetto", "decisione_documentata"]
    motivo_non_collegato: str | None
    testo_pubblico: str | None


class Documento(Modello):
    """votazione_documento (D-70)."""
    documento_id: str
    numero_romano: str
    numero: str
    tipo_documento: str | None
    titolo: str | None
    metodo: Literal["fonte", "numero_oggetto"]
    fonte_uri: str | None


class VotazioneTema(Modello):
    """Votazione nei file dei temi (temi/<id>.json): i campi di VotazioneBreve senza il titolo, che per costruzione è
    il titolo del provvedimento del gruppo (`ProvvedimentoTema.provvedimento.titolo`); ripeterlo su ogni votazione
    porterebbe il file più grande oltre config.EXPORT_MAX_BYTE."""
    id: str
    ramo: Ramo
    data: date
    seduta: int | None
    numero: int | None
    oggetto: str
    tipo: str
    modalita: Literal["nominale", "segreta", "alzata_di_mano", "appello"]
    voto_segreto: bool
    esito: Literal["approvata", "respinta"] | None
    presenti: int | None
    votanti: int | None
    favorevoli: int | None
    contrari: int | None
    astenuti: int | None
    is_principale: bool
    categoria: str | None
    sezione: Literal["mozione", "immunita"] | None
    provvedimento_id: str | None
    tema_id: str | None
    fonte: str
    fonte_uri: str
    nota_anomalia: str | None
    #: oggetto ufficiale senza le formule procedurali di config.TESTO_BREVE_FORMULE (etl/testo_breve.py); l'oggetto
    #: intero resta in `oggetto`
    oggetto_breve: str


class VotazioneBreve(VotazioneTema):
    #: titolo ufficiale del provvedimento (principali: regola di D-71; altre: titolo dell'atto collegato dalla fonte,
    #: o dell'ultima lettura se gli atti collegati hanno lo stesso id del Senato); null con motivo_titolo_breve
    titolo_breve: str | None
    titolo_breve_fonte_uri: str | None
    motivo_titolo_breve: MotivoTitolo | None

    @model_validator(mode="after")
    def _motivo_titolo(self):
        if (self.titolo_breve is None) != (self.motivo_titolo_breve is not None):
            raise ValueError(f"VotazioneBreve {self.id}: titolo_breve e motivo_titolo_breve incoerenti")
        return self


class AttoProvvedimento(Modello):
    atto_id: str | None
    atto_uri: str | None
    ramo: Ramo | None
    numero: str | None
    titolo: str | None
    tipo: str | None
    data_presentazione: date | None
    stato: str | None
    legge_numero: str | None
    legge_data: date | None
    url_normattiva: str | None
    fonte_uri: str | None
    motivo_non_collegato: str | None


class Scheda(Modello):
    titolo_chiaro: str
    cosa_prevede: str
    contesto: str | None
    aggiornata_il: date | None


class TappaPercorso(Modello):
    votazione_id: str
    ramo: Ramo
    data: date
    tipo: str
    categoria: str
    esito: Literal["approvata", "respinta"] | None
    fonte: str


class Provvedimento(ConMotivo):
    _campi_motivati = ("titolo",)
    id: str
    tipo: Literal["ddl", "mozione", "documento", "fiducia_governo"]
    titolo: str | None
    titolo_fonte_uri: str | None
    tema_id: str | None
    tema_secondario_id: str | None
    metodo_tema: str | None
    motivo_senza_tema: str | None
    atti: list[AttoProvvedimento]
    documento: Documento | None
    scheda: Scheda | None
    percorso: list[TappaPercorso]


class AttoBreve(Modello):
    """Atto del provvedimento nelle liste (tema, indice): numero e link; titolo e stato sono nella pagina della votazione."""
    atto_id: str | None
    ramo: Ramo | None
    numero: str | None
    fonte_uri: str | None
    motivo_non_collegato: str | None


class ProvvedimentoBreve(ConMotivo):
    _campi_motivati = ("titolo",)
    id: str
    tipo: Literal["ddl", "mozione", "documento", "fiducia_governo"]
    titolo: str | None
    titolo_fonte_uri: str | None
    tema_id: str | None
    tema_secondario_id: str | None
    metodo_tema: str | None
    motivo_senza_tema: str | None
    atti: list[AttoBreve]
    documento: Documento | None
    scheda: Scheda | None


class Voto(Modello):
    persona_id: str
    espressione: Espressione
    gruppo_id: str | None
    stato_gruppo: Literal["registrato", "nessun_gruppo_registrato"]
    partito_id: str | None
    stato_partito: Literal["partito", "misto_nessuna_componente"] | None
    presidente_turno: bool | None


# ---------- File ----------------------------------------------------------------------------------------------------

class Conteggi(Modello):
    ramo: RamoMetrica
    n_votazioni: int
    n_votazioni_principali: int
    n_provvedimenti_principali: int
    n_votazioni_mozioni: int
    n_votazioni_immunita: int
    n_voti: int
    n_persone: int


class VotazioneOpenpolis(Modello):
    votazione_id: str
    ramo: Ramo
    data: date
    n_voti: int
    fonte_uri: str
    nota_anomalia: str | None


class FirmeRitirate(Modello):
    """Firme dei progetti di legge con una data di ritiro nella fonte, per ramo (D-125): non contano nel profilo e restano
    nel dataset aperto (`firme`) con la data del ritiro. Numeri della Metodologia, «Firme ritirate»."""
    ramo: Literal["camera", "senato"]
    n: int
    n_primo_firmatario: int
    n_cofirmatario: int


class Meta(Busta):
    # Data dell'ultimo aggiornamento riuscito delle votazioni per ramo (sync_log, procedura notturna D-131): se una
    # fonte non risponde restano i dati precedenti con la loro data. None se il ramo non è mai stato caricato; il campo
    # manca negli export precedenti a PIPE (12/11/2026).
    aggiornato_il_ramo: dict[str, date | None] | None = None
    # Parametri della procedura notturna (config.NOTTE_*), letti dalla Metodologia («Come si aggiornano i dati»).
    aggiornamento: dict[str, int] | None = None
    conteggi: list[Conteggi]
    firme_ritirate: list[FirmeRitirate]
    votazioni_escluse: list[VotazioniEscluse]
    votazioni_openpolis: list[VotazioneOpenpolis]
    n_votazioni_mancanti_fonte: dict[str, int]
    n_anomalie_fonte: dict[str, int]
    soglie: dict[str, float]


class Kpi(ConMotivo):
    _campi_motivati = ("presenza_mediana",)
    ramo: RamoMetrica
    n_votazioni: int
    n_votazioni_aula: int
    n_votazioni_principali: int
    n_fiducie: int
    n_leggi: int
    n_leggi_conversione: int
    presenza_mediana: float | None
    etichette: dict[str, str]
    n_persone_presenza: int


class Seggi(Modello):
    gruppo_id: str
    nome: str
    sigla: str | None
    seggi: int


class SeggiAllaData(Modello):
    """Seggi di un gruppo a una data: nome e sigla della denominazione in vigore alla data; nome breve con la regola
    di D-89 (c) applicata a quella sigla."""
    gruppo_id: str
    nome: str
    sigla: str | None
    nome_breve: str | None
    seggi: int


class Composizione(ConMotivo):
    """Seggi del ramo (D-38): seggi_totali = seggi elettivi (config.SEGGI_ELETTIVI) + parlamentari non elettivi in carica;
    seggi_vacanti = seggi elettivi − parlamentari elettivi in carica; vacanti_dal = giorno successivo all'ultimo giorno
    con più seggi elettivi occupati di oggi (dai mandati ufficiali), null senza seggi vacanti o se non ricavabile.
    senza_gruppo: parlamentari in carica senza adesione aperta nella fonte (D-155), con il periodo di D-35 se documentato;
    seggi dei gruppi + senza_gruppo = in_carica."""
    ramo: Ramo
    alla_data: date
    in_carica: int
    seggi_totali: int
    seggi_vacanti: int
    vacanti_dal: date | None
    vacanti_fonte_uri: list[str]
    senza_gruppo: list[SenzaGruppo]
    gruppi: list[Seggi]

    @model_validator(mode="after")
    def _data_dei_vacanti(self):
        if self.seggi_vacanti > 0 and self.vacanti_dal is None and self.motivo is None:
            raise ValueError("Composizione: seggi vacanti senza data e senza motivo")
        if sum(g.seggi for g in self.gruppi) + len(self.senza_gruppo) != self.in_carica:
            raise ValueError(f"Composizione {self.ramo}: seggi dei gruppi + senza gruppo diversi dai parlamentari in carica")
        return self


class SenzaGruppo(ConMotivo):
    """Parlamentare in carica alla data senza adesione a un gruppo nella fonte: periodo documentato di D-35 (fonte_uri
    della scheda ufficiale) o, se non documentato, motivo `dato_non_disponibile`."""
    _campi_motivati = ("fonte_uri",)
    persona_id: str
    fonte_uri: str | None


Composizione.model_rebuild()  # senza_gruppo usa SenzaGruppo, definito dopo (tipi TypeScript, D-161)


class ComposizioneAllaData(Modello):
    """Composizione di un ramo a una data (D-92 (b)), ricostruita dalle adesioni e dai mandati con date; stesse formule
    di Composizione per seggi totali e vacanti (D-38). Gruppi con nome e sigla della denominazione in vigore alla data.
    Somma dei seggi dei gruppi + persone senza gruppo + seggi vacanti = seggi_totali (test)."""
    ramo: Ramo
    alla_data: date
    in_carica: int
    seggi_totali: int
    seggi_vacanti: int
    senza_gruppo: list[SenzaGruppo]
    gruppi: list[SeggiAllaData]

    @model_validator(mode="after")
    def _somma(self):
        if sum(g.seggi for g in self.gruppi) + len(self.senza_gruppo) + self.seggi_vacanti != self.seggi_totali:
            raise ValueError(f"ComposizioneAllaData {self.ramo} {self.alla_data}: la somma dei seggi non torna")
        return self


class CellaHeatmap(Modello):
    tema_id: str
    coalizione_id: str
    ramo: RamoMetrica
    n_votazioni: int
    pct_favorevole: float


class Home(Busta):
    kpi: list[Kpi]
    composizione: list[Composizione]
    #: «Gruppi dopo le elezioni 2022» (D-92 (b)): composizione alla prima data con adesioni ai gruppi (config)
    composizione_2022: list[ComposizioneAllaData]
    heatmap: list[CellaHeatmap]
    ultime_principali: list[VotazioneBreve]


class Tema(Modello):
    id: str
    nome: str
    descrizione: str | None


class PosizioniVotazione(Modello):
    """Posizione di ogni gruppo e partito su una votazione (null = non calcolata, il motivo è nella pagina della votazione)."""
    gruppi: dict[str, Posizione | None]
    partiti: dict[str, Posizione | None]


class PosizioniTema(Busta):
    tema_id: str
    posizioni: dict[str, PosizioniVotazione]


class ProvvedimentoTema(ConMotivo):
    _campi_motivati = ("provvedimento",)
    provvedimento: ProvvedimentoBreve | None
    votazioni: list[VotazioneTema]


class PaginaTema(Busta):
    tema: Tema
    n_votazioni_tema: dict[str, int]
    n_votazioni_principali_tema: dict[str, int]
    # ramo -> tipo di votazione (classificazione_votazione.tipo; "principale" = votazione principale, tipo a sé) -> numero;
    # per ogni ramo la somma è n_votazioni_tema
    n_votazioni_tema_per_tipo: dict[str, dict[str, int]]
    provvedimenti: list[ProvvedimentoTema]
    profili: list[Profilo]
    votazioni_escluse: list[VotazioniEscluse]


class GruppoRamo(Modello):
    id: str
    nome: str
    sigla: str | None
    seggi: int
    coesione: Coesione


class PaginaRamo(Busta):
    ramo: Ramo
    composizione: Composizione
    kpi: Kpi
    gruppi: list[GruppoRamo]
    affinita: list[Affinita]
    votazioni_escluse: list[VotazioniEscluse]


class PeriodoGoverno(Modello):
    partito_id: str
    governo_id: str
    ruolo: Literal["maggioranza", "opposizione", "appoggio_esterno"]
    data_inizio: date
    data_fine: date | None
    fonte_uri: str | None


class PosizioneVotazione(ConMotivo):
    """Posizione del soggetto su una votazione principale."""
    _campi_motivati = ("posizione",)
    votazione_id: str
    posizione: Posizione | None
    agreement_index: float | None


class PaginaCoalizione(Busta):
    id: str
    nome: str
    tipo: Literal["elettorale_2022", "governo"]
    partiti: list[str]
    periodi_governo: list[PeriodoGoverno]
    coesione: list[Coesione]
    profili: list[Profilo]
    posizioni_principali: list[PosizioneVotazione]
    votazioni_escluse: list[VotazioniEscluse]


class Membro(Modello):
    persona_id: str
    ramo: Ramo
    dal: date
    al: date
    n_voti: int


class MappaGruppo(Modello):
    gruppo_id: str
    componente: str | None
    data_inizio: date
    data_fine: date | None
    fonte_uri: str


class PeriodoInParlamento(Modello):
    """Dal primo all'ultimo giorno in cui il partito risulta in un ramo, dalle righe di mappa_gruppo_partito e
    mappa_persona_partito con stato 'partito' (D-165). al null = ancora presente alla data dei dati."""
    ramo: Literal["camera", "senato", "parlamento"]
    dal: date
    al: date | None
    fonte_uri_dal: str
    fonte_uri_al: str | None
    #: vero se `dal` è dopo config.DATA_COMPOSIZIONE_2022 (27/10/2022): solo allora il sito scrive «In Parlamento dal»
    dopo_composizione_2022: bool


class PaginaPartito(Busta):
    id: str
    nome: str
    sigla: str | None
    #: nome breve scelto dalla redazione per le intestazioni strette (D-87); null = si usa il nome
    nome_breve: str | None
    coalizione_2022_id: str | None
    periodi_governo: list[PeriodoGoverno]
    gruppi: list[MappaGruppo]
    periodi_in_parlamento: list[PeriodoInParlamento]
    membri: list[Membro]
    coesione: list[Coesione]
    profili: list[Profilo]
    affinita: list[Affinita]
    posizioni_principali: list[PosizioneVotazione]
    votazioni_escluse: list[VotazioniEscluse]


class Denominazione(Modello):
    nome: str
    sigla: str | None
    data_inizio: date
    data_fine: date | None
    fonte_uri: str | None


class DenominazioneAllaData(Modello):
    """Nome del gruppo in un periodo (U2b, decisione della redazione del 07/11/2026). Senato: le denominazioni ufficiali con
    date (`origine` = "denominazione"). Camera: la fonte pubblica solo il nome attuale; i nomi precedenti sono quelli
    scritti nelle etichette ufficiali degli incarichi del gruppo (`origine` = "incarichi", fonte_uri = primo incarico con
    quel nome): un periodo inizia con il primo incarico registrato con quel nome e finisce il giorno prima del primo
    incarico con il nome successivo. Il nome attuale ufficiale vale alla data dei dati (data_inizio null se la fonte non
    pubblica quando è cominciato). Alla data d vale il periodo che contiene d; alla data dei dati, il nome attuale."""
    nome: str
    sigla: str | None
    data_inizio: date | None
    data_fine: date | None
    origine: Literal["denominazione", "incarichi", "attuale"]
    fonte_uri: str | None
    # nome breve leggibile (D-106): per il nome in vigore oggi quello di gruppi_nomi_brevi.csv; per un nome storico quello
    # di gruppi_nomi_brevi_2022.csv (stesso gruppo, stessa denominazione); null se non approvato (il sito usa il nome)
    nome_breve: str | None


class Adesione(Modello):
    persona_id: str
    gruppo_id: str
    componente: str | None
    data_inizio: date
    data_fine: date | None
    fonte_uri: str | None


class PercorsoMembro(Modello):
    """Percorso di una persona nel gruppo (D-100, U2b): solo date pubblicate nelle adesioni e nei mandati, nulla dedotto."""
    persona_id: str
    #: dall_inizio: in carica nel gruppo, nel gruppo dalla data della composizione 2022 (o dalla nascita del gruppo);
    #: entrato_dopo: in carica nel gruppo, entrato dopo; uscito: non più nel gruppo alla data dei dati
    blocco: Literal["dall_inizio", "entrato_dopo", "uscito"]
    #: inizio dell'ultimo periodo continuo nel gruppo (periodi contigui fusi)
    data_ingresso: date
    #: gruppo dello stesso ramo la cui adesione finisce il giorno dell'ingresso o il giorno prima; null se non c'è
    provenienza_gruppo_id: str | None
    #: fine dell'ultimo periodo nel gruppo (solo per chi è uscito)
    data_uscita: date | None
    #: gruppo dello stesso ramo la cui adesione inizia il giorno dell'uscita o il giorno dopo; null se non c'è
    destinazione_gruppo_id: str | None
    #: fine del mandato nel ramo, se cade il giorno dell'uscita o il giorno dopo e non c'è un gruppo di destinazione
    mandato_cessato_il: date | None
    fonte_uri: str | None


class PaginaGruppo(Busta):
    id: str
    ramo: Ramo
    nome: str
    sigla: str | None
    #: nome breve scelto dalla redazione per le intestazioni strette (D-87); null = si usa il nome
    nome_breve: str | None
    data_inizio: date | None
    data_fine: date | None
    fonte_uri: str | None
    denominazioni: list[Denominazione]
    seggi: int
    adesioni: list[Adesione]
    partiti: list[MappaGruppo]
    coesione: list[Coesione]
    profili: list[Profilo]
    affinita: list[Affinita]
    posizioni_principali: list[PosizioneVotazione]
    votazioni_escluse: list[VotazioniEscluse]
    #: membri (persona_id) alla data della composizione 2022 e alla data dei dati, in ordine alfabetico per cognome e
    #: nome (D-92 (b), D-94); elenco 2022 vuoto con il motivo per i gruppi senza membri a quella data
    membri_2022: list[str]
    membri_2022_alla_data: date
    motivo_membri_2022: Literal["gruppo_costituito_dopo_la_data", "nessun_membro_alla_data"] | None
    membri_oggi: list[str]
    membri_oggi_alla_data: date
    #: tutti i parlamentari passati dal gruppo, in tre blocchi, in ordine alfabetico per cognome e nome in ogni blocco
    #: (D-100); data di riferimento di «dall'inizio»: la più tarda tra membri_2022_alla_data e data_inizio del gruppo
    percorsi_membri: list[PercorsoMembro]
    #: nomi del gruppo nel tempo (U2b): per la composizione 2022 e per il nome alla data di una votazione
    denominazioni_alla_data: list[DenominazioneAllaData]
    #: membri alla data di riferimento di «dall'inizio» (la più tarda tra membri_2022_alla_data e data_inizio del gruppo):
    #: per i gruppi costituiti a inizio legislatura coincide con membri_2022 (U2b)
    seggi_costituzione: int
    seggi_costituzione_alla_data: date
    #: posizioni del gruppo su tutte le votazioni del ramo con una posizione calcolata (U2b): file a blocchi caricati solo
    #: su richiesta (gruppi/posizioni/<id>.json e votazioni/catalogo/<ramo>-NNN.json)
    file_posizioni_tutte: str | None
    n_posizioni_tutte: int

    @model_validator(mode="after")
    def _motivo_membri(self):
        if not self.membri_2022 and self.motivo_membri_2022 is None:
            raise ValueError(f"PaginaGruppo {self.id}: membri_2022 vuoto senza motivo")
        return self


class Mandato(Modello):
    id: str
    ramo: Ramo
    tipo: str | None
    data_inizio: date
    data_fine: date | None
    motivo_fine: str | None
    circoscrizione: str | None
    collegio: str | None
    sistema: str | None
    lista_elezione: str | None
    fonte_uri: str | None
    nota_anomalia: str | None


class Incarico(Modello):
    tipo: str
    organo: str
    ruolo: str | None
    data_inizio: date | None
    data_fine: date | None
    fonte_uri: str | None


class Periodo(Modello):
    ramo: Ramo
    data_inizio: date
    data_fine: date | None
    fonte_uri: str


class PartitoPeriodo(Modello):
    partito_id: str | None
    stato_partito: Literal["partito", "misto_nessuna_componente"]
    ramo: Ramo
    dal: date
    al: date
    n_voti: int


class Statistiche(ConMotivo):
    _campi_motivati = ("pct_presenza", "pct_allineamento_gruppo")
    ramo: RamoMetrica
    n_votazioni: int | None
    n_presenze: int | None
    n_assenze: int | None
    n_missioni: int | None
    pct_presenza: float | None
    pct_presenza_missioni_assenze: float | None  # presenza su tutte le votazioni (missioni come non presenza)
    pct_missioni: float | None  # missioni / votazioni del mandato (D-138 D)
    n_votazioni_allineamento: int | None
    n_voti_diversi_gruppo: int | None
    pct_allineamento_gruppo: float | None


class PresenzaMese(ConMotivo):
    """Presenza in un mese (AAAA-MM), stessa formula e stessi voti di Statistiche; la somma dei mesi dà i totali del ramo."""
    _campi_motivati = ("pct_presenza",)
    mese: str
    ramo: Ramo
    n_votazioni: int
    n_presenze: int
    n_assenze: int
    n_missioni: int
    pct_presenza: float | None


class VotoPrincipale(ConMotivo):
    _campi_motivati = ("posizione_gruppo",)
    votazione_id: str
    espressione: Espressione
    gruppo_id: str | None
    posizione_gruppo: Posizione | None
    diverso_dal_gruppo: bool | None


class AttoFirmato(Modello):
    atto_id: str
    ramo: Ramo
    numero: str | None
    titolo: str
    stato: str | None
    data_presentazione: date | None
    fonte_uri: str | None


class FotoLicenza(Modello):
    """Condizioni d'uso della foto ufficiale (D-92 (e)): stato della verifica e pagina ufficiale consultata. Il sito
    mostra la foto solo con stato `consentita` e la scelta della redazione; altrimenti le iniziali."""
    stato: Literal["consentita", "non_chiara", "non_consentita"]
    fonte_uri: str
    verificata_il: date


class Parlamentare(Busta):
    id: str
    nome: str
    cognome: str
    nome_fonte: str | None
    cognome_fonte: str | None
    genere: str | None
    data_nascita: date | None
    luogo_nascita: str | None
    foto_url: str | None
    #: null = condizioni d'uso non verificate per l'host della foto
    foto_licenza: FotoLicenza | None
    uri_camera: str | None
    uri_senato: str | None
    fonte_uri: str | None
    mandati: list[Mandato]
    adesioni: list[Adesione]
    partiti: list[PartitoPeriodo]
    periodi_senza_gruppo: list[Periodo]
    presidenze_assemblea: list[Periodo]
    incarichi: list[Incarico]
    statistiche: list[Statistiche]
    presenze_mensili: list[PresenzaMese]
    profili: list[Profilo]
    voti_principali: list[VotoPrincipale]
    # file con le votazioni senza tema della persona (parlamentari/<id>-senza-tema.json, o uno per anno se troppo grande)
    file_senza_tema: list[str]
    n_atti_primo_firmatario: int
    n_atti_cofirmatario: int
    atti_primo_firmatario: list[AttoFirmato]


class VoceParlamentare(ConMotivo):
    _campi_motivati = ("pct_presenza",)
    id: str
    nome: str
    cognome: str
    rami: list[Ramo]
    in_carica: bool
    data_fine_mandato: date | None
    gruppo_id: str | None
    partito_id: str | None
    circoscrizione: str | None
    pct_presenza: float | None
    pct_presenza_missioni_assenze: float | None  # D-138 D
    pct_missioni: float | None  # D-138 D
    pct_allineamento_gruppo: float | None


class IndiceParlamentari(Busta):
    parlamentari: list[VoceParlamentare]


class PaginaVotazione(Busta):
    votazione: VotazioneBreve
    collegamenti: list[Collegamento]
    documenti: list[Documento]
    provvedimento: Provvedimento | None
    motivo_senza_provvedimento: str | None
    posizioni_gruppi: list[PosizioneSoggetto]
    posizioni_partiti: list[PosizioneSoggetto]
    posizioni_coalizioni: list[PosizioneSoggetto]
    voti: list[Voto] | None
    motivo_senza_voti: Literal["voto_segreto"] | None
    testo_voto_segreto: str | None


class VotazioneIndice(Modello):
    """Votazione principale nell'indice: i campi per i filtri (doc 05); il resto è nella pagina della votazione."""
    id: str
    ramo: Ramo
    data: date
    tipo: str
    categoria: str | None
    esito: Literal["approvata", "respinta"] | None
    tema_id: str | None
    fonte: str
    oggetto: str
    titolo_breve: str | None
    titolo_breve_fonte_uri: str | None
    motivo_titolo_breve: MotivoTitolo | None
    oggetto_breve: str


class VoceIndiceVotazioni(ConMotivo):
    _campi_motivati = ("provvedimento_id",)
    provvedimento_id: str | None
    tipo: Literal["ddl", "mozione", "documento", "fiducia_governo"] | None
    titolo: str | None
    tema_id: str | None
    votazioni: list[VotazioneIndice]


class BloccoIndiceVotazioni(Busta):
    blocco: int
    provvedimenti: list[VoceIndiceVotazioni]


class VoceBlocco(Modello):
    blocco: int
    file: str
    dal: date
    al: date
    n_provvedimenti: int
    n_votazioni: int


class IndiceVotazioni(Busta):
    blocchi: list[VoceBlocco]


class BloccoArchivio(Busta):
    blocco: int
    votazioni: list[VotazioneBreve]


class VoceArchivio(Modello):
    blocco: int
    file: str
    ramo: Ramo
    dal: date
    al: date
    n_votazioni: int


class IndiceArchivio(Busta):
    blocchi: list[VoceArchivio]


class FileAffinita(Busta):
    ramo: RamoMetrica
    soggetto_tipo: Literal["gruppo", "partito"]
    affinita: list[Affinita]


class IndiceAffinita(Busta):
    file: dict[str, str]


class Firmatario(Modello):
    testo: str
    senatore_uri: str | None


class AttoMozioneSenato(Modello):
    atto_uri: str
    data_presentazione: date | None
    testo_uri: str | None
    firmatari: list[Firmatario]


class VotazioneSezione(Modello):
    id: str
    data: date
    oggetto: str
    esito: Literal["approvata", "respinta"] | None
    favorevoli: int | None
    contrari: int | None
    astenuti: int | None
    modalita: str
    fonte_uri: str


class Mozione(ConMotivo):
    _campi_motivati = ("primo_firmatario",)
    id: str
    ramo: Ramo
    numero: str | None
    titolo: str | None
    titolo_fonte_uri: str | None
    primo_firmatario: str | None
    primo_firmatario_persona_id: str | None
    primo_firmatario_fonte_uri: str | None
    testo_uri: str | None
    atti_fonte_uri: list[str]
    firmatari: list[AttoMozioneSenato]
    etichetta: str
    votazioni: list[VotazioneSezione]


class SezioneMozioni(Busta):
    ramo: Ramo
    blocco: int
    mozioni: list[Mozione]


class VoceMozioni(Modello):
    file: str
    ramo: Ramo
    n_mozioni: int
    n_votazioni: int


class IndiceMozioni(Busta):
    etichetta: str
    blocchi: list[VoceMozioni]


class Immunita(Modello):
    votazione: VotazioneBreve
    documenti: list[Documento]
    voti_pubblici: bool
    testo_voto_segreto: str | None


class SezioneImmunita(Busta):
    votazioni: list[Immunita]


# ---------- Votazioni senza tema (D-67 esteso) ----------------------------------------------------------------------

class RiferimentoMozione(Modello):
    """Mozione della sezione a parte (D-70), come nell'export delle sezioni."""
    mozione_id: str
    numero: str | None
    titolo: str | None
    titolo_fonte_uri: str | None
    testo_uri: str | None


class VotazioneSenzaTema(Modello):
    votazione_id: str
    data: date
    ramo: Ramo
    oggetto: str
    tipo: str
    motivo_senza_tema: str
    sezione: Literal["mozione", "immunita"] | None
    esito: Literal["approvata", "respinta"] | None
    mozione: RiferimentoMozione | None
    documenti: list[Documento]
    fonte: str
    fonte_uri: str


class BloccoSenzaTema(Busta):
    ramo: Ramo
    anno: int
    blocco: int
    votazioni: list[VotazioneSenzaTema]


class VoceSenzaTema(Modello):
    file: str
    ramo: Ramo
    anno: int
    blocco: int
    dal: date
    al: date
    n_votazioni: int


class IndiceSenzaTema(Busta):
    n_votazioni: dict[str, int]
    per_motivo: dict[str, dict[str, int]]
    blocchi: list[VoceSenzaTema]


class ParlamentareSenzaTema(Busta):
    """Voti di una persona nelle votazioni senza tema: coppie (votazione_id, espressione); i dati della votazione sono nel
    catalogo votazioni_senza_tema/. Stesso perimetro della presenza; fuori il periodo della presidenza di Assemblea e
    `presidente` senza voto espresso (D-66). Voto segreto: la direzione del voto non è pubblica."""
    persona_id: str
    anno: int | None
    n_votazioni: int
    per_motivo: dict[str, int]
    per_espressione: dict[str, int]
    testo_voto_segreto: str
    voti: list[tuple[str, Espressione]]


class VotazioneCatalogo(Modello):
    """Riga compatta di una votazione nel catalogo per le posizioni di un gruppo su tutte le votazioni (U2b)."""
    #: id della votazione
    i: str
    #: data AAAA-MM-GG
    d: date
    #: esito: "a" approvata, "r" respinta, null se la fonte non lo indica
    e: Literal["a", "r"] | None
    #: tema principale (null = senza tema)
    t: str | None
    #: indice del titolo breve nell'elenco `titoli` del blocco (null = titolo non disponibile)
    k: int | None
    #: oggetto breve (testo breve, doc 04)
    o: str
    #: fonte_uri della votazione
    u: str
    #: votazione principale
    p: bool


class BloccoCatalogo(Busta):
    """Blocco del catalogo delle votazioni di un ramo con almeno una posizione di gruppo, dalla più recente (U2b).
    L'ordine globale (blocco 1, poi 2…) è quello della stringa `posizioni` di gruppi/posizioni/<id>.json."""
    ramo: Ramo
    blocco: int
    n_blocchi: int
    #: indice della prima riga del blocco nell'ordine globale del ramo
    da_indice: int
    titoli: list[str]
    votazioni: list[VotazioneCatalogo]


class PosizioniGruppoTutte(Busta):
    """Posizione del gruppo in ogni votazione del catalogo del ramo, un carattere per riga nell'ordine del catalogo:
    F favorevole, C contrario, A astenuto, D diviso, N presenti non votanti, S assente, M posizione non calcolata (tutti
    in missione), «-» nessuna posizione (votazione fuori dal periodo del gruppo)."""
    gruppo_id: str
    ramo: Ramo
    n_votazioni_catalogo: int
    file_catalogo: list[str]
    posizioni: str


MODELLI_FILE = [Meta, Home, PaginaTema, PosizioniTema, PaginaRamo, PaginaCoalizione, PaginaPartito, PaginaGruppo, Parlamentare,
                IndiceParlamentari, PaginaVotazione, IndiceVotazioni, BloccoIndiceVotazioni, BloccoArchivio, IndiceArchivio, FileAffinita,
                IndiceAffinita, SezioneMozioni, IndiceMozioni, SezioneImmunita, BloccoSenzaTema, IndiceSenzaTema,
                ParlamentareSenzaTema, BloccoCatalogo, PosizioniGruppoTutte]


# ---------- Tipi TypeScript (web/src/types/data.ts) ----------------------------------------------------------------

ALIAS = {"Ramo": Ramo, "RamoMetrica": RamoMetrica, "Posizione": Posizione, "Espressione": Espressione,
         "Motivo": Motivo}
PERCORSO_TS = "web/src/types/data.ts"


def _ts(tipo, alias: bool = True) -> str:
    import types
    from typing import Union, get_args, get_origin
    for nome, a in ALIAS.items():
        if alias and tipo == a:
            return nome
    origine = get_origin(tipo)
    if origine is Literal:
        return " | ".join(f'"{a}"' for a in get_args(tipo))
    if origine in (Union, types.UnionType):
        return " | ".join(_ts(a) for a in get_args(tipo))
    if origine is tuple:
        return "[" + ", ".join(_ts(a) for a in get_args(tipo)) + "]"
    if origine is list:
        interno = _ts(get_args(tipo)[0])
        return f"({interno})[]" if "|" in interno else f"{interno}[]"
    if origine is dict:
        return f"Record<string, {_ts(get_args(tipo)[1])}>"
    if tipo is type(None):
        return "null"
    if isinstance(tipo, type) and issubclass(tipo, BaseModel):
        return tipo.__name__
    return {str: "string", int: "number", float: "number", bool: "boolean", date: "string"}[tipo]


def typescript() -> str:
    """Interfacce TypeScript equivalenti ai modelli (stessi nomi e campi); date come stringhe ISO AAAA-MM-GG."""
    righe = ["// Tipi dei JSON del sito (data/processed/site/), generati da etl/export_schema.py: non modificare a mano.",
             "// Rigenerare con: uv run python etl/export_schema.py",
             "// Un valore null ha accanto il campo `motivo` (mai 0 al posto di un dato mancante). Date: stringhe AAAA-MM-GG.",
             f"export const SCHEMA_VERSIONE = {SCHEMA_VERSIONE};", ""]
    for nome, alias in ALIAS.items():
        righe.append(f"export type {nome} = {_ts(alias, alias=False)};")
    righe.append("")
    modelli = [m for m in globals().values()
               if isinstance(m, type) and issubclass(m, Modello) and m not in (Modello,)]
    for m in modelli:
        base = m.__mro__[1]
        estende = f" extends {base.__name__}" if base is not Modello else ""
        if m.__doc__ and m.__doc__ is not getattr(base, "__doc__", None):
            righe.append("/** " + " ".join(m.__doc__.split()) + " */")
        righe.append(f"export interface {m.__name__}{estende} {{")
        for campo, info in m.model_fields.items():
            if campo in getattr(base, "model_fields", {}) and base.model_fields[campo].annotation == info.annotation:
                continue
            righe.append(f"  {campo}: {_ts(info.annotation)};")
        righe += ["}", ""]
    return "\n".join(righe)


if __name__ == "__main__":
    from pathlib import Path
    path = Path(__file__).resolve().parent.parent / PERCORSO_TS
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(typescript(), encoding="utf-8")
    print(f"scritto {path}")
