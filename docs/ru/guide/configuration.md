# Конфигурация

[Вся документация](README.md)

Shieldon for Python настраивается в коде: вы создаёте этапы с их
параметрами и передаёте их в `Firewall`. Некоторые параметры можно также
менять во время работы: они хранятся в базе данных и накладываются поверх
вашей статической конфигурации. На этой странице перечислены параметры
каждого этапа и их значения по умолчанию, настройки времени выполнения и
способ применять их без перезапуска, а также страницы, которые видят
посетители.

## Этапы {#the-stages}

Каждый параметр — это аргумент конструктора. В таблице указано, что нужно
каждому этапу, и перечислены его параметры со значениями по умолчанию:

| Этап | Требует | Параметры (по умолчанию) |
|---|---|---|
| `IpRule` | | `allow=()`, `deny=()`, `deny_all=False`. Адреса и диапазоны CIDR, IPv4 и IPv6. |
| `RuleListRule` | репозиторий правил, часы | `escalation=None`: `Escalation(attempts=10, within=5, reset_after=1800)` превращает повторяющиеся временные блокировки в постоянные. |
| `TrustedBotRule` | резолвер, хранилище счётчиков, часы | `bots=None` (`TrustedBot.defaults()`: Google, Bing, Yahoo, Yandex, Facebook, Twitter), `deny_impostors=True`, `lookups_per_client=10` и `lookups_total=100` (в минуту; `None` — без глобального лимита), `remember_verified=3600`, `remember_impostors=300`, `ipv6_prefix=64`. |
| `HoneypotRule` | файл ловушек или набор ловушек | `ban_seconds=86400` (`None` — навсегда), `crawlers=()`, `ban_cross_site=False`. См. [Honeypot](honeypot.md). |
| `ProbeRule` | каталог проб | `ban_seconds=86400`, `ban_after=3`, `ban_window=600`, `crawlers=()`, `ban_cross_site=False`, `routes=None`. См. [Запросы сканеров](scanner-probes.md). |
| `UserAgentRule` | | `deny=()` (фрагменты в виде обычного текста, без учёта регистра), `deny_empty=False`. |
| `HeaderRule` | | `deny=None` (имя заголовка, сопоставленное с фрагментами), `require=()` (заголовки, которые обязательно должны быть отправлены, например `Accept-Language`). |
| `RdnsRule` | резолвер | `deny=()` (домены), `require_hostname=False`, `require_forward_match=False`. Если ни один параметр не задан, никаких запросов не выполняется. |
| `FrequencyFilter` | хранилище счётчиков, часы | `per_second`, `per_minute`, `per_hour`, `per_day`, по умолчанию каждый равен `None` (выключен); `ipv6_prefix=64`. |
| `CookieFilter` | хранилище счётчиков, часы | `name="ssjd"`, `value="1"`, `limit=5`, `window=3600`, `ipv6_prefix=64`. См. [JavaScript-cookie](javascript-cookie.md). |
| `RefererFilter` | хранилище счётчиков, часы | `limit=10`, `window=3600`, `ipv6_prefix=64`. |
| `MultiSessionFilter` | хранилище счётчиков | `limit=5`, `window=3600`, `ipv6_prefix=64`. |
| `SessionLimitFilter` | хранилище счётчиков | `limit=1000` посетителей онлайн, `period=300` секунд после их последнего запроса, `ipv6_prefix=64`. |

А вот что `Firewall` принимает помимо конвейера:

| Аргумент | Назначение |
|---|---|
| `events` | Диспетчер событий для журналов и [оповещений](alerts.md). `EventDispatcher` — минимальная реализация. |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)`: блокирует посетителя, отправленного на проверку, пока он не решит CAPTCHA. См. [Блокировки](how-it-works.md#bans). |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)`: сохраняет блокировки, которые запрашивают honeypot, запросы сканеров и ваши собственные этапы. Без `counters` блокирует при первом же запросе, не дожидаясь `ban_after`. |
| `clock` | Часы для времени событий; по умолчанию `SystemClock`. |

Полный конвейер в порядке, в котором имеет смысл располагать этапы
Shieldon, с лимитами по умолчанию из PHP-пакета:

