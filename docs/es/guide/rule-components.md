# Componentes de reglas

[Toda la documentación](README.md)

En el paquete PHP, la página Componentes de reglas del panel de
administración ordena las etapas de inspección, las activa y desactiva y
crea nuevos componentes sin código. La versión para Python no tiene panel,
pero incluye todas las piezas en las que se apoya esa página, de modo que
usted puede ofrecer lo mismo a sus propios administradores o mantenerlo en
el código. Esta página explica de dónde proviene el orden, la comprobación
de orden que evalúa un orden, cómo cambiar el orden en tiempo de
ejecución, los componentes construidos a partir de datos y la prueba de
ejecución que evalúa una petición frente al pipeline. Para conocer las
etapas en sí, consulte [Cómo funciona](how-it-works.md).

## De dónde proviene el orden {#where-the-order-comes-from}

El pipeline más sencillo es la lista que usted pasa a
`InspectionPipeline`: las etapas se ejecutan en ese orden, y una etapa que
omite no cuesta nada. Para que el orden pueda cambiar sin desplegar,
describa en su lugar el pipeline como un `PipelineLayout`: las etapas que
configura, las etapas propias de Shieldon (`BuiltinStages.CLASSES`) y sus
componentes, junto con lo que se haya guardado sobre ellos en tres ajustes
de tiempo de ejecución:

- `pipeline.order`: el orden, que solo se guarda cuando difiere del
  predeterminado.
- `pipeline.enabled` y `pipeline.disabled`: las etapas activadas o
  desactivadas respecto a su valor predeterminado. Una etapa que nunca se
  ha cambiado sigue lo que indique la configuración.

Se combinan con la configuración cada vez que usted organiza el layout:

- Sin nada guardado, las etapas configuradas se ejecutan en su orden. Las
  etapas propias de Shieldon que la configuración omite también aparecen
  listadas, desactivadas, después de la etapa integrada que las precede en
  el orden predeterminado; los componentes se colocan antes del primer
  filtro, desactivados.
- Un orden guardado se conserva. Una etapa añadida después (una clase
  añadida a la configuración, un nuevo componente) se ubica tras la etapa
  que la precede en el orden predeterminado; una etapa que desapareció se
  omite y se lista en `layout.unknown`.
- Una etapa en `pipeline.disabled` está desactivada, una en
  `pipeline.enabled` está activada, y cualquier otra está activada cuando
  la configuración la incluye.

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

Solo se construyen las etapas activadas, de modo que una etapa desactivada
nunca ejecuta su constructor y sus opciones erróneas no pueden romper una
petición. `layout.entries` lista todas las etapas, activadas o no, con su
descripción (un nombre, qué decide, cuánto cuesta en una petición), que es
lo que mostraría una página de administración propia. Asigne al
`PipelineEntry` de una etapa propia el origen `StageSource.APP`.

## La comprobación de orden {#the-order-check}

