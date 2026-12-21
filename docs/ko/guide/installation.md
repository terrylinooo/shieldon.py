# 설치

[전체 문서](README.md)

이 가이드는 Python 웹 애플리케이션에 Shieldon을 설치하는 과정을 다룹니다. 패키지,
테이블, 방화벽, 미들웨어, 프록시 뒤에서의 클라이언트 주소, 예약된 정리 작업을 차례로
설명하고, 마지막으로 Shieldon을 업데이트한 뒤 해야 할 일을 안내합니다. 사용하는
프레임워크의 미들웨어는 [미들웨어와 프레임워크](middleware.md)를 참고하세요.

## 요구 사항 {#requirements}

- Python 3.12 이상. Shieldon은 **런타임 의존성이 없습니다**. 표준 라이브러리만
  사용합니다(SQLite는 `sqlite3`, HTTP는 `urllib`, 이미지 CAPTCHA와 슬라이더 퍼즐은
  작은 내장 PNG 인코더를 통해 처리합니다).
- 저장된 규칙, 로그 및 설정을 위한 데이터베이스: 표준 라이브러리에 포함된 SQLite, 또는
  직접 설치한 DB-API 2.0 드라이버(PyMySQL, mysqlclient, MySQL Connector,
  MariaDB Connector, psycopg, psycopg2 또는 pg8000)를 통한 MySQL, MariaDB, PostgreSQL.
  [스토리지](storage.md)를 참고하세요.
- 모든 워커가 공유하는 카운터 스토어: 데이터베이스(`SqlCounterStore`) 또는
  Redis 같은 직접 준비한 캐시(`CacheCounterStore`).
- WSGI(PEP 3333) 또는 ASGI 3을 지원하는 프레임워크. 프레임워크가 없어도 됩니다.
- Google reCAPTCHA와 Cloudflare Turnstile에는 각 서비스의 키가 필요하며, 자체 호스팅
  CAPTCHA 세 가지는 시크릿만 있으면 됩니다. [CAPTCHA 드라이버](captcha.md)를 참고하세요.

## 패키지 설치 {#install-the-package}

```bash
pip install shieldon
# or
uv add shieldon
```

## 테이블 생성 {#create-the-tables}

`SqlSchema(db).create()`는 아직 존재하지 않는 테이블과 인덱스를 생성합니다. 모든 구문은
멱등적이므로 배포할 때마다 실행해도 안전하며, 업그레이드 후 다시 실행하면 새 버전에서
추가된 항목이 생성됩니다.

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

테이블 이름은 `shieldon_rules`, `shieldon_logs` 등이며, `Database`의 두 번째 인수로
접두사를 변경할 수 있습니다. 이 테이블은 PHP 패키지의 테이블과 같으므로 Python 앱과
PHP 앱이 하나의 데이터베이스를 공유할 수 있습니다.

> **미들웨어를 앱 앞에 두기 전에 테이블을 먼저 생성하세요.** 저장된 규칙은 매 요청마다
> 읽힙니다. 테이블이 생성되기 전이나 데이터베이스가 다운된 동안에는 미들웨어를 거치는
> 요청이 검사 없이 통과하는 대신 오류로 실패합니다. 즉, 방화벽은 안전하게
> 차단(fail closed)됩니다.

## 방화벽 구성 {#build-the-firewall}

스토어, 단계, `Firewall`은 프로세스가 시작될 때 한 번만, 직접 만든 모듈(아래 예시에서는
`myapp/firewall.py`) 안에서 생성합니다.