```python
from shieldon.dns.system_resolver import SystemResolver
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.filters.cookie_filter import CookieFilter
from shieldon.inspection.filters.multi_session_filter import MultiSessionFilter
from shieldon.inspection.filters.referer_filter import RefererFilter
from shieldon.inspection.filters.session_limit_filter import SessionLimitFilter
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        TrustedBotRule(SystemResolver(), counters, clock),
        HoneypotRule(TrapFile("/var/lib/myapp/shieldon-honeypot.json")),
        ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
        UserAgentRule(deny=["Ahrefs", "MJ12bot", "SemrushBot", "DotBot"]),
        HeaderRule(require=["Accept"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
        CookieFilter(counters, clock),
        RefererFilter(counters, clock),
        MultiSessionFilter(counters),
        SessionLimitFilter(counters, limit=1000),
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

Уберите этапы, которые вам не нужны: этап, которого нет в списке, ничего
не стоит. Каждый конструктор проверяет свои параметры и выбрасывает
`ValueError` (или `TypeError`) для неподходящего значения, поэтому опечатка
останавливает процесс при запуске, а не незаметно ослабляет файрвол.

## Настройки времени выполнения {#run-time-settings}

`SettingsSchema.defaults()` перечисляет настройки, которые могут меняться во
время работы, и допустимые значения для каждой из них. Их ключи повторяют
конфигурацию PHP-пакета:

| Ключи | Что в них хранится |
|---|---|
| `rules.ip.allow`, `rules.ip.deny`, `rules.ip.deny_all` | Списки правила IP. |
| `rules.user_agent.*`, `rules.header.require`, `rules.rdns.*`, `rules.trusted_bots.deny_impostors` | Параметры остальных правил. |
| `filters.frequency.per_second` ... `per_day`, `filters.cookie.*`, `filters.referer.*`, `filters.multi_session.*`, `filters.session_limit.*` | Лимиты и окна фильтров. |
| `bans.temporary_seconds`, `bans.escalation.*` | Длительность временной блокировки и эскалация. |
| `honeypot.*`, `probes.*` | Блокировки, группы, шаблоны и исключения honeypot и запросов сканеров. |
| `captcha.driver`, `pages.show_reason`, `pages.contact_url`, `logs.retention_days`, `notifications.events` | Имя драйвера CAPTCHA, параметры страниц, срок хранения журналов и события для оповещений. |
| `pipeline.order`, `pipeline.enabled`, `pipeline.disabled` | Порядок этапов и их переключатели; см. [Компоненты правил](rule-components.md). |
| `edge.*` | [Периферийные файрволы](edge-firewalls.md), включая их учётные данные. |

Shieldon хранит и проверяет эти значения; ваш код читает их при создании
этапов (см. ниже), поэтому ключ, который вы никогда не читаете, ничего не
меняет. Всё, что указывает на класс, соединение или файл, намеренно
остаётся статическим: настройка ни в коем случае не должна загружать код.
Сохранённые значения находятся в `SettingsRepository`, например
`SqlSettingsRepository`.

`Settings.resolve()` возвращает действующие настройки: вашу статическую
конфигурацию (вложенные словари) с сохранёнными значениями поверх неё, при
этом каждое значение приводится к своему типу и проверяется. Строки из
переменных окружения читаются как значения своего типа ("60" как 60,
"false" как False); неподходящее значение не пропускается, а выбрасывает
`InvalidSetting` (`ValueError`, у которого `key` указывает на настройку),
поэтому опечатка никогда не ослабит файрвол незаметно.

```python
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
static = {"filters": {"frequency": {"per_second": 5, "per_minute": 60}}}

settings = Settings.resolve(static, store.all(), schema)
per_minute = settings.nullable_integer("filters.frequency.per_minute")
```

Создавайте этапы из действующих настроек, чтобы изменение, сделанное во
время работы, применялось начиная со следующего запроса, как показано ниже.

### Изменение настройки {#changing-a-setting}

Настройки изменяет `UpdateSettings`. Принимаются только ключи из схемы,
каждый со своим типом, а результат накладывается на статическую
конфигурацию до того, как что-либо будет записано, поэтому значение,
которое сломало бы следующий запрос, отклоняется уже здесь:

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=` вызывается с настройками, которые вступили бы в силу, и
  изменёнными ключами до того, как что-либо будет записано; выбросьте
  `ValueError`, чтобы отклонить изменение (например, драйвер CAPTCHA, ключей
  от которого у вас нет).
- Передайте диспетчер событий (`events=`), и после каждого изменения будет
  отправляться событие `SettingsUpdated`.
