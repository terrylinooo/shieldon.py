# Запросы сканеров

[Вся документация](README.md)

Сканеры уязвимостей пробуют на каждом сайте одни и те же пути: `/.env`,
`/.git/config`, `/wp-login.php`, `/phpmyadmin/`, `/backup.sql`,
`/vendor/phpunit/.../eval-stdin.php`, имя какого-нибудь веб-шелла. Этап
`ProbeRule` отклоняет такие запросы и блокирует клиента, который не
прекращает попыток. На этой странице описаны блокировка, каталог путей,
выбор групп и написание шаблонов, а также то, почему ваши собственные
маршруты всегда имеют приоритет.

## Что делает этап {#what-it-does}

`ProbeRule` отклоняет запрос к пути из числа зондируемых сканерами, с любым
методом, с причиной `scan_probe` и блокирует клиента, как только тот сделал
`ban_after` таких запросов в течение `ban_window` секунд (по умолчанию 3 за
10 минут), на `ban_seconds` (сутки; `None` — навсегда, и тогда блокировка
также отправляется в [периферийные файрволы](edge-firewalls.md)). Каждый
такой запрос отклоняется в любом случае: счётчик лишь щадит человека,
который перешёл по одной устаревшей ссылке, тогда как сканер пробует
десятки путей.

- Счётчик хранится в хранилище счётчиков, которое вы передаёте в
  `RequestedBans`, поэтому он общий для ваших серверов, если общее
  хранилище. Без хранилища счётчиков `RequestedBans` блокирует при первом же
  запросе.
- Он суммирует текущее окно и предыдущее, поэтому сканер, который
  распределяет запросы так, чтобы они попадали на границу окна, всё равно
  учитывается.
- IPv6-клиент учитывается по его сети (`ipv6_prefix`, по умолчанию /64), как
  в фильтре частоты; каждый адрес, попавший под счётчик, блокируется.
- О блокировке отправляется [оповещение](alerts.md) типа `probe_ban`; на
  публичном сайте не включайте его в `kinds` оповещений, поскольку запросы
  сканеров — это фоновый шум любого публичного сайта.

Middleware видит каждый запрос, поэтому каждый запрос сканера доходит до
этапа независимо от ваших маршрутов.

![Как запрос сканера встречается с файрволом: middleware видит каждый запрос раньше вашего маршрутизатора; этап запросов сканеров сравнивает путь с каталогом, пропускает путь, который обслуживает ваше приложение (AppRoutes), а остальные отклоняет с кодом 403, записываемым в журнал как scan_probe, и блокирует адрес на сутки при третьем таком запросе за 10 минут.](../../images/probes.svg)

## Каталог {#the-catalogue}

Пути разбиты на группы, которые хранятся в
`shieldon.probes.default_catalogue.DefaultCatalogue` и обновляются вместе с
пакетом:

| Группа | Примеры |
|---|---|
| `dotfiles` | `.env`, `.env.*`, `.git/`, `.svn/`, `.aws/`, `.ssh/`, `.htpasswd`, `.DS_Store`, `.idea/`, на любой глубине |
| `wordpress` | `wp-login.php`, `xmlrpc.php`, `wp-config*`, `wp-admin/`, `wp-includes/`, `wp-content/plugins/` (но не `wp-content/uploads`) |
| `db_admin` | `phpmyadmin*/`, `adminer*.php` на любой глубине; `/pma/`, `/adminer/` от корня |
| `server_info` | `phpinfo.php`, `info.php`, `server-status` |
| `cms` | Пути Drupal, Joomla, Magento, TYPO3 и других CMS |
| `frameworks` | `_ignition/`, `telescope/`, `horizon/`, `_debugbar/`, `vendor/phpunit/`; `/actuator/` от корня |
| `config_files` | `config.json`, `config.php.bak`, `web.config`, `docker-compose.yml`, `appsettings.json` |
| `backups` | `*.sql` и его архивы, `backup.zip`, `site.tar.gz` и другие копии, оставленные редакторами; `/backup/`, `/backups/` от корня |
| `webshells` | `shell*.php`, `c99.php`, `wso*.php`, `alfa*.php` |
| `devices` | Пути маршрутизаторов, VPN-шлюзов, Exchange, Tomcat, WebLogic и Solr |
| `php_files` | любой URL с `.php`, `.asp`, `.aspx` или `.jsp`; по умолчанию выключена |

Шаблон, представляющий собой обычное слово (`backups`, `adminer`,
`actuator`), совпадает только от корня, поэтому `/settings/backups` остаётся
вашим. Сайт на Python не отдаёт файлов `.php`, поэтому включать `php_files`
там обычно безопасно, и эта группа ловит все запросы к PHP, которые не
названы в других группах.

## Выбор групп и шаблонов {#choosing-groups-and-patterns}

`DefaultCatalogue.groups()` возвращает поставляемые группы без тех, что
выключены по умолчанию (`DefaultCatalogue.OFF`, то есть `php_files`); вместо
этого можно передать имена групп, которые нужно исключить. `ProbeCatalogue`
принимает группы в том порядке, в котором они проверяются, а также
исключения: пути, которые никогда не считаются запросами сканеров,
например те, что ваш веб-сервер отдаёт в обход приложения, или те, что
раньше обслуживались (сайт, ушедший с WordPress, хранит старые ссылки на
`/wp-content/...`).

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

probes = ProbeCatalogue(
    {
        "custom": ["/old-admin/"],  # your own patterns, tried first
        **DefaultCatalogue.groups(off=["devices"]),  # every group but devices, php_files on
    },
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes.
        ProbeRule(probes, ban_seconds=86400, ban_after=3, ban_window=600),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)

