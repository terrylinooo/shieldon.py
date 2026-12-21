# Расширение функциональности

[Вся документация](README.md)

Shieldon спроектирован так, чтобы его можно было расширять в нескольких чётко
определённых точках. На этой странице описаны создание собственного этапа и
его описание, запрос блокировки из этапа, добавление драйвера CAPTCHA,
добавление runtime-настроек и замена хранилищ.

## Собственный этап {#your-own-stage}

Этап — это любой объект с методом `inspect(visitor)`, возвращающим `Verdict`
или `None` (контракт `shieldon.inspection.stage.Stage`). Поместите его в
конвейер туда, где ему место. Если этап ведёт подсчёт по каждому посетителю,
добавьте ему также метод `reset(visitor)` (`Resettable`), чтобы после
успешного прохождения CAPTCHA его счётчик начинался заново. В вердиктах
указывайте `Reason.CUSTOM_RULE` и поясняйте в деталях, какое именно правило
сработало: журналы показывают оба значения, а встроенные причины
зарезервированы за встроенными этапами.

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

Возвращайте `None`, чтобы передать решение следующему этапу. Если ни один этап
не вынес решения, итоговый вердикт конвейера равен `Verdict.undecided_allow()`,
его действие — `Action.ALLOW`: проверяйте вердикт через `is_allowed()` или его
`action`, но никогда не сравнивайте его с `Verdict.allow()`.

Этап выполняется при каждом запросе, в потоке этого запроса: делайте его
дешёвым, а всё медленное (базу данных, DNS) прячьте за кешем. Он не должен
выбрасывать исключение для запроса, который не может классифицировать: этап,
выбросивший исключение, приводит к ошибке запроса, так как файрвол
закрывается при отказе (fails closed).

### Описание этапа {#describing-your-stage}

Чтобы задать этапу название, описание, параметры и перечень выносимых
решений, наследуйте его вместо этого от `DescribedStage`: его метод класса
`describe()` считывается без создания экземпляра этапа, поэтому отключённый
этап ничего не стоит. Идентификатор `id` используется в сохранённом порядке
этапов (строчная буква, далее строчные буквы, цифры, `_`, `.` и `-`, не более
64 символов), поэтому не меняйте его после выпуска;
[проверка порядка](rule-components.md#the-order-check) оценивает этап по его
виду, вердиктам и стоимости выполнения.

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

Параметр `settings` перечисляет префиксы ключей runtime-настроек, которые
служат параметрами этапа ([собственные настройки](#your-own-settings)), чтобы
ваша собственная страница администрирования могла показывать их рядом с
этапом. `StageCost.MEMORY` сообщает `PipelineTrial`, что этап можно запускать
на пробном запросе; указывайте это, только если этап читает лишь сам запрос и
ничего не сохраняет.

### Запрос блокировки {#asking-for-a-ban}

Этап может попросить файрвол заблокировать посетителя — так работают ловушка
honeypot и этап запросов сканеров: верните
`Verdict.deny(reason, ban=BanRequest.for_seconds(3600))` (или
`BanRequest.for_good()`) и укажите `bans=True` в описании этапа, чтобы
проверка порядка предупреждала, если этап стоит выше этапа, пропускающего
посетителей. `BanRequest.for_seconds(3600).waiting_for(3, 600)` ожидает
третьего такого запроса с данного адреса в течение 600 секунд; запросы
подсчитываются в хранилище счётчиков, которое вы передаёте `RequestedBans`.
Внутренние адреса никогда не блокируются, а ручная блокировка никогда не
заменяется. О такой блокировке отправляется [оповещение](alerts.md) с типом
`stage_ban`; бессрочная блокировка отправляется на
[периферийные файрволы](edge-firewalls.md).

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

## Собственная CAPTCHA {#your-own-captcha}

Драйвер — это любой объект с методом `form(visitor, options)`, возвращающим
HTML полей для формы проверки, и методом `verify(visitor, input)`, который
сообщает, решают ли отправленные поля задачу (контракт `CaptchaInterface`).
Наследуйте его от `HasStyles` (один метод, `styles()`), если его форме нужна
таблица стилей; middleware помещает её в `<head>` страницы проверки.
Передайте его `Guard`, как любой другой драйвер:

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

Настоящий драйвер привязывает свой ответ к посетителю и позволяет
использовать его только один раз, как это делают самостоятельно размещаемые
драйверы со своими подписанными токенами и хранилищем счётчиков; экранируйте
всё, что он помещает в форму.

## Собственные настройки {#your-own-settings}

Добавьте настройки в схему, чтобы ваши собственные параметры можно было
изменять во время работы и чтобы они проверялись так же, как настройки
Shieldon:

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

Передайте схему в `Settings.resolve()` и `UpdateSettings`; см.
[Настройки времени выполнения](configuration.md#run-time-settings).

## Другие хранилища {#other-stores}

Каждое хранилище — это контракт (`typing.Protocol` в `shieldon.contracts`),
поэтому собственному хранилищу не нужен базовый класс:

| Контракт | Реализации Shieldon | Что хранит |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`, `InMemoryRuleRepository` | Блокировки и разрешения. |
| `LogRepository` | `SqlLogRepository`, `InMemoryLogRepository` | Заблокированные запросы. |
| `SettingsRepository` | `SqlSettingsRepository`, `InMemorySettingsRepository` | Настройки времени выполнения. |
| `EdgeStateRepository` | `SqlEdgeStateRepository`, `InMemoryEdgeStateRepository` | Запуски синхронизации с периферией. |
| `CounterStore` | `SqlCounterStore`, `CacheCounterStore`, `InMemoryCounterStore` | Счётчики и пулы. |
| `Cache` | нет: напишите свой поверх вашего кеша, см. [Хранилище](storage.md#a-cache-of-your-own) | То, что хранят `CacheCounterStore` и `CachedResolver`. |
| `ComponentRepository` | нет | [Компоненты](rule-components.md#components-built-from-data). |
| `HostnameResolver` | `SystemResolver`, `CachedResolver` | DNS-запросы. |
| `EventDispatcherInterface` | `EventDispatcher` | События: любой объект с методом `dispatch(event)`. |

Набор тестов запускает одни и те же контрактные тесты для каждого хранилища,
поставляемого с Shieldon; запустите их и для своего хранилища из репозитория
пакета.

## См. также {#see-also}

- [Принцип работы](how-it-works.md): конвейер, к которому присоединяется
  ваш этап.
- [Компоненты правил](rule-components.md): проверка порядка и пробный запуск.
- [PORTING.md](../../../PORTING.md): как порт следует исходному коду на PHP.