- Собственные настройки добавляются через `schema.with_settings(...)`; см.
  [Расширение функциональности](extending.md#your-own-settings).

### Применение изменений без перезапуска {#applying-changes-without-a-restart}

Вместо `Guard` middleware может принимать функцию и вызывает её один раз
на каждый запрос (ASGI-вариант — в рабочем потоке). Создайте в ней Guard из
действующих настроек, сохраните его и сбрасывайте при изменении настроек.
Событие `SettingsUpdated` отправляется только в том процессе, который внёс
изменение, поэтому ограничение по времени заставляет остальные воркеры
подтянуться:

```python
import threading
import time

from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.middleware import AsgiMiddleware, Guard


def build_guard(settings: Settings) -> Guard:
    """Your stages and Guard, from the settings in force."""
    pipeline = InspectionPipeline(
        [
            IpRule(allow=settings.strings("rules.ip.allow"), deny=settings.strings("rules.ip.deny")),
            RuleListRule(rules, clock),
            FrequencyFilter(
                counters,
                clock,
                per_second=settings.nullable_integer("filters.frequency.per_second"),
                per_minute=settings.nullable_integer("filters.frequency.per_minute"),
            ),
        ]
    )
    firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock))
    captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)

    return Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))


class CurrentGuard:
    """The Guard built from the settings in force, built again when they change."""

    def __init__(self, seconds: float = 30.0) -> None:
        self._seconds = seconds
        self._lock = threading.Lock()
        self._guard: Guard | None = None
        self._built = 0.0

    def __call__(self) -> Guard:
        with self._lock:
            if self._guard is None or time.monotonic() - self._built > self._seconds:
                self._guard = build_guard(Settings.resolve(static, store.all(), schema))
                self._built = time.monotonic()

            return self._guard

    def forget(self, event: SettingsUpdated) -> None:
        with self._lock:
            self._guard = None


current_guard = CurrentGuard()
events = EventDispatcher({SettingsUpdated: [current_guard.forget]})
update = UpdateSettings(store, schema, static, events)

app = AsgiMiddleware(app, current_guard)  # or WsgiMiddleware
```

Держите хранилища (соединение с базой данных, хранилище счётчиков) вне
`build_guard()` и используйте их совместно: заново создавать нужно только
этапы и их лимиты.

### Учётные данные {#credentials}

Учётные данные периферийных провайдеров (`edge.providers.cloudflare.api_token`,
...) тоже можно хранить в настройках, чтобы подключать периферийный файрвол
без деплоя. Они хранятся в зашифрованном виде и никогда открытым текстом:
передайте `UpdateSettings` объект `SecretBox` (`secrets=`) — объект с
методами `seal(secret) -> str` и `open(sealed) -> str` поверх вашего
собственного аутентифицированного шифрования, иначе он их отклонит. В
стандартной библиотеке нет аутентифицированного шифрования, поэтому
Shieldon не поставляет `SecretBox`: напишите его в своём приложении поверх
библиотеки, которой вы доверяете, например `Fernet` или `AESGCM` из
[cryptography](https://cryptography.io/), и храните ключ вне базы данных.
`settings.secret(key, box)` расшифровывает значение и возвращает `Secret`,
чей `repr()` никогда не показывает значение; сохранённый секрет, который
не удаётся расшифровать (ключ изменился или данные были изменены),
выбрасывает `UnreadableSecret` с именем настройки, но никогда со значением.

## Страницы, которые видят посетители {#the-pages-visitors-see}

`Guard` формирует страницу блокировки (403 или 503) и страницу проверки
(403 или 422 после неверного ответа) с помощью `DefaultPages`: простые
страницы на английском языке без внешних ресурсов. Изменить их позволяют
два аргумента:

- `pages`: объект с методами `blocked(verdict)` и
  `challenge(form, styles, options)`, каждый из которых возвращает
  HTML-документ целиком, чтобы оформить страницы в стиле и на языке вашего
  сайта. `styles` — таблица стилей CAPTCHA (она есть у слайдера) для
  элемента `<style>` в `<head>` с `options.nonce`.
  `DefaultPages(show_reason=True)` добавляет на страницу блокировки код
  причины, например `minutely_limit`.
- `form_options`: функция, которая получает посетителя и признак того, что
  его последний ответ был неверным, и возвращает `FormOptions` для CAPTCHA:
  язык (`FormOptions("zh-TW")`), тексты для каждого драйвера
  (`"image.label"`, `"pow.working"`, `"noscript"`, ...) и nonce вашей
  Content-Security-Policy, который драйверы добавляют к своим `<script>` и
  `<style>`.

```python
from shieldon.captcha.form_options import FormOptions
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.middleware.pages import DefaultPages


class SitePages:
    def blocked(self, verdict: Verdict) -> str:
        return "<!doctype html><title>Blocked</title><p>Your request was blocked.</p>"

    def challenge(self, form: str, styles: str | None, options: FormOptions) -> str:
        nonce = f' nonce="{options.nonce}"' if options.nonce else ""
        style = f"<style{nonce}>{styles}</style>" if styles else ""
        return f"<!doctype html><title>Check</title>{style}<h1>One moment</h1>{form}"


def form_options(visitor: Visitor, retry: bool) -> FormOptions:
    language = "zh-TW" if (visitor.header("Accept-Language") or "").startswith("zh") else "en"
    return FormOptions(language, nonce=None, retry=retry)


guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=SitePages(), form_options=form_options)
debug_guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=DefaultPages(show_reason=True))
```

## См. также {#see-also}

- [Установка](installation.md).
- [Блокировки, разрешения и очистка](actions.md): действия, изменяющие
  правила и настройки.
- [Расширение функциональности](extending.md#your-own-settings): собственные настройки.
