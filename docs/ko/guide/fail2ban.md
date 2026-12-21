# fail2ban으로 서버에서 차단하기

[전체 문서](README.md)

Shieldon은 서버 자체의 방화벽(iptables, nftables)을 변경하지 않습니다. 이
페이지에서는 방문자가 직접 접근하는 단일 서버에서도 차단된 주소를 Python에
도달하기 전에 차단(drop)하는 방법을 보여 줍니다. 직접 작성한 리스너가 각
영구 차단을 로그에 기록하면,
[fail2ban](https://github.com/fail2ban/fail2ban)이 그 로그를 읽습니다.

## 언제 사용하나요 {#when-to-use-it}

서버의 방화벽을 변경하려면 root 권한이 필요한데, 웹 애플리케이션은 절대
root 권한을 가져서는 안 됩니다. 또한 CDN, 로드 밸런서, 리버스 프록시
뒤에서는 서버가 프록시의 주소만 보게 되므로, 그곳에서 차단하면 프록시가
차단되고 그와 함께 모든 방문자가 차단됩니다. 엣지 뒤에 있다면 대신
[엣지 방화벽](edge-firewalls.md)을 사용하세요.

fail2ban은 자체적으로 root 권한으로 실행되며 로그를 읽습니다. 전용 로그에
영구 차단 하나당 한 줄씩 기록하세요. 임시 차단은 의도적으로 제외합니다.
CAPTCHA를 풀면 임시 차단이 해제되는데, 연결이 끊긴 클라이언트는 결코 그렇게
할 수 없기 때문입니다.

## 차단을 로그에 기록하기 {#write-the-bans-to-a-log}

`Firewall`과 액션에 전달하는 디스패처에서, 표준 라이브러리의 `logging`으로
`IpBanned`와 `BanEscalated`를 수신합니다:

```python
import logging

from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned

fail2ban = logging.getLogger("shieldon.fail2ban")
fail2ban.propagate = False
handler = logging.FileHandler("/var/log/myapp/fail2ban.log")
handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s: %(message)s", "%Y-%m-%d %H:%M:%S"))
fail2ban.addHandler(handler)
fail2ban.setLevel(logging.INFO)


def on_ban(event: IpBanned) -> None:
    if DesiredBlocklist.pushes(event.rule):
        fail2ban.warning("Shieldon ban %s", event.rule.ip)


def on_escalation(event: BanEscalated) -> None:
    fail2ban.warning("Shieldon ban %s", event.visitor.ip)


events = EventDispatcher({IpBanned: [on_ban], BanEscalated: [on_escalation]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))
```

`DesiredBlocklist.pushes()`는 [엣지 동기화](edge-firewalls.md#what-is-pushed)가
사용하는 것과 같은 판정입니다. 수동 차단과 스테이지가 만료 없이 요청한
차단은 통과시키고, 임시 차단과 [허니팟](honeypot.md)이나
[스캐너 프로브](scanner-probes.md)의 하루짜리 차단처럼 스스로 만료되는
스테이지 차단은 제외합니다. 그렇지 않으면 이런 차단이 하루가 아니라
fail2ban의 `bantime`(아래 예에서는 1주) 동안 유지됩니다. 격상된 차단은
`BanEscalated`로 들어옵니다. 수동 차단도 기록되도록 `BanIp`에도 같은
디스패처를 전달하세요.

각 차단은 서버의 현지 시간으로
`[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7`과 같은 줄을
기록합니다.

## fail2ban 구성하기 {#configure-fail2ban}

서버에서 `/etc/fail2ban/filter.d/shieldon.conf`:

```ini
[Definition]
failregex = ^\s*WARNING: Shieldon ban <HOST>\s*$
datepattern = ^\[%%Y-%%m-%%d %%H:%%M:%%S\]
```

그리고 `/etc/fail2ban/jail.d/shieldon.local`:

```ini
[shieldon]
enabled     = true
filter      = shieldon
logpath     = /var/log/myapp/fail2ban.log
backend     = auto
maxretry    = 1
bantime     = 1w
port        = http,https
banaction   = nftables-multiport
ignoreip    = 127.0.0.1/8 ::1
```

- `logging`은 서버의 현지 시간대로 시간을 기록하며, fail2ban도 이를
  전제로 합니다. 앱이 다른 시간대에서 실행된다면 `logtimezone`을
  추가하세요.
- `backend = auto`는 파일을 읽습니다. 기본값이 `systemd`인 배포판에서는 이
  설정이 없으면 jail이 로그를 전혀 보지 못합니다.
- `maxretry = 1`: 한 줄이 곧 차단 하나입니다. `bantime`은 fail2ban 자체의
  값입니다. Shieldon에서 설정한 만료 기간은 전달되지 않으며, Shieldon에서
  차단을 해제해도 fail2ban에서는 해제되지 않습니다. fail2ban에서도
  해제하세요:
  `sudo fail2ban-client set shieldon unbanip 203.0.113.7`.
- 본인의 주소와 모니터링 서비스의 주소를 `ignoreip`에 넣으세요.
- 필터는 `fail2ban-regex /var/log/myapp/fail2ban.log shieldon`으로,
  전체 설정은 `sudo fail2ban-client --test`로 확인하세요.

## 함께 보기 {#see-also}

- [엣지 방화벽](edge-firewalls.md): 같은 차단을 CDN이나 클라우드 WAF로
  푸시하기.
- [차단, 허용 및 정리](actions.md#events): Shieldon이 디스패치하는
  이벤트.