print(probes.find("/api/.env"))  # which group and pattern take a path, or None
```

Создавайте каталог один раз, при запуске: именно тогда он компилирует свои
шаблоны. `probes.find(path)` сообщает, какой шаблон захватывает путь, — это
аналог тестера, который предлагает панель PHP. Он принимает путь в том
виде, в каком его видит этап, — декодированным и разрешённым (`/.env`, а не
`/%2eenv`); для необработанного пути запроса передайте
`visitor.normalized_path` посетителя. Настройки времени выполнения
`probes.disabled_groups`, `probes.enabled_groups`, `probes.patterns`,
`probes.exceptions` и ключи блокировки хранят те же параметры, если вы
захотите дать администратору возможность их менять; см. раздел
[Конфигурация](configuration.md#run-time-settings).

## Написание шаблона {#writing-a-pattern}

Шаблон записывается так же, как шаблоны в каталоге, без регулярных
выражений:

| Шаблон | Совпадает с |
|---|---|
| `/wp-login.php` | Этим путём от корня. |
| `/wp-admin/` | Завершающий `/`: с этим путём и всем, что находится под ним. |
| `/*.sql` | `*` означает любые символы в пределах одного сегмента. |
| `**/.env` | Первый сегмент `**` совпадает на любой глубине: одинаково с `/.env`, `/api/.env` и `/django/core/.env`. |

Регистр букв не учитывается. Шаблон должен содержать не менее 3 символов,
помимо `*` и `/`, и не более 8 звёздочек, чтобы ни один шаблон не мог
захватить все пути; неподходящий шаблон вызывает `InvalidProbePattern`.
Шаблон не может заканчивать сегмент точкой, поскольку ни один сравниваемый
путь её не сохраняет.

Пути сравниваются в декодированном и разрешённом виде: `\` читается как `/`,
каждый сегмент обрезается на байте NUL и избавляется от завершающих точек и
пробелов, поэтому `/%2eenv`, `//.env`, `/x/../.env`, `/.ENV` и `/.env.` — это
всё `/.env`.

## Маршрут приложения всегда в приоритете {#a-route-of-your-app-always-wins}

Путь, который обслуживает ваше приложение, никогда не считается запросом
сканера, что бы ни говорили шаблоны: приложение, которое отдаёт `/info.php`,
сохраняет его. Передайте в `ProbeRule` свои маршруты в виде `AppRoutes` —
объекта с одним методом `answering(visitor)`, который возвращает маршрут,
обслуживающий путь посетителя, или `None`. `StaticAppRoutes` принимает
список путей, записанных как шаблоны:

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

Или обратитесь к маршрутизатору своего фреймворка. `AppRoutes` не должен
вызывать исключений и не должен учитывать маршрут, который отвечает на что
угодно (универсальный маршрут вроде `/<path:anything>`, запасной обработчик):
иначе любой путь считался бы вашим.

```python
from shieldon.inspection.visitor import Visitor
from werkzeug.exceptions import HTTPException

from myproject.app import app  # a Flask app


class FlaskRoutes:
    """The Flask route that serves a visitor's path, catch-alls left out."""

    def answering(self, visitor: Visitor) -> str | None:
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, _ = adapter.match(visitor.normalized_path, method=visitor.method)
        except HTTPException:
            return None
        return None if endpoint == "catch_all" else endpoint


stage = ProbeRule(probes, routes=FlaskRoutes())
```

Этап спрашивает только о пути, который захватил какой-либо шаблон, поэтому
при обычных запросах к маршрутизатору не обращаются. Без `routes` только
исключения определяют, какие пути принадлежат вам.

### Одностраничные приложения и универсальные маршруты {#single-page-apps-and-catch-all-routes}

Одностраничное приложение или универсальный маршрут направляет каждый путь в
один обработчик, поэтому ни один путь из каталога никогда не бывает
«вашим», и этап отклоняет каждый такой запрос до того, как сработает
обработчик. Если ваш фронтенд обрабатывает путь, указанный в каком-либо
шаблоне (страница `/backups`, экран `/adminer`), добавьте его в исключения
или выключите его группу; `probes.find()` подскажет, какой шаблон
захватывает путь.

## Обращения без блокировки {#hits-that-do-not-ban}

Остальное работает так же, как для [honeypot](honeypot.md#hits-that-do-not-ban):

- Внутренний адрес получает отказ, но никогда не блокируется.
- Ручная блокировка остаётся без изменений.
- Клиент, который выдаёт себя за доверенный краулер по User-Agent (одному из
  переданных вами `crawlers`) и не прошёл проверку, блокируется не более чем
  на 10 минут.
- Запрос браузера, сделанный для другого сайта (`<img>` на чьей-то странице,
  указывающий на `/.env`), отклоняется, но не приводит к блокировке, если
  только вы не передали `ban_cross_site=True`; о том, что этот переключатель
  ловит и чего не ловит, см. раздел
  [Блокировка запросов, сделанных для других сайтов](cross-site-bans.md).

Держите этап после правила IP, сохранённых правил и доверенных краулеров;
внесите свои сканеры безопасности в список разрешённых, прежде чем
направлять их на сайт. Страница, закэшированная перед приложением (CDN,
статический файл, который отдаёт веб-сервер), никогда не доходит до Python;
так же, как и запрос сканера, на который веб-сервер отвечает сам, например
`/.git/config` при правиле, запрещающем файлы, начинающиеся с точки.

## См. также {#see-also}

- [Honeypot](honeypot.md).
- [Блокировка запросов, сделанных для других сайтов](cross-site-bans.md).
- [Компоненты правил](rule-components.md#try-a-request): проверка пути на
  конвейере.
