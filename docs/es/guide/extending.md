# Extensión

[Toda la documentación](README.md)

Shieldon está diseñado para ampliarse en unos pocos puntos bien
conocidos. Esta página explica cómo escribir una etapa propia y
describirla, cómo solicitar un bloqueo desde una etapa, cómo añadir un
controlador de CAPTCHA, cómo añadir ajustes en tiempo de ejecución y cómo
sustituir los almacenes.

## Su propia etapa {#your-own-stage}

Una etapa es cualquier objeto con `inspect(visitor)` que devuelva un
`Verdict` o `None` (el contrato `shieldon.inspection.stage.Stage`).
Colóquela en la tubería (pipeline) donde corresponda. Si cuenta por
visitante, dele también un método `reset(visitor)` (`Resettable`), para
que un CAPTCHA resuelto reinicie su recuento. Asigne a sus veredictos
`Reason.CUSTOM_RULE` e indique en el detalle qué regla coincidió: los
registros muestran ambos, y los motivos integrados quedan reservados para
las etapas integradas.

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

Devuelva `None` para que decida la siguiente etapa. Cuando ninguna etapa
decide, el veredicto de la tubería es `Verdict.undecided_allow()`, cuya
acción es `Action.ALLOW`: compruebe un veredicto con `is_allowed()` o con
su `action`, nunca comparándolo con `Verdict.allow()`.

Una etapa se ejecuta en cada petición, en el hilo de la petición: que sea
ligera, y mantenga todo lo lento (una base de datos, DNS) detrás de una
caché. No debe lanzar una excepción por una petición que no sepa
clasificar; una etapa que lanza una excepción hace fallar la petición, ya
que el cortafuegos falla de forma cerrada.

### Describir su etapa {#describing-your-stage}

Para darle un nombre, una descripción, sus opciones y lo que decide,
herede en su lugar de `DescribedStage`: su método de clase `describe()` se
lee sin construir la etapa, de modo que una etapa desactivada no cuesta
nada. El id es lo que nombra un orden almacenado (una letra minúscula,
seguida de letras minúsculas, dígitos, `_`, `.` y `-`, como máximo 64
caracteres), así que manténgalo una vez publicado; la
[comprobación del orden](rule-components.md#the-order-check) juzga la
etapa por su tipo, sus veredictos y su coste.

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

`settings` enumera los prefijos de clave de los ajustes en tiempo de
ejecución que constituyen sus opciones
([sus propios ajustes](#your-own-settings)), para que una página de
administración propia los muestre junto a la etapa. `StageCost.MEMORY`
indica a `PipelineTrial` que puede ejecutar la etapa sobre una petición de
muestra; declárelo solo cuando la etapa lea únicamente la petición y no
guarde nada.

### Solicitar un bloqueo {#asking-for-a-ban}

Una etapa puede pedir al cortafuegos que bloquee al visitante, como hacen
el honeypot y las sondas de escáner: devuelva
`Verdict.deny(reason, ban=BanRequest.for_seconds(3600))` (o
`BanRequest.for_good()`), y descríbala con `bans=True` para que la
comprobación del orden advierta cuando se ejecute por encima de una etapa
que deja pasar a los visitantes.
`BanRequest.for_seconds(3600).waiting_for(3, 600)` espera a la tercera
petición de ese tipo desde la dirección en un plazo de 600 segundos,
contada en el almacén de contadores que entregue a `RequestedBans`. Nunca
se bloquea una dirección interna, ni se sustituye un bloqueo manual. El
bloqueo genera una [alerta](alerts.md) como `stage_ban`; un bloqueo
definitivo se envía a los [cortafuegos perimetrales](edge-firewalls.md).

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

## Su propio CAPTCHA {#your-own-captcha}

Un controlador es cualquier objeto con `form(visitor, options)`, que
devuelve el HTML de los campos que se colocan en el formulario de desafío,
y `verify(visitor, input)`, que indica si los campos enviados lo resuelven
(el contrato `CaptchaInterface`). Herede de `HasStyles` (un solo método,
`styles()`) cuando su formulario necesite una hoja de estilos; el
middleware la coloca en el `<head>` de la página de desafío. Entrégueselo a
`Guard` como cualquier otro controlador:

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

Un controlador real vincula su respuesta al visitante y la consume una
sola vez, como hacen los controladores autoalojados con sus tokens
firmados y el almacén de contadores; escape todo lo que coloque en el
formulario.

## Sus propios ajustes {#your-own-settings}

Añada ajustes al esquema para que sus propias opciones puedan editarse en
tiempo de ejecución, validadas igual que las de Shieldon:

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

Entregue el esquema a `Settings.resolve()` y a `UpdateSettings`; consulte
[Ajustes en tiempo de ejecución](configuration.md#run-time-settings).

## Otros almacenes {#other-stores}

Cada almacén es un contrato (un `typing.Protocol` en `shieldon.contracts`),
por lo que un almacén propio no necesita ninguna clase base:

| Contrato | Los de Shieldon | Qué guarda |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`, `InMemoryRuleRepository` | Bloqueos y permitidos. |
| `LogRepository` | `SqlLogRepository`, `InMemoryLogRepository` | Peticiones bloqueadas. |
| `SettingsRepository` | `SqlSettingsRepository`, `InMemorySettingsRepository` | Ajustes en tiempo de ejecución. |
| `EdgeStateRepository` | `SqlEdgeStateRepository`, `InMemoryEdgeStateRepository` | Las ejecuciones de la sincronización perimetral. |
| `CounterStore` | `SqlCounterStore`, `CacheCounterStore`, `InMemoryCounterStore` | Contadores y grupos. |
| `Cache` | ninguno: escriba uno sobre su caché; consulte [Almacenamiento](storage.md#a-cache-of-your-own) | Lo que guardan `CacheCounterStore` y `CachedResolver`. |
| `ComponentRepository` | ninguno | [Componentes](rule-components.md#components-built-from-data). |
| `HostnameResolver` | `SystemResolver`, `CachedResolver` | Consultas DNS. |
| `EventDispatcherInterface` | `EventDispatcher` | Eventos: cualquier objeto con `dispatch(event)`. |

El conjunto de pruebas ejecuta las mismas pruebas de contrato sobre cada
almacén que incluye Shieldon; ejecútelas también sobre los suyos, desde el
repositorio del paquete.

## Véase también {#see-also}

- [Cómo funciona](how-it-works.md): la tubería a la que se une su etapa.
- [Componentes de reglas](rule-components.md): la comprobación del orden y
  la ejecución de prueba.
- [PORTING.md](../../../PORTING.md): cómo sigue la versión para Python el
  código fuente de PHP.
