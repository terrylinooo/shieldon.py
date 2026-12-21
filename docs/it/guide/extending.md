# Estendere Shieldon

[Tutta la documentazione](README.md)

Shieldon è progettato per essere esteso in alcuni punti ben definiti.
Questa pagina spiega come scrivere un tuo stage e descriverlo, come
richiedere un ban da uno stage, aggiungere un driver CAPTCHA, aggiungere
impostazioni a runtime e sostituire gli store.

## Un tuo stage {#your-own-stage}

Uno stage è qualsiasi oggetto con `inspect(visitor)` che restituisce un
`Verdict` o `None` (il contratto `shieldon.inspection.stage.Stage`).
Inseriscilo nella pipeline nel punto in cui deve stare. Dagli anche un
metodo `reset(visitor)` (`Resettable`) se conta per visitatore, così un
CAPTCHA risolto fa ripartire il suo conteggio. Assegna ai suoi verdetti
`Reason.CUSTOM_RULE` e indica nel dettaglio quale regola ha trovato
corrispondenza: i log mostrano entrambi, e i motivi integrati restano
riservati agli stage integrati.

```python
from shieldon.enums.reason import Reason
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


class BlockWpLoginProbes:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.path.startswith("/wp-login.php"):
            return Verdict.deny(Reason.CUSTOM_RULE, "probe for WordPress")
        return None


pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BlockWpLoginProbes()]
)
```

Restituisci `None` per lasciare decidere lo stage successivo. Quando
nessuno stage decide, il verdetto della pipeline è
`Verdict.undecided_allow()`, la cui azione è `Action.ALLOW`: verifica un
verdetto con `is_allowed()` o con la sua `action`, mai confrontandolo con
`Verdict.allow()`.

Uno stage viene eseguito a ogni richiesta, nel thread della richiesta:
mantienilo leggero e metti dietro una cache tutto ciò che è lento (un
database, il DNS). Non deve sollevare eccezioni per una richiesta che non
sa classificare; uno stage che solleva un'eccezione fa fallire la
richiesta, dato che il firewall fallisce in modalità chiusa.

### Descrivere il tuo stage {#describing-your-stage}

