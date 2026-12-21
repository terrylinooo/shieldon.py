# Componenti delle regole

[Tutta la documentazione](README.md)

Nel pacchetto PHP, la pagina Componenti delle regole del pannello di
amministrazione ordina le fasi di ispezione, le attiva e disattiva e crea
nuovi componenti senza codice. Il port Python non ha un pannello, ma include
ogni elemento su cui quella pagina si basa, quindi puoi offrire lo stesso ai
tuoi amministratori oppure mantenere tutto nel codice. Questa pagina spiega
da dove proviene l'ordine, il controllo di ordinamento che valuta un ordine,
come modificare l'ordine a runtime, i componenti costruiti a partire da dati
e la prova a secco che verifica una richiesta contro la pipeline. Per le
fasi in sé, consulta [Come funziona](how-it-works.md).

## Da dove proviene l'ordine {#where-the-order-comes-from}

La pipeline più semplice è la lista che passi a `InspectionPipeline`: le fasi
vengono eseguite in quell'ordine e una fase che escludi non costa nulla. Per
permettere di cambiare l'ordine senza un deploy, descrivi invece la pipeline
come un `PipelineLayout`: le fasi che configuri, le fasi proprie di Shieldon
(`BuiltinStages.CLASSES`) e i tuoi componenti, con quanto è stato salvato
sopra di essi in tre impostazioni di runtime:

- `pipeline.order`: l'ordine, salvato solo quando differisce da quello
  predefinito.
- `pipeline.enabled` e `pipeline.disabled`: le fasi attivate, o disattivate,
  rispetto al loro valore predefinito. Una fase mai commutata continua a
  seguire la configurazione.

Vengono unite alla configurazione ogni volta che disponi il layout:

- Senza nulla di salvato, le fasi configurate vengono eseguite nel loro
  ordine. Anche le fasi proprie di Shieldon che la configurazione esclude
  vengono elencate, disattivate, dopo la fase integrata che le precede
  nell'ordine predefinito; i componenti vengono prima del primo filtro,
  disattivati.
- Un ordine salvato viene mantenuto. Una fase aggiunta in seguito (una
  classe aggiunta alla configurazione, un nuovo componente) viene posta dopo
  la fase che la precede nell'ordine predefinito; una fase che non esiste
  più viene esclusa ed elencata in `layout.unknown`.
- Una fase in `pipeline.disabled` è disattivata, una in `pipeline.enabled` è
  attiva e qualsiasi altra è attiva se la configurazione la elenca.

```python
from shieldon.components.component_stage import ComponentStage
from shieldon.enums.stage_source import StageSource
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
settings = Settings.resolve({}, store.all(), schema)

# How each stage is built when it is switched on.
factories = {
    IpRule: lambda: IpRule(allow=config.IP_ALLOW),
    RuleListRule: lambda: RuleListRule(rules, clock),
    ProbeRule: lambda: ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
    UserAgentRule: lambda: UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
    FrequencyFilter: lambda: FrequencyFilter(counters, clock, per_second=5, per_minute=60),
}


def entry(stage_class: type) -> PipelineEntry:
    return PipelineEntry(stage_class.describe(), StageSource.BUILTIN, True, stage_class)


layout = PipelineLayout.arrange(
    [entry(stage_class) for stage_class in factories],  # configured, in this order
    [entry(stage_class) for stage_class in BuiltinStages.CLASSES],
    [],  # components, below
    settings.get("pipeline.order"),
    settings.strings("pipeline.enabled"),
    settings.strings("pipeline.disabled"),
)


def build(entry: PipelineEntry):
    if entry.component is not None:
        return ComponentStage(entry.component)
    return factories[entry.stage_class]()


pipeline = InspectionPipeline([build(entry) for entry in layout.enabled()])
```

Vengono costruite solo le fasi attive, quindi una fase disattivata non
esegue mai il proprio costruttore e le sue opzioni errate non possono far
fallire una richiesta. `layout.entries` elenca ogni fase, attiva o
disattivata, con la sua descrizione (un nome, cosa decide, quanto costa su
una richiesta), cioè ciò che mostrerebbe una tua pagina di amministrazione.
Assegna al `PipelineEntry` di una tua fase la sorgente `StageSource.APP`.

## Il controllo di ordinamento {#the-order-check}

