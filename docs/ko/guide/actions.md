# 차단, 허용 및 정리

[전체 문서](README.md)

관리자가 하는 일(주소 차단, 차단 해제, 주소 허용, 만료된 항목 정리)은 *액션*(action)입니다. 액션은 저장소와 함께 한 번 생성해 두고 요청 값을 넘겨 호출하는 작은 클래스입니다. 액션은 변경이 있을 때마다 이벤트를 디스패치하므로 [알림](alerts.md), 로그, [엣지 동기화](edge-firewalls.md)가 그에 따라 동작합니다. 이 페이지에서는 차단과 허용, 저장된 규칙과 로그 읽기, 그리고 정리 작업을 설명합니다. PHP 패키지는 관리자 패널, Artisan 명령어, REST API를 통해 같은 기능을 제공하지만, 여기서는 직접 만든 관리자 뷰, 스크립트 또는 셸에서 액션을 호출합니다.

## 차단과 허용 {#bans-and-allows}

```python
from shieldon.actions.allow_ip import AllowIp
from shieldon.actions.ban_ip import BanIp
from shieldon.actions.reset_counters import ResetCounters
from shieldon.actions.revoke_allow import RevokeAllow
from shieldon.actions.unban_ip import UnbanIp
from shieldon.dispatch.event_dispatcher import EventDispatcher

events = EventDispatcher()  # or the one your alerts listen to

BanIp(rules, clock, events)("203.0.113.7")  # for good
BanIp(rules, clock, events)("203.0.113.8", 86400)  # for a day
UnbanIp(rules, events)("203.0.113.8")  # the lifted ban, or None
AllowIp(rules, clock, events)("198.51.100.7")  # skips every later stage
RevokeAllow(rules, events)("198.51.100.7")  # the revoked allow, or None
ResetCounters(pipeline, events)("192.0.2.10")  # the filters start counting over
```

- 차단은 해당 주소에 있던 모든 규칙(허용 포함)을 대체하며, 허용도 마찬가지입니다. `UnbanIp`는 허용을, `RevokeAllow`는 차단을 건드리지 않습니다.
- 각 액션은 유효하지 않은 주소나 1초~100년 범위를 벗어난 기간에 대해 `ValueError`를 발생시킵니다(영구 차단하려면 기간을 생략하십시오).
- 수동 차단은 챌린지가 아니라 거부로 처리되므로 CAPTCHA로 해제할 수 없습니다. 만료 기간이 있든 없든 [엣지 방화벽](edge-firewalls.md)으로 전송됩니다.
- `UnbanIp` 이후에도 필터는 이미 집계한 내용 때문에 해당 주소에 챌린지를 부여할 수 있습니다. `ResetCounters`는 이 카운트를 초기화합니다.
- `KeepOffEdge(update)(["198.51.100.7"])`는 주소를 `edge.never_block`에 추가하므로, 다음 엣지 동기화 시 방화벽은 여전히 해당 주소를 차단하면서도 모든 제공업체에서는 그 주소를 제거합니다.
- `ArrangePipeline`은 스테이지의 새 순서를 저장합니다. [규칙 컴포넌트](rule-components.md#changing-the-order-at-run-time)를 참고하십시오.

## 저장된 규칙 {#the-stored-rules}

규칙 저장소는 보관 중인 항목을 나열할 수 있으므로 직접 만든 관리자 페이지에서 활용할 수 있습니다:

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## 차단된 요청 로깅 {#logging-blocked-requests}

Shieldon은 스스로 로그를 기록하지 않습니다. `Firewall`은 차단된 요청마다 `VisitorBlocked`를 디스패치하며, 이를 어디에 기록할지는 여러분이 결정합니다. PHP 패키지가 남기는 로그를 같은 테이블에 남기려면 `SqlLogRepository`에 `LogEntry`를 추가하십시오:

```python
from shieldon.events.visitor_blocked import VisitorBlocked
from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

logs = SqlLogRepository(db)


def log_blocked(event: VisitorBlocked) -> None:
    logs.append(LogEntry.from_verdict(event.visitor, event.verdict, event.occurred_at))


events = EventDispatcher({VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

for entry in logs.query(LogQuery(ip="203.0.113.7", limit=20)):
    print(entry.occurred_at, entry.action.value, entry.reason, entry.path)
```

리스너는 요청 처리 중에 실행됩니다. 공격을 받는 동안에는 차단된 요청마다 쓰기가 한 번씩 발생합니다. 이를 요청 경로에서 분리하려면 대신 이벤트를 직접 구성한 큐나 스레드로 넘기십시오.

## 정리 작업 {#the-clean-up}

정리 작업은 한 서버에서만 스케줄로 실행하고, 절대 요청 경로에서 실행하지 마십시오:

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None`이면 모든 로그 항목을 보관하며, 그 외에는 1~36,500 사이의 값입니다. 이 액션은 `ExpiredPruned`를 디스패치합니다. 여러 서버에서 운영할 때는 한 서버에서만 실행하거나 직접 잠금(lock)을 걸고 실행하십시오. [여러 서버에서 실행하기](several-servers.md)를 참고하십시오.

## 이벤트 {#events}

모든 액션은 전달받은 디스패처를 통해 이벤트를 디스패치합니다:

| 이벤트 | 발생 시점 |
|---|---|
| `VisitorBlocked` | 방화벽이 요청을 차단함(허용을 제외한 모든 판정). |
| `IpBanned` | 주소가 차단됨: `BanIp`(`manual`이 true), 임시 차단, 또는 스테이지가 요청한 차단. |
| `BanEscalated` | 임시 차단이 영구 차단으로 전환됨([단계적 차단](how-it-works.md#bans)). |
| `IpUnbanned`, `IpAllowed`, `AllowRevoked` | `UnbanIp`, `AllowIp`, `RevokeAllow`. |
| `CaptchaPassed` | 방문자가 CAPTCHA를 풀었음(`ban_lifted`는 차단이 해제되었는지를 나타냄). |
| `CountersReset` | `ResetCounters`. |
| `ExpiredPruned` | `PruneExpired`. |
| `SettingsUpdated` | `UpdateSettings`가 설정을 저장하거나 삭제함. |
| `EdgeSynced` | `SyncEdge`가 실행됨. |

`shieldon.dispatch.event_dispatcher.EventDispatcher`는 이벤트 클래스와 리스너의 매핑을 받아 리스너를 순서대로 실행합니다. 대신 `dispatch(event)` 메서드를 가진 객체라면 무엇이든 사용할 수 있으며, 예를 들어 프레임워크의 시그널에 연결하는 어댑터도 가능합니다.

## 함께 보기 {#see-also}

- [알림](alerts.md): 차단 알림을 보내는 리스너.
- [fail2ban](fail2ban.md): 영구 차단을 로그에 기록하는 리스너.
- [저장소](storage.md).
