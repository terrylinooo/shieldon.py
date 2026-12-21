# 알림

[전체 문서](README.md)

Shieldon은 주소를 차단할 때 별도의 추가 패키지 없이 표준 라이브러리의 HTTP 클라이언트로 Slack, Discord 또는 Telegram에 알려 줍니다. 이 페이지에서는 채널 설정, 테스트, 이벤트 선택, 폭주 방지(flood protection), 응답 이후 알림 전송, 그리고 직접 만드는 채널을 다룹니다.

## 채널 설정하기 {#setting-up-the-channels}

웹훅 URL과 봇 토큰은 설정 파일이나 환경 변수에 두고, 이를 사용해 채널을 생성합니다. `AlertChannels.from_settings()`는 설정이 비어 있거나 없는 채널을 제외합니다:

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

그다음 알림을 방화벽 이벤트에 연결합니다:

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

채널을 점검하려면 테스트 메시지를 보내십시오. `channels.send()`는 채널마다 실패 정보를 반환하며, 전달에 성공했으면 `None`을 반환합니다. 실패 정보에는 서비스가 어떻게 응답했는지 또는 어떤 설정이 잘못되었는지가 담깁니다:

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## 이벤트 {#events}

`kinds`는 알림을 보낼 이벤트 목록이며, `AlertKind` 멤버 또는 그 값을 받습니다:

| 종류 | 발생 시점 |
|---|---|
| `ban_escalated` | 임시 차단이 영구 차단으로 전환되었을 때([단계적 차단](how-it-works.md#bans)). |
| `temporary_ban` | 챌린지를 받은 방문자가 일정 시간 차단되었을 때. 트래픽이 많은 사이트에서는 자주 발생합니다. |
| `manual_ban` | `BanIp`가 주소를 차단했을 때. |
| `honeypot_ban` | 클라이언트가 [미끼 URL](honeypot.md)을 요청해 차단되었을 때. |
| `probe_ban` | 클라이언트가 [스캐너가 시도하는 경로](scanner-probes.md)를 계속 탐색해 차단되었을 때. 공개 사이트라면 어디서든 자주 발생합니다. |
| `stage_ban` | [사용자 정의 스테이지](extending.md#asking-for-a-ban)가 방문자를 거부하고 차단을 요청했을 때. |

기본값은 `ban_escalated` 하나뿐입니다. 관리자가 이를 변경할 수 있게 하려면 런타임 설정 `notifications.events`가 같은 목록을 보관합니다.

## 알림 전송 방식 {#how-alerts-are-sent}

- **요청 처리 중 전송.** `SendBanAlerts`는 차단을 일으킨 요청 안에서 실행되며, 그 요청으로 예외를 던지지 않습니다. 한 채널이 실패해도 다른 채널은 계속 전송되며, 실패는 `report` 콜러블 `(exception, channel) -> None`(기본값은 `shieldon.alerts` 로거)으로 전달됩니다. 예외 자체가 아니라, URL이나 토큰을 절대 인용하지 않는 `AlertLog.describe(exception)`을 로그에 남기십시오. 재시도는 하지 않습니다.
- **폭주 방지(Flood protection).** `AlertThrottle`을 사용하면 창(window)마다(기본 10분) 종류별로 알림을 한 번만 보냅니다. 그 이후의 차단은 집계해 두었다가, 창이 끝나면 요약 메시지 하나로 몇 건이었는지 알려 줍니다("example.com: 37 more temporary bans during this period"). 요약은 이후 창의 첫 알림과 함께 전송됩니다. 뒤이은 차단이 없어도 요약을 보내려면, 같은 방식(같은 저장소, `window`, `scope`, `kinds`)으로 생성한 `alerts`로 스케줄 작업에서 창마다 최소 한 번 `alerts.flush()`를 호출하십시오. 창은 첫 차단 시점이 아니라 시계(10:00, 10:10, ...)를 따릅니다. 카운트는 카운터 저장소에 보관되므로 이를 공유하는 모든 워커와 서버가 제한도 함께 공유합니다.
- **대기 시간.** 스로틀을 사용하면 차단 한 건당 채널마다 최대 두 개의 메시지를 보내므로, 차단을 일으킨 요청은 최악의 경우 약 2 × 채널 수 × 클라이언트 타임아웃만큼 기다립니다. 타임아웃을 짧게 유지하거나, 응답 이후에 알림을 보내십시오(아래 참조).
- **비밀 정보.** 웹훅 URL과 봇 토큰은 전송기(sender)가 던지거나 보고하는 내용에도, `repr()` 결과에도 나타나지 않으며, pickle도 거부됩니다. 전송기는 이를 `shieldon.alerts.secret.Secret`에 보관합니다.
- **시작 시 설정 검사.** 전송기의 생성자는 URL, 토큰 또는 chat id 형식이 잘못되면 `InvalidAlertSetting`(`key`가 해당 설정을 가리키는 `ValueError`)을 발생시킵니다. `AlertChannels.from_settings()`는 이를 잡아서 해당 채널을 제외하고, 오류를 `report` 콜러블로 넘기며, 다른 채널은 계속 동작합니다. `AlertComposer`, `AlertThrottle`, `SendBanAlerts`는 범위를 벗어난 값에 대해 의도적으로 이 예외를 발생시켜 오타가 조용히 대체되지 않도록 하므로, 시작 시 한 번만 생성하십시오.
- **문구.** `AlertComposer`는 사이트 이름과 시간대를 넣어 영어로 메시지를 작성합니다. 다른 언어로 작성하려면 `messages=`를 전달하고(`AlertComposer.MESSAGES`에 모든 키가 나열됨), 복수형이 두 가지보다 많은 언어라면 `plural=`도 전달하십시오. 모든 채널에서 일반 텍스트로 전송됩니다.

## 응답 이후 알림 전송 {#sending-alerts-after-the-response}

방문자가 채널을 전혀 기다리지 않게 하려면, `DeferredAlerts`로 차단 이벤트를 보관해 두었다가 응답을 보낸 뒤 알림을 전송하십시오:

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

`send()`는 지금까지 보관된 모든 이벤트의 알림을 한 번 전송하며, 어떤 스레드에서든 호출할 수 있습니다. 이를 호출한 워커는 전송이 끝날 때까지 점유됩니다.

## Telegram {#telegram}

@BotFather로 봇을 만들고 그룹이나 채널에 추가(또는 봇과 대화 시작)한 뒤, 채팅방의 숫자 ID(그룹 및 채널은 `-100...`) 또는 공개 채널의 `@name`을 사용하십시오. `telegram_api_base`는 자체 Bot API 서버를 가리킵니다. Telegram은 메시지의 멘션 알림을 막을 수 없으므로 사이트 이름에 `@username`이 들어가면 해당 멤버에게 알림이 갑니다. 반면 Discord는 아무도 멘션하지 않습니다.

## 다른 채널 {#other-channels}

채널은 `send(alert)` 메서드를 가진 객체(`AlertSender` 계약)라면 무엇이든 됩니다. 채널을 추가하려면 채널을 직접 생성하십시오:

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

그 밖의 용도라면, 모든 차단은 리스닝할 수 있는 이벤트를 디스패치합니다. [이벤트](actions.md#events)와 [fail2ban](fail2ban.md) 예제를 참고하십시오.

## 함께 보기 {#see-also}

- [차단, 허용 및 정리](actions.md#events): 이벤트.
- [여러 서버에서 실행하기](several-servers.md): 스로틀이 집계하는 공유 카운터 저장소.