```python
from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository

from myapp import config  # your own settings, outside the web root

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),  # e.g. ["127.0.0.1", "203.0.113.7"]
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

# A random secret of at least 16 bytes, kept out of your code.
captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)
resolve = ResolveChallenge(rules, pipeline)
guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

단계는 나열한 순서대로 실행되며, 판정에 처음 도달한 단계가 결과를 결정합니다. 전체 순서는
[작동 방식](how-it-works.md#the-inspection-pipeline)에, 각 단계의 옵션은
[구성](configuration.md#the-stages)에 정리되어 있습니다. PHP 패키지와 달리 기본으로 켜져
있는 것은 없습니다. 제한값이 없는 `FrequencyFilter`는 아무것도 세지 않으므로 원하는 제한값을
지정하세요(5, 60, 1,000, 5,000은 PHP 패키지의 기본값입니다).

CAPTCHA 시크릿은 `secrets.token_urlsafe(32)`로 만들 수 있습니다. 시크릿은 구성 파일이나
환경 변수에 보관하고, 모든 서버에서 같은 값을 사용하세요.

## 애플리케이션 감싸기 {#wrap-your-application}

미들웨어를 애플리케이션 앞의 가장 바깥쪽에 두어, 실제 작업을 하는 모든 것(세션, 인증,
데이터베이스)보다 먼저 실행되도록 합니다.

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

[미들웨어와 프레임워크](middleware.md)에는 프레임워크별 레시피와, 차단되거나 챌린지를 받은
방문자에게 미들웨어가 반환하는 응답이 정리되어 있습니다.

## CDN 또는 로드 밸런서 뒤에서 {#behind-a-cdn-or-a-load-balancer}

CDN이나 로드 밸런서 뒤에서는 연결이 방문자가 아니라 프록시에서 들어옵니다. Shieldon에
이를 알려 주기 전까지는 모든 방문자가 프록시의 주소를 갖게 됩니다. 모두가 하나의 카운터
세트를 공유하므로 몇 분만 바빠도 모든 사람에게 챌린지가 표시되고, 차단은 프록시에, 나아가
모든 방문자에게 적용됩니다. 미들웨어를 앱 앞에 두기 전에, 미들웨어에 전달하는
`VisitorFactory`로 이를 설정하세요.

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **에지 뒤에서는** `VisitorFactory.for_edge()`가 에지의 헤더에서 클라이언트 주소를
  읽으며, 연결이 에지가 공개한 대역에서 들어온 경우에만 그렇게 합니다. 에지와 앱 사이에
  직접 운영하는 로드 밸런서가 있다면 그것도 함께 나열하세요(`proxies=[...]`).
  [에지 뒤의 실제 클라이언트 IP](edge-firewalls.md#the-real-client-ip-behind-an-edge)를
  참고하세요.
- **직접 운영하는 로드 밸런서나 리버스 프록시 뒤에서는** 그 주소를 `trusted_proxies`에
  나열하세요. Shieldon은 `X-Forwarded-For`를 오른쪽부터 읽으며 해당 주소들을 건너뜁니다.
- **Unix 소켓을 사용하는 nginx 뒤에서는**(`gunicorn --bind unix:...`,
  `uvicorn --uds ...`) 서버가 클라이언트 주소를 전혀 볼 수 없어 모든 요청에서
  `ValueError`가 발생합니다. nginx가 클라이언트 주소를 전달하도록 하고
  (`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`)
  `VisitorFactory(trust_unix_socket=True)`를 사용하세요. 단, 프록시 외에는 아무것도 소켓에
  접근할 수 없는 경우에만 사용해야 합니다.

## 정리 작업 예약 {#schedule-the-clean-up}

만료된 규칙, 오래된 로그, 만료된 카운터는 요청 처리 중이 아니라 예약된 작업에서
삭제됩니다. 이 작업은 한 서버에서만 실행하세요. 예를 들어 cron으로 매일 실행합니다.

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

[차단, 허용 및 정리](actions.md#the-clean-up)를 참고하세요.

## Shieldon 업데이트 후 {#after-updating-shieldon}

`pip install --upgrade shieldon`을 실행한 뒤에는 새 테이블과 인덱스를 위해
`SqlSchema(db).create()`를 한 번 더 실행하고(또는 배포 과정에서 실행되도록 하고), 워커를
재시작하세요. [CHANGELOG.md](../../../CHANGELOG.md)에는 릴리스별 변경 사항이 나열되어 있습니다.

## 함께 보기 {#see-also}

- [작동 방식](how-it-works.md): 미들웨어가 각 요청을 어떻게 처리하는지.
- [구성](configuration.md): 각 단계의 옵션.
- [스토리지](storage.md): MySQL, MariaDB 및 PostgreSQL.