`OrderJudge().judge(layout, temporary_bans)` evalúa las etapas activadas,
en orden, y devuelve sus hallazgos; `finding.is_error()` indica cuáles
deben rechazarse. Solo se evalúan las etapas que declaran lo que son
([`DescribedStage`](extending.md#describing-your-stage)).

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

Algunas reglas se aplican a cualquier etapa, según lo que declara que
hace:

| Hallazgo | Tipo | Por qué |
|---|---|---|
| Una etapa que puede permitir se ejecuta debajo de un filtro | error para las etapas propias de Shieldon, advertencia para un componente o una etapa de la aplicación | El visitante al que deja pasar es contado, y puede ser desafiado, primero. Un componente puede hacerlo a propósito (contar a todos y luego dejar pasar una API más allá de la comprobación de cookie). |
| Una etapa que deniega o desafía (que no es un filtro y no puede permitir) se ejecuta debajo de un filtro | advertencia | La petición se cuenta primero, y el filtro puede desafiarla o bloquearla en su lugar. |
| Una consulta DNS que no puede permitir se ejecuta antes que una etapa más barata que deniega | advertencia | La petición que la etapa barata denegaría cuesta una consulta. |
| Todas las etapas están desactivadas | advertencia | Se deja pasar cada petición. |

Otras protegen lo que un administrador espera de las etapas propias de
Shieldon, según su id:

| Hallazgo | Tipo | Por qué |
|---|---|---|
| Las reglas almacenadas (`rule_list`) se ejecutan debajo de una etapa que bloquea (que no es un filtro), distinta de la regla de IP y de una etapa que puede permitir (la fila siguiente) | error | Una dirección permitida con `AllowIp` todavía puede ser bloqueada. |
| Una etapa que puede permitir, distinta de la regla de IP, se ejecuta encima de las reglas almacenadas | error para los rastreadores de confianza, advertencia para un componente o una etapa de la aplicación | Quien entra por ella se salta los bloqueos manuales y temporales. |
| La regla de IP (`ip`) se ejecuta debajo de una etapa que bloquea, distinta de las reglas almacenadas | error | Su lista de permitidos deja de prevalecer. |
| Las reglas almacenadas se ejecutan encima de la regla de IP | advertencia | Un bloqueo prevalece sobre la lista de permitidos por IP. |
| Un componente o una etapa de la aplicación que puede permitir se ejecuta encima de la regla de IP | advertencia | Quien entra por ella se salta la lista de denegados por IP. |
| Una etapa que bloquea (que no es un filtro) y no puede permitir, distinta de la regla de IP, las reglas almacenadas y una etapa que solicita bloqueos, se ejecuta encima de los rastreadores de confianza | advertencia | Un motor de búsqueda real con el que coincide queda bloqueado antes de ser verificado. |
| Una etapa que solicita bloqueos (el honeypot, las sondas de escáneres) se ejecuta encima de una etapa que puede permitir, distinta de la regla de IP y las reglas almacenadas | advertencia | A quien esa etapa dejaría entrar, como un rastreador de confianza, se le bloquea en su lugar. |
| El límite de usuarios en línea se ejecuta sin el filtro de frecuencia por encima | advertencia | Un bot que descarta su cookie ocupa un puesto en cada petición. |
| Las reglas almacenadas están desactivadas mientras los bloqueos temporales están activados | advertencia | Los bloqueos se guardan y nada actúa sobre ellos. |

Así que mantenga el [honeypot](honeypot.md#where-it-sits-in-the-order) y
las [sondas de escáneres](scanner-probes.md#hits-that-do-not-ban) debajo
de la regla de IP, las reglas almacenadas y los rastreadores de confianza.

Las advertencias que relajan el firewall (un componente o una etapa de la
aplicación que puede permitir encima de las reglas almacenadas o de la
regla de IP, las reglas almacenadas desactivadas mientras los bloqueos
temporales están activados, todas las etapas desactivadas) lo indican
mediante `finding.problem.needs_confirmation()`: una página de
administración propia debería volver a pedir la contraseña antes de
guardarlas, como hace el panel de PHP.

## Cambiar el orden en tiempo de ejecución {#changing-the-order-at-run-time}

`ArrangePipeline` guarda un nuevo orden y los interruptores: primero se
ejecuta la evaluación; un orden con un error lanza `PipelineRefused` (sus
`findings` explican por qué) y no se guarda nada; en caso contrario, solo
se escribe lo que difiere de la configuración mediante
[`UpdateSettings`](configuration.md#changing-a-setting), de modo que cada
servidor lo lee a partir de la siguiente petición:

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

`order` nombra cada etapa una vez y `disabled` cada etapa que queda
desactivada después; cualquier etapa que no incluya se activa.

`layout.reset()` devuelve el layout sin nada guardado, y
`layout.to_settings()` los valores que guardar y las claves que olvidar
para un layout propio. Dos personas que guardan a la vez pueden pasar cada
una la comprobación por separado; use un bloqueo propio alrededor del
cambio si su página de administración lo permite.

## Componentes construidos a partir de datos {#components-built-from-data}

Un componente es una etapa construida a partir de datos en lugar de
código: un nombre, para qué sirve, de una a 20 condiciones, si una
petición debe cumplir todas ellas o cualquiera, y luego permitirla,
denegarla o desafiarla. `ComponentStage` lo ejecuta en su propia posición
dentro del pipeline, como `component:<id>`. Una condición lee la ruta (es,
empieza por, coincide con un patrón), el método, una cabecera (se envía,
es, contiene), el agente de usuario (contiene, es) o la dirección (en un
rango IPv4 o IPv6), y puede negarse.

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

`Component.from_dict()` lo comprueba todo y lanza `InvalidComponent` (un
`ValueError` cuyo `field` nombra lo que está mal) con datos que no
encajan, como una fila editada a mano. Para que participen en un layout,
dé a cada uno un `PipelineEntry(component.describe(), StageSource.PANEL,
False, component=component)`; un componente nuevo comienza desactivado.
Guárdelos en un almacén propio que cumpla el contrato
`ComponentRepository` (como máximo 100, `Component.MAX_COMPONENTS`).

### Cómo se compara una ruta {#how-a-path-is-matched}

- La ruta de una petición se lee de dos formas, ambas decodificadas una
  vez: tal como la compara un enrutador (`Visitor.router_path`: se recorta
  la `/` final y luego se decodifica, de modo que se conservan un `//`
  inicial, `.`, `..` y una `/` codificada), y resuelta
  (`Visitor.normalized_path`), con todo ello colapsado. Así, `/%61dmin` y
  `/admin/` son `/admin` en ambos casos, mientras que `/x/../admin`,
  `//admin` y `/admin%2F` son otras rutas para un enrutador y `/admin` una
  vez resueltas. Como una autorización necesita ambas lecturas, esto peca de
  prudente. «Empieza por» nunca considera un segmento vacío como parte de
  lo que está debajo de la ruta, así que `/webhooks//x` no está bajo
  `/webhooks`.
- Un componente que deniega o desafía coincide cuando sus condiciones se
  cumplen en cualquiera de las dos lecturas, así que `/x/../admin` sigue
  bloqueado por una denegación sobre `/admin`; uno que permite coincide
  solo cuando se cumplen en ambas, de modo que `/x/../webhooks` o
  `/webhooks/../admin` no pueden aprovechar una autorización escrita para
  `/webhooks`. Una condición de ruta negada sigue la misma regla.
- La ruta de una condición se escribe resuelta (decodificada, sin `//`,
  `.`, `..` ni `/` final).
- «Es» compara la ruta completa; «empieza por» se detiene en un segmento,
  de modo que `/webhooks` coincide con `/webhooks` y `/webhooks/github`
  pero no con `/webhooksevil`; el `*` de un patrón representa cualquier
  secuencia de caracteres, `/` incluida.
- Un método `GET` también coincide con `HEAD`, que todos los frameworks
  responden como un `GET`.

No hay expresiones regulares, así que una condición no puede volverse
lenta; un patrón contiene como máximo 8 `*`. Una petición que un
componente bloquea recibe el motivo `custom_rule` y el nombre del
componente como detalle. Los componentes no pueden leer la cadena de
consulta ni el cuerpo (un `Visitor` no guarda ninguno de los dos). Para
cualquier cosa que una condición no pueda expresar, escriba una
[etapa propia](extending.md#your-own-stage).

## Probar una petición {#try-a-request}

`PipelineTrial` ejecuta una petición de ejemplo a través de un layout e
indica qué etapa la decidiría y por qué. Solo se ejecutan las etapas que
se comprueban en memoria (las reglas de IP, de agente de usuario y de
cabeceras, el honeypot, las sondas de escáneres, los componentes y una
etapa propia que así lo declare): las reglas almacenadas, los rastreadores
de confianza, la regla de DNS inverso y los filtros se omiten, de modo que
una prueba no cuenta, no guarda ni consulta nada.

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## Véase también {#see-also}

- [Cómo funciona](how-it-works.md): las etapas y sus veredictos.
- [Extensión](extending.md): etapas propias, que participan en el layout y
  en la comprobación.
- [Configuración](configuration.md#run-time-settings): los ajustes que lee
  el layout.
