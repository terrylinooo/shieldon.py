# Компоненты правил

[Вся документация](README.md)

В пакете для PHP страница «Компоненты правил» в панели администратора задаёт
порядок этапов проверки, включает и выключает их и позволяет создавать новые
компоненты без написания кода. В порте для Python панели нет, но в нём есть
все составные части, на которых построена эта страница, поэтому вы можете
предоставить те же возможности своим администраторам или оставить всё в
коде. На этой странице описано, откуда берётся порядок этапов, как работает
проверка порядка, как изменить порядок во время работы, как устроены
компоненты, построенные из данных, и как выполняется пробный прогон запроса
через конвейер. Подробности о самих этапах см. в разделе
[Принцип работы](how-it-works.md).

## Откуда берётся порядок {#where-the-order-comes-from}

Простейший конвейер — это список, который вы передаёте в
`InspectionPipeline`: этапы выполняются в этом порядке, а этап, который вы не
включили в список, ничего не стоит. Чтобы порядок можно было менять без
развёртывания, опишите конвейер как `PipelineLayout`: настроенные вами этапы,
собственные этапы Shieldon (`BuiltinStages.CLASSES`) и ваши компоненты, а
поверх них — то, что сохранено в трёх настройках времени выполнения:

- `pipeline.order`: порядок, который сохраняется только тогда, когда он
  отличается от порядка по умолчанию.
- `pipeline.enabled` и `pipeline.disabled`: этапы, включённые или
  выключенные относительно значения по умолчанию. Этап, который никогда не
  переключали, продолжает следовать конфигурации.

Они объединяются с конфигурацией каждый раз, когда вы собираете раскладку:

- Если ничего не сохранено, настроенные этапы выполняются в своём порядке.
  Собственные этапы Shieldon, не включённые в конфигурацию, тоже
  перечисляются — в выключенном состоянии, после встроенного этапа, который
  предшествует им в порядке по умолчанию; компоненты располагаются перед
  первым фильтром, в выключенном состоянии.
- Сохранённый порядок сохраняется. Этап, добавленный позже (класс,
  добавленный в конфигурацию, новый компонент), помещается после этапа,
  который предшествует ему в порядке по умолчанию; исчезнувший этап
  пропускается и попадает в список `layout.unknown`.
- Этап из `pipeline.disabled` выключен, этап из `pipeline.enabled` включён,
  а любой другой включён, если он указан в конфигурации.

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

Создаются только включённые этапы, поэтому у выключенного этапа никогда не
вызывается конструктор, а его некорректные параметры не могут нарушить
обработку запроса. `layout.entries` перечисляет все этапы, включённые и
выключенные, вместе с их описанием (имя, по какому признаку этап принимает
решение, во что он обходится на одном запросе) — именно это показывала бы
ваша собственная страница администрирования. Для `PipelineEntry`
собственного этапа укажите источник `StageSource.APP`.

## Проверка порядка {#the-order-check}

