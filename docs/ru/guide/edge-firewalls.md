# Периферийные файрволы

[Вся документация](README.md)

Shieldon решает, кто заблокирован; периферийный файрвол (Cloudflare, AWS WAF,
Google Cloud Armor, Azure WAF) может отбрасывать этих клиентов ещё до того,
как они достигнут сервера. На этой странице описано, что отправляется на
периферию и что не отправляется никогда, как настроить синхронизацию,
настройка и ограничения каждого провайдера, а также определение реального
адреса клиента за периферией.

- [Что отправляется на периферию](#what-is-pushed)
- [Что никогда не отправляется](#what-is-never-pushed)
- [Как работает синхронизация](#how-the-sync-works)
- [Настройка](#setting-it-up)
- [Провайдеры](#providers)
- [Реальный IP клиента за периферией](#the-real-client-ip-behind-an-edge)

## Что отправляется на периферию {#what-is-pushed}

- **Постоянные и ручные блокировки**: каждая ручная блокировка (со сроком
  действия или без него), временные блокировки, эскалированные в постоянные, и
  бессрочные блокировки, запрошенные этапом (от [ловушки honeypot](honeypot.md)
  или [проверок сканеров](scanner-probes.md), с `ban_seconds=None`).
  Блокировка со сроком действия, запрошенная этапом, не отправляется: она
  создавала бы лишнюю ротацию периферийного списка и могла бы вытеснить ручные
  блокировки за пределы лимита.
- **Временные блокировки остаются в приложении.** Файрвол отправляет таких
  посетителей на проверку, а решение CAPTCHA снимает блокировку, чего клиент,
  отброшенный на периферии, сделать никогда бы не смог.
- **Сначала ручные блокировки, затем самые свежие, в пределах лимита**
  (`max_entries`, по умолчанию 1 000), чтобы автоматические блокировки никогда
  не вытесняли ручную блокировку. Более старые блокировки сверх лимита остаются
  у файрвола, который по-прежнему их отклоняет. Задавайте лимит в пределах
  ограничений провайдера (см. раздел о каждом [провайдере](#providers)).

`DesiredBlocklist.pushes(rule)` служит проверкой: он сообщает, отправляет ли
синхронизация сохранённое правило.

## Что никогда не отправляется {#what-is-never-pushed}

Запись никогда не отправляется на периферию, если у неё есть хотя бы один общий
адрес со следующими диапазонами и списками:

- диапазоны специального назначения: private, loopback, link-local, CGNAT,
  documentation, benchmarking, multicast и reserved;
- `never_block`: указанные вами адреса и диапазоны, например собственные
  адреса сервера, его балансировщиков нагрузки и офиса;
- `allowed`: список разрешённых IP, который использует ваш `IpRule`;
- краулер, подтверждённый правилом `TrustedBotRule`, если вы передаёте его
  `is_verified` как `is_trusted_bot`.

## Как работает синхронизация {#how-the-sync-works}

Каждый запуск считывает список провайдера, сравнивает его с блокировками,
которые должны там находиться, и применяет разницу, начиная с удалений: снятые
и истекшие блокировки удаляются из списка, а сбойный запуск, простой
провайдера или ручная правка исправляются при следующем запуске. Shieldon
удаляет всё, что не добавлял сам, поэтому **выделите для Shieldon отдельный
список**, который блокируется одним правилом WAF. Облачный SDK не требуется:
со всеми провайдерами Shieldon общается через HTTP-клиент стандартной
библиотеки, запросы к AWS подписываются по Signature Version 4, а ключ
сервисного аккаунта Google — встроенным RSA-подписчиком. Ничего из этого не
выполняется на пути обработки запроса, поэтому недоступность периферии никогда
не замедляет ваш сайт.

## Настройка {#setting-it-up}

Запускайте синхронизацию из cron, например каждые пять минут, на одном
сервере, с тем же хранилищем правил, что и у вашего приложения:

```python
import os
import sys

from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient

http = UrllibEdgeHttp(UrllibClient(timeout=10))

sync = EdgeSync(
    DesiredBlocklist(
        rules,
        # Never pushed: your own servers and load balancers, and the list IpRule allows.
        EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config.IP_ALLOW),
        max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
    ),
    EdgeProviders.from_settings(
        http,
        {
            "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN"),
            "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID"),
            "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID"),
        },
    ),
)

# python shieldon_edge.py --dry-run shows the difference and changes nothing.
for result in sync.run(dry_run="--dry-run" in sys.argv).values():
    print(result.summary())
```

- `EdgeProviders.from_settings()` создаёт провайдера для каждого полного
  набора настроек и пропускает те, чьи настройки пусты или отсутствуют.
  Провайдер, который задан, но задан некорректно, пропускается с сообщением
  (`InvalidEdgeSetting` с указанием проблемного ключа передаётся в его
  callable `report` или в логгер `shieldon.edge`), а остальные продолжают
  синхронизироваться. Ключи каждого провайдера перечислены в разделе
  [Провайдеры](#providers).
- `run()` никогда не выбрасывает исключение из-за провайдера: каждый результат
  сообщает, что изменилось (`added`, `removed`, `held`, `excluded`,
  `over_cap`), а при сбое — почему (`error`), с замаскированными учётными
  данными; `summary()` выдаёт одну строку.
- Запускайте для каждого списка только одну синхронизацию за раз: если два
  сервера могут запустить её одновременно, используйте собственную блокировку
  (lock).
- Чтобы блокировка попала на периферию раньше следующего запуска, запускайте
  синхронизацию и после блокировки — из потока или из вашей очереди задач, но
  никогда в самом запросе.

### Сохранение каждого запуска {#keeping-each-run}

`SyncEdge` запускает тот же `EdgeSync` и сохраняет каждый запуск в
`EdgeStateRepository` (`SqlEdgeStateRepository`) — для проверки состояния или
собственной страницы администрирования; он генерирует событие `EdgeSynced`:

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

Пробный запуск (dry run) ничего не изменяет и ничего не записывает.
Настройки времени выполнения `edge.drivers`, `edge.max_entries`, `edge.never_block`,
`edge.dry_run`, `edge.skip_trusted_bots` и `edge.providers.<provider>.<field>`
(поля описаны ниже, учётные данные хранятся зашифрованными; см.
[Конфигурация](configuration.md#credentials)) хранят те же параметры, если вы
хотите дать администратору возможность их менять.

## Провайдеры {#providers}

Имена провайдеров: `cloudflare`, `aws`, `google` и `azure`. В каждом разделе
приведены настройка с минимально необходимыми правами, параметры, которые
читает `EdgeProviders.from_settings()`, и ограничения, в рамках которых нужно
держать `max_entries`.

### Cloudflare {#cloudflare}

Один **IP-список (IP list)** уровня аккаунта, используемый одним
**пользовательским правилом WAF (WAF custom rule)** в каждой зоне, которая
должна отбрасывать клиентов.

1. Создайте пользовательский список типа IP в аккаунте (Manage Account >
   Configurations > Lists), например `shieldon_bans`. Не используйте его ни для
   чего другого: синхронизация удаляет всё, что не добавляла сама.
2. Добавьте пользовательское правило WAF в зону: выражение
   `ip.src in $shieldon_bans`, действие Block
   ([использование списков в выражениях](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)).
3. Создайте API-токен с единственным правом **Account Filter Lists Edit** для
   этого аккаунта.
4. Задайте `cloudflare_api_token`, `cloudflare_account_id` и
   `cloudflare_list_id` (по 32 шестнадцатеричных символа для каждого id; id
   списка находится в URL списка в дашборде).

Ограничения ([custom lists](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)):

- IP-список принимает IPv4-адреса и диапазоны от /8 до /32 и IPv6-адреса и
  диапазоны от /12 до /128; более широкие диапазоны отклоняются.
- Суммарно элементов во всех пользовательских списках: 10 000 на тарифах Free,
  Pro и Business, 500 000 на Enterprise; на Free доступен один пользовательский
  список. Установите `max_entries` ниже лимита вашего тарифа за вычетом
  записей в других списках.
- Не более 1 000 000 изменений элементов и не более 30 000 API-запросов на
  изменение элементов за 12 часов. Каждый пакет (batch) — это один запрос; при
  размере пакета по умолчанию 1 000 и запуске каждые пять минут оба лимита
  далеко не достигаются.

### AWS WAF {#aws-waf}

Два **IP-набора (IP sets)** — один `IPV4` и один `IPV6` (один IP-набор хранит
одну версию адресов), на каждый из которых ссылается утверждение IP set
reference в правиле Block веб-ACL. Один провайдер ведёт оба набора; если
передать ему только один набор, блокировки другой версии будут пропущены как
неподдерживаемые.

1. Создайте пустые IP-наборы в регионе веб-ACL (для CloudFront — область
   `CLOUDFRONT` в `us-east-1`), например `shieldon-v4` (IPv4) и `shieldon-v6`
   (IPv6). Не используйте их ни для чего другого.
2. Добавьте правило в веб-ACL: совпадение «IP set» по каждому набору, действие
   Block (или одно правило с оператором OR для обоих).
3. Создайте IAM-сущность для синхронизации только с такой политикой (оба ARN
   указаны на странице каждого IP-набора):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": ["wafv2:GetIPSet", "wafv2:UpdateIPSet"],
       "Resource": [
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v4/a1b2c3d4-...",
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v6/a1b2c3d4-..."
       ]
     }]
   }
   ```

   При `aws_scope`, равном `CLOUDFRONT`, наборы глобальны, поэтому их ARN имеют
   вид `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...`.
4. Задайте `aws_access_key_id`, `aws_secret_access_key`, `aws_region`,
   `aws_ipv4_set_name` с `aws_ipv4_set_id`, `aws_ipv6_set_name` с
   `aws_ipv6_set_id` и `aws_scope` (`REGIONAL` по умолчанию или `CLOUDFRONT`).
   При использовании временных учётных данных также укажите
   `aws_session_token`; они истекают, поэтому то, что запускает синхронизацию,
   должно их обновлять.

Поддерживаются коммерческие регионы и GovCloud (`us-gov-*`); регионы Китая
(`cn-*`) и изолированные регионы (`*-iso*-*`) отклоняются как ошибка настройки
`aws_region`. Адреса передаются в нотации CIDR (`192.0.2.44/32`).

Ограничения ([квоты AWS WAF](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)):
10 000 адресов в нотации CIDR на один IP-набор (жёсткий предел; провайдер
отказывается записывать больше, поэтому держите `max_entries` в пределах 10 000
на каждую версию); 100 IP-наборов на аккаунт и регион по умолчанию; один вызов
в секунду для действия Update и пять в секунду для действия Get на аккаунт и
регион — при размере пакета 10 000 запуск легко укладывается в эти рамки.

### Google Cloud Armor {#google-cloud-armor}

Правило политики безопасности Cloud Armor вмещает только десять диапазонов,
поэтому блокировки отправляются в **группы адресов (address groups)** Network
Security, на которые ссылается одно запрещающее правило. Группа бывает либо
IPv4, либо IPv6, что фиксируется при создании вместе с её вместимостью,
поэтому провайдер ведёт две группы — по одной на версию (любую из них можно не
указывать). Для групп адресов требуется **Cloud Armor Enterprise**, и работают
они только с глобальными backend-политиками безопасности.

1. Включите Network Security API (`networksecurity.googleapis.com`).
2. Создайте группы, например:

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. Добавьте запрещающее правило в backend-политику безопасности с выражением
   `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)`.
4. Создайте сервисный аккаунт и JSON-ключ для него и выдайте ему на уровне
   проекта пользовательскую роль только с правами
   `networksecurity.addressGroups.get`, `networksecurity.addressGroups.update` и
   `networksecurity.operations.get`. Предопределённая роль Compute Network
   Admin тоже подойдёт, но выдаёт гораздо больше прав.
5. Задайте `google_credentials` (сам JSON-ключ или путь к файлу с ним,
   доступному для чтения только процессу синхронизации), `google_ipv4_group`
   и/или `google_ipv6_group`, а также при необходимости `google_project_id` (по
   умолчанию берётся `project_id` из ключа) и `google_location` (`global`).

Ограничения ([квоты](https://docs.cloud.google.com/armor/quotas)): группа
вмещает до заданной при создании ёмкости — максимум 150 000 диапазонов IPv4 или
50 000 диапазонов IPv6; один вызов изменяет не более 50 000 IPv4 или 20 000
IPv6 диапазонов. Держите `max_entries` в пределах ёмкости групп; при её
превышении Google отклонит изменение, и в результате будет указана причина.

### Azure WAF {#azure-waf}

Пользовательские правила с условием `IPMatch` в WAF-политике **Front Door**
или **Application Gateway**. Провайдер управляет правилами с именами
`{prefix}1`, `{prefix}2`, ... (по умолчанию `ShieldonBans1`, ...) и
приоритетами начиная с `azure_first_priority` (по умолчанию от 90 до 99),
оставляя все остальные правила и настройки политики такими, какими он их
прочитал. Одно правило вмещает не более 600 диапазонов, поэтому блокировки
распределяются по нужному числу правил, вплоть до `azure_max_rules` (10 по
умолчанию).

1. Создайте (или выберите) WAF-политику, связанную с конечной точкой Front Door
   или Application Gateway. Оставьте свободными приоритеты от
   `azure_first_priority` до `azure_first_priority + azure_max_rules - 1`:
   синхронизация откажется запускаться, если хотя бы один из них занят другим
   правилом.
2. Зарегистрируйте приложение в Entra ID, создайте для него клиентский секрет и
   выдайте его service principal на уровне только этой политики пользовательскую
   роль с правами:
   - Front Door: `Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read`
     и `/write`;
   - Application Gateway: `Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read`
     и `/write`.
3. Задайте `azure_tenant_id`, `azure_client_id`, `azure_client_secret`,
   `azure_subscription_id`, `azure_resource_group`, `azure_policy_name`,
   `azure_policy_type` (`front_door` по умолчанию или `application_gateway`) и
   при необходимости `azure_rule_prefix`, `azure_first_priority`,
   `azure_max_rules`, `azure_values_per_rule`, `azure_match_variable` и
   `azure_ipv6` (см. ниже).

Какой адрес сравнивает правило:

- Во Front Door есть `SocketAddr` — адрес, подключившийся к Front Door, и
  `RemoteAddr` — исходный адрес клиента, обычно из `X-Forwarded-For`, который
  клиент может подделать. По умолчанию провайдер использует `SocketAddr`,
  который заблокированный клиент не может изменить. Параметр
  `azure_match_variable` должен согласовываться с заголовком, из которого
  Shieldon читает IP клиента: при `SocketAddr` читайте `X-Azure-SocketIP`
  (именно его читает `VisitorFactory.for_edge(TrustedEdge.AZURE)`), ни в коем
  случае не `X-Azure-ClientIP`, иначе Shieldon заблокирует адрес, написанный
  клиентом, а периферийное правило будет сравнивать другой. Задавайте
  `RemoteAddr` только тогда, когда перед Front Door стоит доверенный прокси и
  Shieldon читает передаваемый им адрес.
- Правила Application Gateway сравнивают `RemoteAddr` — адрес подключения, а их
  `IPMatch` принимает только IPv4; блокировки IPv6 пропускаются как
  неподдерживаемые.
- Документация Front Door не уточняет, принимает ли `IPMatch` адреса IPv6,
  поэтому там IPv6-блокировки тоже пропускаются, если не задан `azure_ipv6`;
  проверьте это на своей политике перед включением, так как отклонённая запись
  остановит и обновление IPv4-блокировок.

Ограничения: 100 пользовательских правил на политику в обоих сервисах,
разделяемых с вашими собственными правилами; 600 IP-диапазонов на
пользовательское правило (Front Door) и 540 на условие сопоставления в
Application Gateway (600 при CRS 3.2 или DRS). По умолчанию
`azure_values_per_rule` равен 600 для Front Door и 540 для Application Gateway
(максимум 600), а приоритеты в Application Gateway идут от 1 до 100. Провайдер
отказывается записывать более `azure_max_rules` x `azure_values_per_rule`
записей (6 000 или 5 400 по умолчанию); держите `max_entries` в этих пределах.

## Реальный IP клиента за периферией {#the-real-client-ip-behind-an-edge}

За периферией подключение приходит от самой периферии: каждая блокировка
падала бы на адрес периферии. Создавайте посетителей через
`VisitorFactory.for_edge()` и передайте фабрику в middleware. Тогда Shieldon
будет считывать адрес клиента из заголовка периферии, но только если
соединение пришло из опубликованных диапазонов периферии (или от указанных
вами `proxies`, например собственного балансировщика нагрузки между
периферией и сервером), проходя `X-Forwarded-For` справа налево. Одновременно
поддерживается только одна периферия: разные периферии отправляют разные
заголовки.

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware

visitors = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=["10.0.0.0/8"])
app = AsgiMiddleware(app, guard, visitors)

# With ranges refreshed into a directory of your own (below):
visitors = VisitorFactory.for_edge(
    TrustedEdge.CLOUDFLARE, EdgeRanges.load(TrustedEdge.CLOUDFLARE, "/var/lib/myapp/edge-ranges")
)
```

| Периферия | Заголовок | Доверенные диапазоны |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | IP-диапазоны Cloudflare |
| `TrustedEdge.AWS` | `X-Forwarded-For` | Серверы CloudFront, обращающиеся к origin (`CLOUDFRONT_ORIGIN_FACING`) |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`, без собственного адреса балансировщика нагрузки | `130.211.0.0/22`, `35.191.0.0/16`, `2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | тег сервиса `AzureFrontDoor.Backend` |

- Балансировщик нагрузки Google добавляет `client, load-balancer` в
  `X-Forwarded-For`, поэтому фабрика пропускает по одному элементу после
  каждого перехода из диапазонов Google, и только в этом случае.
- `X-Azure-SocketIP` — это адрес, который сравнивают правила `SocketAddr` во
  Front Door; доступный для перезаписи клиентом `X-Azure-ClientIP` никогда не
  читается.
- У AWS Application Load Balancer нет опубликованных диапазонов: добавьте его
  подсети в `proxies`. За CloudFront и ALB фабрика доверяет обоим.
- Диапазоны поставляются вместе с Shieldon с указанием даты их публикации и
  никогда не загружаются во время запроса. Чтобы использовать более свежие,
  загружайте список Cloudflare или AWS (`EdgeRanges.SOURCES`) еженедельной
  задачей, разбирайте его с помощью `EdgeRanges.parse(edge, body)` и
  сохраняйте с помощью `EdgeRanges.write(edge, ranges, updated, source, directory)`;
  файл сервисных тегов Azure меняет адрес каждую неделю и скачивается вручную
  (`EdgeRanges.AZURE_DOWNLOAD`). `EdgeRanges.load(edge, directory)` отдаёт
  предпочтение этому файлу перед встроенными данными. Google документирует свои
  диапазоны только текстом, поэтому они обновляются вместе с релизом Shieldon.

```python
from datetime import UTC, datetime

from shieldon.http_client.message import HttpRequest

edge = TrustedEdge.CLOUDFLARE
response = UrllibClient(timeout=10).send(HttpRequest("GET", EdgeRanges.SOURCES[edge.value]))
ranges = EdgeRanges.parse(edge, response.body.decode())
EdgeRanges.write(
    edge, ranges, datetime.now(UTC).date().isoformat(), EdgeRanges.SOURCES[edge.value], "/var/lib/myapp/edge-ranges"
)
```

Заголовок периферии учитывается только собственным классом `Visitor` в
Shieldon: для остального приложения настройте также обработку прокси в вашем
фреймворке (`ProxyFix` в Werkzeug, `SECURE_PROXY_SSL_HEADER` в Django,
`--forwarded-allow-ips` в Uvicorn). При наличии балансировщика нагрузки между
периферией и приложением см.
[Работа на нескольких серверах](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge).

## См. также {#see-also}

- [fail2ban](fail2ban.md): блокировка на одиночном сервере, доступном напрямую,
  без периферии.
- [Блокировки, разрешения и очистка](actions.md): блокировки, которые
  отправляются на периферию.