Per dargli un nome, una descrizione, le sue opzioni e ciò che decide,
estendi invece `DescribedStage`: il suo metodo di classe `describe()`
viene letto senza costruire lo stage, quindi uno stage disattivato non
costa nulla. L'id è il nome con cui un ordine memorizzato lo indica (una
lettera minuscola, seguita da lettere minuscole, cifre, `_`, `.` e `-`,
al massimo 64 caratteri), quindi non cambiarlo dopo il rilascio; il
[controllo dell'ordine](rule-components.md#the-order-check) valuta lo
stage in base al suo tipo, ai suoi verdetti e al suo costo.

```python
from shieldon.enums.action import Action
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.stage_description import StageDescription


class BlockCountries(DescribedStage):
    def __init__(self, country_of, blocked: set[str]) -> None:
        self._country_of = country_of  # your GeoIP lookup: an address to a country code
        self._blocked = blocked

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="app.countries",
            name="Countries",
            description="Denies requests from the blocked countries. One GeoIP lookup in memory.",
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.MEMORY,
            settings=["app.countries."],
            translations={"zh_TW": {"name": "國家"}},
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        country = self._country_of(visitor.ip)
        if country in self._blocked:
            return Verdict.deny(Reason.CUSTOM_RULE, f"country {country}")
        return None


stage = BlockCountries(lambda ip: "XX", {"XX"})
```

`settings` elenca i prefissi delle chiavi delle impostazioni a runtime
che costituiscono le sue opzioni ([le tue impostazioni](#your-own-settings)),
affinché una tua pagina di amministrazione possa mostrarle accanto allo
stage. `StageCost.MEMORY` indica a `PipelineTrial` che può eseguire lo
stage su una richiesta di esempio; dichiaralo solo quando lo stage legge
esclusivamente la richiesta e non conserva nulla.

### Richiedere un ban {#asking-for-a-ban}

Uno stage può chiedere al firewall di bannare il visitatore, come fanno
l'honeypot e le sonde degli scanner: restituisci
`Verdict.deny(reason, ban=BanRequest.for_seconds(3600))` (oppure
`BanRequest.for_good()`) e descrivilo con `bans=True`, così il controllo
dell'ordine avvisa quando viene eseguito sopra uno stage che lascia
passare i visitatori. `BanRequest.for_seconds(3600).waiting_for(3, 600)`
attende la terza richiesta di questo tipo dallo stesso indirizzo entro
600 secondi, conteggiata nello store dei contatori che passi a
`RequestedBans`. Un indirizzo interno non viene mai bannato, né un ban
manuale viene sostituito. Il ban genera un [avviso](alerts.md) come
`stage_ban`; un ban definitivo viene inviato ai
[firewall edge](edge-firewalls.md).

```python
from shieldon.inspection.ban_request import BanRequest
from shieldon.rules.requested_bans import RequestedBans


class BanXmlRpc:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.normalized_path == "/xmlrpc.php" and visitor.method == "POST":
            ban = BanRequest.for_seconds(3600).waiting_for(3, 600)
            return Verdict.deny(Reason.CUSTOM_RULE, "xmlrpc", ban=ban)
        return None


firewall = Firewall(
    InspectionPipeline([IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BanXmlRpc()]),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

## Un tuo CAPTCHA {#your-own-captcha}

Un driver è qualsiasi oggetto con `form(visitor, options)`, che
restituisce l'HTML dei campi da inserire nel modulo di verifica, e
`verify(visitor, input)`, che indica se i campi inviati lo risolvono (il
contratto `CaptchaInterface`). Estendi `HasStyles` (un solo metodo,
`styles()`) quando il suo modulo ha bisogno di un foglio di stile; il
middleware lo inserisce nel `<head>` della pagina di verifica. Passalo a
`Guard` come qualsiasi altro driver:

```python
from collections.abc import Mapping

from shieldon.captcha.form_options import FormOptions


class QuestionCaptcha:
    """A question only a person who read the page could answer."""

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        label = options.text("question.label", "What is the name of this site?")
        return f'<label>{label} <input name="answer" required></label>'

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        return str(input.get("answer", "")).strip().lower() == "example"


guard = Guard(firewall, captcha=QuestionCaptcha(), resolve=ResolveChallenge(rules, pipeline))
```

Un driver reale lega la propria risposta al visitatore e la consuma una
sola volta, come fanno i driver self-hosted con i loro token firmati e lo
store dei contatori; esegui l'escape di tutto ciò che inserisce nel
modulo.

## Le tue impostazioni {#your-own-settings}

Aggiungi impostazioni allo schema per rendere le tue opzioni modificabili
a runtime, validate come quelle di Shieldon:

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

Passa lo schema a `Settings.resolve()` e a `UpdateSettings`; consulta
[Impostazioni a runtime](configuration.md#run-time-settings).

## Altri store {#other-stores}

Ogni store è un contratto (un `typing.Protocol` in `shieldon.contracts`),
quindi un tuo store non ha bisogno di alcuna classe base:

| Contratto | Quelli di Shieldon | Cosa conserva |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`, `InMemoryRuleRepository` | Ban e allow. |
| `LogRepository` | `SqlLogRepository`, `InMemoryLogRepository` | Richieste bloccate. |
| `SettingsRepository` | `SqlSettingsRepository`, `InMemorySettingsRepository` | Impostazioni a runtime. |
| `EdgeStateRepository` | `SqlEdgeStateRepository`, `InMemoryEdgeStateRepository` | Le esecuzioni della sincronizzazione edge. |
| `CounterStore` | `SqlCounterStore`, `CacheCounterStore`, `InMemoryCounterStore` | Contatori e pool. |
| `Cache` | nessuno: scrivine uno sopra la tua cache, consulta [Storage](storage.md#a-cache-of-your-own) | Ciò che conservano `CacheCounterStore` e `CachedResolver`. |
| `ComponentRepository` | nessuno | [Componenti](rule-components.md#components-built-from-data). |
| `HostnameResolver` | `SystemResolver`, `CachedResolver` | Lookup DNS. |
| `EventDispatcherInterface` | `EventDispatcher` | Eventi: qualsiasi oggetto con `dispatch(event)`. |

La suite di test esegue gli stessi test di contratto su ogni store
fornito con Shieldon; eseguili anche sui tuoi, dal repository del
pacchetto.

## Vedi anche {#see-also}

- [Come funziona](how-it-works.md): la pipeline a cui si aggiunge il tuo
  stage.
- [Componenti delle regole](rule-components.md): il controllo dell'ordine
  e il dry run.
- [PORTING.md](../../../PORTING.md): come il port segue il sorgente PHP.
