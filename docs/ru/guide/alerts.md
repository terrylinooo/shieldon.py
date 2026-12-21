# Оповещения

[Вся документация](README.md)

Shieldon уведомляет вас, когда блокирует адрес: в Slack, в Discord или в
Telegram, через HTTP-клиент стандартной библиотеки, без дополнительных пакетов.
На этой странице описаны настройка каналов, их проверка, выбор событий, защита
от флуда, отправка оповещений после ответа и собственные каналы.

## Настройка каналов {#setting-up-the-channels}

Храните URL вебхуков и токен бота в конфигурации или в переменных окружения и
создавайте каналы на их основе. `AlertChannels.from_settings()` пропускает
канал, настройки которого пусты или отсутствуют:

```python
import os

from shieldon.alerts.alert_channels import AlertChannels
from shieldon.alerts.urllib_webhook_poster import UrllibWebhookPoster
from shieldon.http_client.urllib_client import UrllibClient

# A short timeout: the request that caused the ban waits for the channels.
poster = UrllibWebhookPoster(UrllibClient(timeout=3))

channels = AlertChannels.from_settings(
    poster,
    {
        "slack_webhook_url": os.environ.get("SHIELDON_SLACK_WEBHOOK_URL"),
        "discord_webhook_url": os.environ.get("SHIELDON_DISCORD_WEBHOOK_URL"),
        "telegram_bot_token": os.environ.get("SHIELDON_TELEGRAM_BOT_TOKEN"),
        "telegram_chat_id": os.environ.get("SHIELDON_TELEGRAM_CHAT_ID"),
    },
)
print(channels.names())  # the channels built
```

Затем подключите оповещения к событиям файрвола:

```python
from shieldon.actions.ban_ip import BanIp
from shieldon.alerts.alert_composer import AlertComposer
from shieldon.alerts.alert_throttle import AlertThrottle
from shieldon.alerts.send_ban_alerts import SendBanAlerts
from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.enums.alert_kind import AlertKind
from shieldon.events.visitor_blocked import VisitorBlocked

alerts = SendBanAlerts.throttled(
    channels,
    # One alert per kind every 10 minutes, then "N more bans during this period".
    AlertThrottle(counters, clock, window=600),
    AlertComposer(site="example.com", timezone="Asia/Taipei"),
    kinds=[AlertKind.BAN_ESCALATED, AlertKind.TEMPORARY_BAN, AlertKind.MANUAL_BAN],
)


def log_blocked(event: VisitorBlocked) -> None:
    print("Shieldon blocked", event.visitor.ip)


events = EventDispatcher(alerts.listeners(), {VisitorBlocked: [log_blocked]})

firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))
ban = BanIp(rules, clock, events)  # manual bans alert too
```

Чтобы проверить каналы, отправьте тестовое сообщение. `channels.send()`
возвращает для каждого канала его ошибку или `None`, если сообщение
доставлено; ошибка сообщает, что ответил сервис или какая настройка задана
неверно:

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## События {#events}

`kinds` перечисляет события, вызывающие отправку оповещения. Параметр
принимает члены `AlertKind` или их значения:

| Вид | Когда происходит |
|---|---|
| `ban_escalated` | Временная блокировка стала постоянной ([эскалация](how-it-works.md#bans)). |
| `temporary_ban` | Проверяемый посетитель был временно заблокирован; на посещаемом сайте случается часто. |
| `manual_ban` | `BanIp` заблокировал адрес. |
| `honeypot_ban` | Клиент запросил [URL-ловушку](honeypot.md) и был заблокирован. |
| `probe_ban` | Клиент продолжал перебирать [пути, которые пробуют сканеры](scanner-probes.md), и был заблокирован; часто происходит на любом публичном сайте. |
| `stage_ban` | [Собственный этап](extending.md#asking-for-a-ban) отклонил посетителя и запросил блокировку. |

По умолчанию выбран только `ban_escalated`. Тот же список хранится в настройке
времени выполнения `notifications.events` — на случай, если вы позволите
администратору его менять.

## Как отправляются оповещения {#how-alerts-are-sent}

- **Во время запроса.** `SendBanAlerts` выполняется в запросе, вызвавшем
  блокировку, и никогда не выбрасывает в него исключений: сбой одного канала
  не останавливает остальные, а ошибка передаётся вызываемому объекту
  `report` вида `(exception, channel) -> None` (по умолчанию — логгер
  `shieldon.alerts`). Записывайте в журнал `AlertLog.describe(exception)`,
  который никогда не цитирует URL или токен, а не само исключение. Повторных
  попыток не делается.
- **Защита от флуда.** При использовании `AlertThrottle` за окно отправляется
  по одному оповещению каждого вида — по умолчанию окно составляет 10 минут.
  Последующие блокировки подсчитываются, а по истечении окна одна сводка
  сообщает их количество («example.com: 37 more temporary bans during this
  period»). Сводка отправляется вместе с первым оповещением одного из
  следующих окон; чтобы отправить её, даже если новых блокировок не будет,
  вызывайте `alerts.flush()` из задачи по расписанию хотя бы раз за окно,
  с `alerts`, созданным так же (то же хранилище, `window`, `scope` и
  `kinds`). Окна привязаны к часам (10:00, 10:10, ...), а не к первой
  блокировке. Счётчик хранится в хранилище счётчиков, поэтому все воркеры и
  серверы, использующие его совместно, разделяют общий лимит.
- **Ожидание.** С ограничителем частоты блокировка отправляет не более двух
  сообщений в каждый канал, поэтому вызвавший её запрос в худшем случае ждёт
  примерно 2 x число каналов x таймаут клиента. Делайте таймаут коротким или
  отправляйте оповещения после ответа (см. ниже).
- **Секреты.** URL вебхуков и токен бота никогда не появляются в том, что
  отправители выбрасывают или сообщают, а также в их `repr()`, и
  сериализация через pickle для них запрещена: отправители хранят их в
  `shieldon.alerts.secret.Secret`.
- **Проверка настроек при запуске.** Конструктор отправителя выбрасывает
  `InvalidAlertSetting` (`ValueError`, у которого `key` указывает на
  настройку), если его URL, токен или id чата заданы неверно.
  `AlertChannels.from_settings()` перехватывает это исключение: канал
  пропускается, ошибка передаётся его вызываемому объекту `report`, а
  остальные каналы продолжают работать. `AlertComposer`, `AlertThrottle` и
  `SendBanAlerts` намеренно выбрасывают его для значения вне допустимых
  границ, чтобы опечатка никогда не подменялась молча: создавайте их один раз,
  при запуске.
- **Формулировки.** `AlertComposer` пишет сообщения на английском, с названием
  вашего сайта и его часовым поясом; передайте `messages=`, чтобы
  сформулировать их на другом языке (`AlertComposer.MESSAGES` перечисляет все
  ключи), и `plural=` для языка, в котором больше двух форм множественного
  числа. Во всех каналах сообщения отправляются обычным текстом.

## Отправка оповещений после ответа {#sending-alerts-after-the-response}

Чтобы посетитель вообще не ждал каналы, задерживайте события блокировки с
помощью `DeferredAlerts` и отправляйте их оповещения после того, как ответ
ушёл:

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

`send()` один раз отправляет оповещения обо всех событиях, накопленных к этому
моменту, и может вызываться из любого потока. Вызвавший его воркер остаётся
занят, пока они не будут отправлены.

## Telegram {#telegram}

Создайте бота через @BotFather, добавьте его в группу или канал (либо начните с
ним чат) и укажите числовой id чата (`-100...` для групп и каналов) или
`@name` публичного канала. `telegram_api_base` указывает на ваш собственный
сервер Bot API. Telegram не может отключить упоминания в сообщении, поэтому
`@username` в названии вашего сайта отправит уведомление этому участнику;
Discord никого не упоминает.

## Другие каналы {#other-channels}

Канал — это любой объект с методом `send(alert)` (контракт `AlertSender`);
чтобы добавить канал, создайте каналы самостоятельно:

```python
from shieldon.alerts.alert import Alert
from shieldon.alerts.slack_webhook_sender import SlackWebhookSender


class LogSender:
    """Writes each alert to the application's log."""

    def send(self, alert: Alert) -> None:
        print(alert.subject, alert.intro, dict(alert.details))


channels = AlertChannels(
    {
        "log": LogSender(),
        "slack": SlackWebhookSender(poster, "https://hooks.slack.com/services/T000/B000/XXXX"),
    }
)
```

Во всех остальных случаях каждая блокировка отправляет событие, на которое
можно подписаться; см. [События](actions.md#events) и пример с
[fail2ban](fail2ban.md).

## Смотрите также {#see-also}

- [Блокировки, разрешения и очистка](actions.md#events): события.
- [Запуск на нескольких серверах](several-servers.md): общее хранилище
  счётчиков, в котором ведёт подсчёт ограничитель частоты.