`OrderJudge().judge(layout, temporary_bans)` оценивает включённые этапы по
порядку и возвращает найденные замечания; `finding.is_error()` сообщает,
какие из них должны приводить к отклонению. Оцениваются только этапы, которые
сообщают о своём поведении
([`DescribedStage`](extending.md#describing-your-stage)).

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

Некоторые правила применяются к любому этапу на основании того, что он о
себе заявляет:

| Замечание | Тип | Почему |
|---|---|---|
| Этап, способный пропускать, выполняется после фильтра | ошибка для собственных этапов Shieldon, предупреждение для компонента или этапа приложения | Посетитель, которого он пропускает, сначала учитывается в счётчиках и может быть отправлен на проверку. Для компонента это может быть намеренным (считать всех, а затем пропустить API мимо проверки cookie). |
| Этап, который отклоняет или отправляет на проверку (не фильтр и не способный пропускать), выполняется после фильтра | предупреждение | Запрос сначала учитывается в счётчиках, и фильтр может сам отправить его на проверку или заблокировать. |
| Этап с DNS-запросом, не способный пропускать, выполняется перед более дешёвым этапом, который отклоняет | предупреждение | Запрос, который дешёвый этап отклонил бы сам, обходится в лишний DNS-запрос. |
| Все этапы выключены | предупреждение | Все запросы пропускаются. |

Другие правила защищают то, чего администратор ожидает от собственных
этапов Shieldon (по их идентификаторам):

| Замечание | Тип | Почему |
|---|---|---|
| Сохранённые правила (`rule_list`) выполняются после блокирующего этапа (не фильтра), кроме правила IP и этапа, способного пропускать (следующая строка) | ошибка | Адрес, разрешённый через `AllowIp`, всё равно может быть заблокирован. |
| Этап, способный пропускать, кроме правила IP, выполняется перед сохранёнными правилами | ошибка для доверенных краулеров, предупреждение для компонента или этапа приложения | Пропускаемый им клиент обходит ручные и временные блокировки. |
| Правило IP (`ip`) выполняется после блокирующего этапа, кроме сохранённых правил | ошибка | Его список разрешений перестаёт иметь приоритет. |
| Сохранённые правила выполняются перед правилом IP | предупреждение | Блокировка берёт верх над списком разрешённых IP. |
| Компонент или этап приложения, способный пропускать, выполняется перед правилом IP | предупреждение | Пропускаемый им клиент обходит список запрещённых IP. |
| Блокирующий этап (не фильтр), не способный пропускать, кроме правила IP, сохранённых правил и этапа, запрашивающего блокировки, выполняется перед доверенными краулерами | предупреждение | Настоящий поисковый робот, подпадающий под него, блокируется до проверки. |
| Этап, запрашивающий блокировки (honeypot, запросы сканеров), выполняется перед этапом, способным пропускать, кроме правила IP и сохранённых правил | предупреждение | Тот, кого этот этап должен был пропустить, например доверенный краулер, вместо этого блокируется. |
| Лимит онлайн-сессий работает без фильтра частоты перед ним | предупреждение | Бот, сбрасывающий cookie, занимает новое место при каждом запросе. |
| Сохранённые правила выключены, пока включены временные блокировки | предупреждение | Блокировки сохраняются, но ничто на них не реагирует. |

Поэтому держите [honeypot](honeypot.md#where-it-sits-in-the-order) и
[запросы сканеров](scanner-probes.md#hits-that-do-not-ban) после правила IP,
сохранённых правил и доверенных краулеров.

Предупреждения, которые ослабляют файрвол (компонент или этап приложения,
способный пропускать, перед сохранёнными правилами или правилом IP;
выключенные сохранённые правила при включённых временных блокировках; все
этапы выключены), сообщают об этом через
`finding.problem.needs_confirmation()`: ваша собственная страница
администрирования должна повторно запрашивать пароль перед их сохранением,
как это делает панель PHP.

## Изменение порядка во время работы {#changing-the-order-at-run-time}

`ArrangePipeline` сохраняет новый порядок и переключатели: сначала
выполняется проверка, порядок с ошибкой вызывает `PipelineRefused` (его
`findings` объясняют причину), и ничего не сохраняется; в противном случае
через [`UpdateSettings`](configuration.md#changing-a-setting) записывается
только то, что отличается от конфигурации, поэтому каждый сервер читает это
со следующего запроса:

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

`order` перечисляет каждый этап ровно один раз, а `disabled` — каждый этап,
который после этого будет выключен; любой этап, не указанный в нём,
включается.

`layout.reset()` возвращает раскладку без сохранённых изменений, а
`layout.to_settings()` — значения, которые нужно сохранить, и ключи, которые
нужно удалить, для вашей собственной раскладки. Два человека, сохраняющих
изменения одновременно, могут каждый по отдельности пройти проверку; если
ваша страница администрирования такое допускает, оберните изменение
собственной блокировкой.

## Компоненты, построенные из данных {#components-built-from-data}

Компонент — это этап, построенный из данных, а не из кода: имя, назначение,
от 1 до 20 условий, должен ли запрос удовлетворять всем условиям или любому
из них, а затем действие — пропустить, отклонить или отправить на проверку.
`ComponentStage` выполняет его на отведённом ему месте в конвейере как
`component:<id>`. Условие проверяет путь (равен, начинается с, соответствует
шаблону), метод, заголовок (передан, равен, содержит), User-Agent (содержит,
равен) или адрес (в диапазоне IPv4 или IPv6) и может быть инвертировано.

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

`Component.from_dict()` проверяет всё и вызывает `InvalidComponent`
(`ValueError`, чьё поле `field` указывает, что именно не так) для данных,
которые не подходят, например для строки, отредактированной вручную. Чтобы
компонент участвовал в раскладке, передайте для каждого
`PipelineEntry(component.describe(), StageSource.PANEL, False,
component=component)`; новый компонент изначально выключен. Храните
компоненты в собственном хранилище, реализующем контракт
`ComponentRepository` (не более 100, `Component.MAX_COMPONENTS`).

### Как сопоставляется путь {#how-a-path-is-matched}

- Путь запроса читается двумя способами, и в обоих случаях он декодируется один раз: так, как его
  сопоставляет маршрутизатор (`Visitor.router_path`: завершающий `/`
  отбрасывается, затем выполняется декодирование, поэтому начальный `//`,
  `.`, `..` и закодированный `/` сохраняются), и в разрешённом виде
  (`Visitor.normalized_path`), где они свёрнуты. Поэтому `/%61dmin` и
  `/admin/` в любом случае дают `/admin`, тогда как `/x/../admin`, `//admin`
  и `/admin%2F` для маршрутизатора — другие маршруты, а в разрешённом виде —
  `/admin`. Поскольку для пропуска нужны оба прочтения, ошибка происходит в
  безопасную сторону. «Начинается с» никогда не считает пустой сегмент
  вложенным в путь, поэтому `/webhooks//x` не находится под `/webhooks`.
- Компонент, который отклоняет или отправляет на проверку, срабатывает, если
  его условия выполняются хотя бы для одного прочтения, поэтому `/x/../admin`
  всё равно блокируется запретом на `/admin`; компонент, который пропускает,
  срабатывает, только если условия выполняются для обоих, поэтому
  `/x/../webhooks` или `/webhooks/../admin` не могут воспользоваться
  разрешением, написанным для `/webhooks`. Инвертированное условие по пути
  подчиняется тому же правилу.
- Путь в условии записывается в разрешённом виде (декодированный, без `//`,
  `.`, `..` и завершающего `/`).
- «Равен» сравнивает путь целиком; «начинается с» учитывает границы
  сегментов, поэтому `/webhooks` совпадает с `/webhooks` и
  `/webhooks/github`, но не с `/webhooksevil`; `*` в шаблоне означает любую
  последовательность символов, включая `/`.
- Метод `GET` также совпадает с `HEAD`, на который любой фреймворк отвечает
  как на `GET`.

Регулярных выражений нет, поэтому условие невозможно сделать медленным;
шаблон содержит не более 8 символов `*`. Запрос, заблокированный
компонентом, получает причину `custom_rule`, а в качестве подробностей —
имя компонента. Компоненты не могут читать строку запроса или тело (в
`Visitor` нет ни того, ни другого). Для всего, что нельзя выразить условием,
напишите [собственный этап](extending.md#your-own-stage).

## Пробный запрос {#try-a-request}

`PipelineTrial` прогоняет пример запроса через раскладку и сообщает, какой
этап принял бы по нему решение и почему. Выполняются только этапы,
работающие в памяти (правила IP, User-Agent и заголовков, honeypot, запросы
сканеров, компоненты, а также ваш этап, если он об этом заявляет):
сохранённые правила, доверенные краулеры, правило обратного DNS и фильтры
пропускаются, поэтому пробный запрос ничего не считает, не сохраняет и не
запрашивает.

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## См. также {#see-also}

- [Принцип работы](how-it-works.md): этапы и их вердикты.
- [Расширение функциональности](extending.md): собственные этапы, которые участвуют в
  раскладке и в проверке.
- [Конфигурация](configuration.md#run-time-settings): настройки, которые
  читает раскладка.