`OrderJudge().judge(layout, temporary_bans)` valuta le fasi attive, in
ordine, e restituisce i suoi rilievi; `finding.is_error()` indica quali
devono essere rifiutati. Vengono valutate solo le fasi che dichiarano cosa
sono ([`DescribedStage`](extending.md#describing-your-stage)).

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

Alcune regole si applicano a qualsiasi fase, in base a ciò che dichiara di
fare:

| Rilievo | Tipo | Perché |
|---|---|---|
| Una fase che può consentire viene eseguita sotto un filtro | errore per le fasi proprie di Shieldon, avviso per un componente o una fase dell'app | Il visitatore che lascia passare viene prima conteggiato, e potrebbe ricevere una sfida. Un componente potrebbe volerlo (contare tutti, poi lasciar passare un'API oltre il controllo del cookie). |
| Una fase che nega o sottopone a sfida (non un filtro, e che non può consentire) viene eseguita sotto un filtro | avviso | La richiesta viene prima conteggiata, e il filtro potrebbe invece sottoporla a sfida o bannarla. |
| Un lookup DNS che non può consentire viene eseguito prima di una fase più economica che nega | avviso | La richiesta che la fase economica negherebbe costa un lookup. |
| Tutte le fasi sono disattivate | avviso | Ogni richiesta viene lasciata passare. |

Altre tutelano ciò che un amministratore si aspetta dalle fasi proprie di
Shieldon, in base al loro id:

| Rilievo | Tipo | Perché |
|---|---|---|
| Le regole salvate (`rule_list`) vengono eseguite sotto una fase che blocca (non un filtro), diversa dalla regola IP e da una fase che può consentire (la riga successiva) | errore | Un indirizzo consentito con `AllowIp` può comunque essere bloccato. |
| Una fase che può consentire, diversa dalla regola IP, viene eseguita sopra le regole salvate | errore per i crawler attendibili, avviso per un componente o una fase dell'app | Chi lascia entrare salta i ban manuali e temporanei. |
| La regola IP (`ip`) viene eseguita sotto una fase che blocca, diversa dalle regole salvate | errore | La sua lista di consenso non prevale più. |
| Le regole salvate vengono eseguite sopra la regola IP | avviso | Un ban prevale sulla lista di consenso IP. |
| Un componente o una fase dell'app che può consentire viene eseguito sopra la regola IP | avviso | Chi lascia entrare salta la lista di blocco IP. |
| Una fase che blocca (non un filtro) e non può consentire, diversa dalla regola IP, dalle regole salvate e da una fase che richiede ban, viene eseguita sopra i crawler attendibili | avviso | Un vero motore di ricerca che corrisponde viene bloccato prima di essere verificato. |
| Una fase che richiede ban (l'honeypot, le sonde degli scanner) viene eseguita sopra una fase che può consentire, diversa dalla regola IP e dalle regole salvate | avviso | Chiunque quella fase lascerebbe entrare, come un crawler attendibile, viene invece bannato. |
| Il limite di utenti online viene eseguito senza il filtro di frequenza sopra di esso | avviso | Un bot che scarta il proprio cookie occupa un posto a ogni richiesta. |
| Le regole salvate sono disattivate mentre i ban temporanei sono attivi | avviso | I ban vengono salvati e nulla agisce su di essi. |

Quindi mantieni l'[honeypot](honeypot.md#where-it-sits-in-the-order) e le
[sonde degli scanner](scanner-probes.md#hits-that-do-not-ban) sotto la
regola IP, le regole salvate e i crawler attendibili.

Gli avvisi che allentano il firewall (un componente o una fase dell'app che
può consentire sopra le regole salvate o la regola IP, le regole salvate
disattivate mentre i ban temporanei sono attivi, tutte le fasi disattivate)
lo segnalano tramite `finding.problem.needs_confirmation()`: una tua pagina
di amministrazione dovrebbe chiedere di nuovo la password prima di
salvarli, come fa il pannello PHP.

## Modificare l'ordine a runtime {#changing-the-order-at-run-time}

`ArrangePipeline` salva un nuovo ordine e le commutazioni: prima viene
eseguito il controllo, un ordine con un errore solleva `PipelineRefused` (i
suoi `findings` spiegano perché) e nulla viene salvato; altrimenti viene
scritto solo ciò che differisce dalla configurazione tramite
[`UpdateSettings`](configuration.md#changing-a-setting), così ogni server lo
legge a partire dalla richiesta successiva:

```python
from shieldon.actions.arrange_pipeline import ArrangePipeline
from shieldon.actions.update_settings import UpdateSettings
from shieldon.pipeline.pipeline_refused import PipelineRefused

update = UpdateSettings(store, schema, {})
order = layout.ids()  # every stage id, once, in the new order
# Every stage to switch off: those off now, and the user agent rule.
disabled = [entry.id() for entry in layout.entries if not entry.enabled] + ["user_agent"]

try:
    layout, warnings = ArrangePipeline(update)(layout, order, disabled, temporary_bans=True)
except PipelineRefused as refused:
    print([finding.problem.value for finding in refused.findings])
```

`order` nomina ogni fase una sola volta e `disabled` ogni fase che dovrà
risultare disattivata; qualsiasi fase che esclude viene attivata.

`layout.reset()` restituisce il layout senza nulla di salvato, e
`layout.to_settings()` i valori da salvare e le chiavi da dimenticare per un
tuo layout. Due persone che salvano contemporaneamente possono superare
ciascuna il controllo da sola; se la tua pagina di amministrazione lo
consente, usa un tuo lock attorno alla modifica.

## Componenti costruiti a partire da dati {#components-built-from-data}

Un componente è una fase costruita a partire da dati anziché da codice: un
nome, a cosa serve, da una a 20 condizioni, se una richiesta deve
soddisfarle tutte o almeno una, quindi consentirla, negarla o sottoporla a
sfida. `ComponentStage` lo esegue nella propria posizione nella pipeline,
come `component:<id>`. Una condizione legge il percorso (è uguale a, inizia
con, corrisponde a un pattern), il metodo, un header (viene inviato, è
uguale a, contiene), lo user agent (contiene, è uguale a) o l'indirizzo (in
un intervallo IPv4 o IPv6), e può essere negata.

```python
import json

from shieldon.components.component import Component
from shieldon.components.condition import Condition
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.component_match import ComponentMatch
from shieldon.enums.condition_field import ConditionField
from shieldon.enums.condition_operator import ConditionOperator

admin = Component(
    1,
    "Admin area",
    "Challenges the admin area from outside the office.",
    ComponentMatch.ALL,
    ComponentAction.CHALLENGE,
    [
        Condition(ConditionField.PATH, ConditionOperator.PREFIX, "/admin"),
        Condition(ConditionField.IP, ConditionOperator.IN_RANGE, "203.0.113.0/24", negate=True),
    ],
)

# The same component, as stored: to_dict() and from_dict() are JSON-safe.
stored = json.dumps(admin.to_dict())
admin = Component.from_dict(json.loads(stored), id=1)

pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), ComponentStage(admin)]
)
```

`Component.from_dict()` controlla tutto e solleva `InvalidComponent` (un
`ValueError` il cui `field` indica cosa è sbagliato) per dati non validi,
come una riga modificata a mano. Per far partecipare ciascun componente a
un layout, assegnagli un `PipelineEntry(component.describe(),
StageSource.PANEL, False, component=component)`; un nuovo componente parte
disattivato. Conservali in un tuo store dietro il contratto
`ComponentRepository` (al massimo 100, `Component.MAX_COMPONENTS`).

### Come viene confrontato un percorso {#how-a-path-is-matched}

- Il percorso di una richiesta viene letto in due modi, entrambi decodificati
  una sola volta: come lo confronta un router (`Visitor.router_path`: la `/`
  finale rimossa, poi decodificato, quindi un `//` iniziale, `.`, `..` e una
  `/` codificata restano), e risolto (`Visitor.normalized_path`), con questi
  elementi compressi. Così `/%61dmin` e `/admin/` sono `/admin` in entrambi i
  casi, mentre `/x/../admin`, `//admin` e `/admin%2F` sono altre rotte per un
  router e `/admin` una volta risolti. Poiché un consenso richiede entrambe
  le letture, si sbaglia dalla parte della sicurezza. "Inizia con" non
  considera mai un segmento vuoto come sottostante al percorso, quindi
  `/webhooks//x` non è sotto `/webhooks`.
- Un componente che nega o sottopone a sfida corrisponde quando le sue
  condizioni valgono su una qualsiasi delle due letture, quindi
  `/x/../admin` viene comunque bloccato da un diniego su `/admin`; uno che
  consente corrisponde solo quando valgono su entrambe, quindi
  `/x/../webhooks` o `/webhooks/../admin` non possono sfruttare un consenso
  scritto per `/webhooks`. Una condizione di percorso negata segue la stessa
  regola.
- Il percorso di una condizione si scrive in forma risolta (decodificato,
  senza `//`, `.`, `..` né una `/` finale).
- "È uguale a" confronta l'intero percorso; "inizia con" si ferma a un
  segmento, quindi `/webhooks` corrisponde a `/webhooks` e a
  `/webhooks/github` ma non a `/webhooksevil`; il `*` di un pattern sta per
  qualsiasi sequenza di caratteri, `/` compresa.
- Un metodo `GET` corrisponde anche a `HEAD`, a cui ogni framework risponde
  come a un `GET`.

Non ci sono espressioni regolari, quindi una condizione non può essere resa
lenta; un pattern contiene al massimo 8 `*`. Una richiesta bloccata da un
componente riceve la motivazione `custom_rule` e il nome del componente come
dettaglio. I componenti non possono leggere la query string né il body (un
`Visitor` non contiene né l'una né l'altro). Per tutto ciò che una
condizione non può esprimere, scrivi una
[tua fase](extending.md#your-own-stage).

## Provare una richiesta {#try-a-request}

`PipelineTrial` fa passare una richiesta di esempio attraverso un layout e
indica quale fase la deciderebbe e perché. Vengono eseguite solo le fasi
verificate in memoria (le regole IP, user agent e header, l'honeypot, le
sonde degli scanner, i componenti e una tua fase che lo dichiari): le regole
salvate, i crawler attendibili, la regola DNS inverso e i filtri vengono
saltati, quindi una prova non conteggia, non salva e non risolve nulla.

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## Vedi anche {#see-also}

- [Come funziona](how-it-works.md): le fasi e i loro verdetti.
- [Estensione](extending.md): fasi tue, che partecipano al layout e al
  controllo.
- [Configurazione](configuration.md#run-time-settings): le impostazioni lette
  dal layout.
