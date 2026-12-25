<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="빌드 상태"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="최신 버전"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Python 버전"></a>
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/shieldon.svg" alt="MIT 라이선스"></a>
</p>

<p>
  <a href="../README.md">English</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.zh-cn.md">简体中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <strong>한국어</strong> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt.md">Português</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ar.md">العربية</a>
</p>

모든 프레임워크에서 사용할 수 있는 ASGI 및 WSGI 미들웨어를 갖춘 Python용 웹 애플리케이션 방화벽입니다. [Shieldon](https://github.com/terrylinooo/shieldon) 3.x Core를 Python으로 포팅했습니다.

Shieldon은 애플리케이션이 요청을 처리하기 전에 모든 요청을 먼저 검사합니다. 원하지 않는 IP 주소와 크롤러를 거부하고, DNS 조회를 통해 검색 엔진을 검증하며, 각 클라이언트의 요청 속도와 비정상적인 탐색 패턴을 집계해 스크립트로 보이는 대상에게 CAPTCHA를 표시합니다. CAPTCHA를 푼 방문자는 계속 탐색할 수 있고, 계속해서 공격을 퍼붓는 스크립트는 영구 차단할 수 있습니다. 영구 차단은 Cloudflare, AWS WAF, Google Cloud Armor 또는 Azure WAF로 푸시할 수 있어, 해당 클라이언트는 서버에 도달하기 전에 드롭됩니다.

표준 라이브러리만 사용하며(SQLite는 `sqlite3`, HTTP는 `urllib`, 이미지 CAPTCHA는 작은 내장 PNG 인코더), 타입이 지정되어 있고(`py.typed`, `mypy --strict`로 검사), Python 3.12, 3.13, 3.14에서 100% 라인 커버리지로 테스트됩니다. PHP 패키지의 탐지 규칙, 기본값, 저장 테이블, 데이터 형식을 그대로 유지하므로 Python 앱과 PHP 앱이 하나의 데이터베이스를 공유할 수 있습니다.

## 방어 방식

![Shieldon의 방어 계층: 요청은 먼저 차단된 클라이언트를 드롭하는 엣지 방화벽(Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF)을 거치고, fail2ban이 운영하는 선택적 서버 방화벽을 지난 뒤, Python 앱의 ASGI 또는 WSGI 미들웨어에 도달합니다. 미들웨어의 파이프라인은 각 요청을 허용, 거부, CAPTCHA 챌린지 또는 대기열 처리합니다. 만료되는 차단은 앱 내부에 남고, 영구 차단과 수동 차단은 엣지로 푸시됩니다.](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

모든 요청은 앱 내부의 단계별 파이프라인을 거칩니다. 규칙(Rules)은 요청의 외형을 기준으로, 필터(Filters)는 클라이언트의 행동을 기준으로 판정합니다. 처음으로 판정에 도달한 단계가 결과를 결정합니다:

| 판정 | 방문자가 받는 응답 |
|---|---|
| allow | 애플리케이션. |
| deny | 403 페이지. |
| challenge | CAPTCHA가 포함된 403 페이지. CAPTCHA를 풀면 임시 차단이 해제되고 방문자는 원래 요청한 페이지로 돌아갑니다. |
| queue | 사이트가 혼잡하다는 503 페이지. |

의심스러운 클라이언트에게는 CAPTCHA와 임시 차단이 적용되고, 계속 시도하는 클라이언트는 영구 차단할 수 있으며, 영구 차단은 엣지 방화벽으로 푸시할 수 있습니다. 앞단에 엣지가 없는 단일 서버 환경에서는 [fail2ban](https://terrylinooo.github.io/shieldon.py/ko/guide/fail2ban.html)이 서버 자체 방화벽에서 대신 드롭할 수 있습니다. 자세한 내용은 [동작 방식](https://terrylinooo.github.io/shieldon.py/ko/guide/how-it-works.html)을 참고하세요.

## 주요 기능

- **[규칙](https://terrylinooo.github.io/shieldon.py/ko/guide/how-it-works.html#rules)**: IP 허용 및 차단 목록, 저장된 차단 내역, User-Agent, 헤더, 역방향 DNS.
- **[신뢰할 수 있는 크롤러](https://terrylinooo.github.io/shieldon.py/ko/guide/how-it-works.html#rules)**: Google, Bing 등을 DNS로 검증하고 사칭 봇은 거부.
- **[행동 필터](https://terrylinooo.github.io/shieldon.py/ko/guide/how-it-works.html#filters)**: 요청 빈도, [JavaScript 쿠키](https://terrylinooo.github.io/shieldon.py/ko/guide/javascript-cookie.html), Referer, 클라이언트당 세션 수, 동시 접속자 수.
- **[CAPTCHA](https://terrylinooo.github.io/shieldon.py/ko/guide/captcha.html)**: 외부 서비스가 필요 없는 이미지, 작업 증명(Proof of Work), 슬라이더 퍼즐 또는 reCAPTCHA 및 Turnstile.
- **[허니팟](https://terrylinooo.github.io/shieldon.py/ko/guide/honeypot.html)**: JavaScript에 숨긴 미끼 URL을 요청하는 스캐너를 차단.
- **[스캐너 프로브](https://terrylinooo.github.io/shieldon.py/ko/guide/scanner-probes.html)**: `/.env`, `/wp-login.php` 등 스캐너가 탐색하는 경로를 거부하고, 반복해서 시도하는 스캐너는 차단.
- **[규칙 구성 요소](https://terrylinooo.github.io/shieldon.py/ko/guide/rule-components.html)**: 런타임에 단계의 순서를 바꾸거나 켜고 끄며(순서 검사기가 확인), 데이터로부터 규칙을 생성.
- **[엣지 방화벽](https://terrylinooo.github.io/shieldon.py/ko/guide/edge-firewalls.html)**: 클라우드 SDK 없이 영구 차단을 Cloudflare, AWS WAF, Google Cloud Armor 또는 Azure WAF로 푸시.
- **[알림](https://terrylinooo.github.io/shieldon.py/ko/guide/alerts.html)**: 폭주 방지(flood protection)가 적용된 Slack, Discord, Telegram 알림.
- **[런타임 설정 및 액션](https://terrylinooo.github.io/shieldon.py/ko/guide/actions.html)**: 배포 없이 차단, 차단 해제, 허용, 정리 및 제한치 변경.
- **[미들웨어](https://terrylinooo.github.io/shieldon.py/ko/guide/middleware.html)**: ASGI 미들웨어와 WSGI 미들웨어 하나씩, Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon, Pyramid, Bottle, Sanic, aiohttp용 레시피 제공.
- **[여러 서버에서 실행하기](https://terrylinooo.github.io/shieldon.py/ko/guide/several-servers.html)**: 직접 설치한 DB-API 드라이버를 통해 SQLite, MySQL, MariaDB 또는 PostgreSQL을 모든 서버와 워커가 공유.

## 설치

```bash
pip install shieldon
# or
uv add shieldon
```

Python 3.12 이상이 필요하며 런타임 의존성은 없습니다. [설치 가이드](https://terrylinooo.github.io/shieldon.py/ko/guide/installation.html)를 참고하세요.

## 빠른 시작

애플리케이션을 미들웨어로 감쌉니다. ASGI 앱(FastAPI, Starlette, Litestar, Quart, Django의 ASGI 핸들러 등)의 경우:

```python
import sqlite3

from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema

from myapp import app, settings  # your ASGI application and its settings

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()  # creates what is missing; safe to run on every start

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=["127.0.0.1"]),
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

guard = Guard(
    firewall,
    # A random secret of at least 16 bytes, kept out of your code.
    captcha=ImageCaptcha(settings.CAPTCHA_SECRET, counters, clock),
    resolve=ResolveChallenge(rules, pipeline),
)

app = AsgiMiddleware(app, guard)
```

이 파이프라인은 코드에 고정되어 있습니다. 관리자 패널에서 런타임에 단계의 순서를 바꾸고, 켜고 끄고, 구성 요소를 추가할 수 있게 하려면 대신 설정으로부터 방화벽을 구성하세요(아래 "저장소 선택" 참고).

WSGI 앱(Flask, Django의 WSGI 핸들러, Pyramid, Bottle, Falcon 등)의 경우, 위 코드의 마지막 줄 대신 `WsgiMiddleware`로 감쌉니다:

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

CDN 또는 로드 밸런서 뒤에서 실행 중이라면 먼저 Shieldon에 알려야 합니다. 그렇지 않으면 모든 방문자가 프록시 주소로 인식되어 프록시 자체가 차단됩니다:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

정리 작업(만료된 규칙, 오래된 로그, 만료된 카운터)은 한 서버에서만 스케줄링합니다. 예를 들어 cron으로 매일 실행합니다:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

전체 설정 과정은 [설치 가이드](https://terrylinooo.github.io/shieldon.py/ko/guide/installation.html)에서 안내하며, [미들웨어 및 프레임워크](https://terrylinooo.github.io/shieldon.py/ko/guide/middleware.html)에서 프레임워크별 레시피를 확인할 수 있습니다.

## 저장소 선택

각 저장소를 코드에서 하나씩 만드는 대신, PHP 패키지의 `config/shieldon.php`처럼 모든 데이터의 보관 위치를 설정에서 지정하고 `shieldon.config.build()`가 그 설정으로 저장소, 방화벽의 구성 요소, 관리자 패널의 옵션을 만들게 할 수 있습니다. 빠른 시작처럼 각 저장소를 직접 만드는 방식도 여전히 동작하므로, 설정이 다루지 않는 부분에 사용하면 됩니다.

| 키 | 값 | 설명 |
| --- | --- | --- |
| `database.driver` | `memory`, `sqlite`, `mysql`, `pgsql` | 규칙, 로그, 설정, 엣지 상태, 그리고 관리자 패널의 계정, 2단계 인증 정책, 속도 제한, (기본적으로) 세션이 저장되는 곳. `memory`는 모든 것을 프로세스 안에 보관합니다. 테스트와 데모 전용이며, 재시작하면 아무것도 남지 않습니다. 드라이버를 지정하지 않으면 `path`가 있을 때 `sqlite`, 없으면 `memory`입니다. |
| `database.path` | 파일 | 표준 라이브러리의 `sqlite3`로 여는 SQLite 파일. 없으면 소유자만 읽을 수 있도록 생성됩니다. |
| `database.connection` | 사용자의 연결 | DB-API 2.0 연결, 또는 연결을 여는 인자 없는 함수. `mysql`과 `pgsql`에는 필수입니다. `build()`는 이 함수를 한 번만 호출하고 `Setup`이 살아 있는 동안 그 연결 하나를 계속 사용합니다. 재연결은 절대 하지 않으므로(예: MySQL `wait_timeout` 이후에도) 재연결과 커넥션 풀링은 앱이 책임져야 합니다. 연결의 관리 주체도 앱입니다. Shieldon은 연결을 닫지 않으며, 함수가 연 연결은 `setup.database.connection`으로 접근할 수 있습니다. |
| `database.prefix` | `shieldon_` | 테이블 접두사. |
| `counters.driver` | `database`, `cache`, `memory` | 필터와 CAPTCHA의 카운터가 저장되는 곳. 기본값은 `database`(`memory` 데이터베이스와 함께 쓰면 `memory`)입니다. `database`는 `database.driver`가 데이터를 보관하는 곳을 뜻하므로, `memory`와 함께 쓰면 프로세스 안에 저장됩니다. |
| `counters.cache` | 사용자의 캐시 | `cache` 드라이버용 `Cache`(`shieldon.contracts.cache`). 예: Redis 어댑터. |
| `panel.sessions.driver`, `panel.sessions.cache` | `counters`와 동일 | 관리자 패널의 세션이 저장되는 곳. |
| `panel.secret_key`, `panel.path`, `panel.session_minutes`, `panel.secure_cookie`, `panel.cookie_name`, `panel.app_name`, `panel.locale`, `panel.logo_url` | | 관리자 패널 옵션(`PanelOptions`, [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md) 참고). 시크릿 키가 없으면 관리자 패널은 제공되지 않지만 `shieldon` 명령은 그대로 동작합니다. |

설정은 `ShieldonConfig.from_mapping()`, `from_json()`, `from_file()`, `from_env()`로 읽으며, 설정이 지정하지 않은 부분은 환경 변수 `SHIELDON_DB_DRIVER`, `SHIELDON_DB_PATH`, `SHIELDON_DB_PREFIX`, `SHIELDON_COUNTERS_DRIVER`, `SHIELDON_PANEL_SESSIONS_DRIVER`, `SHIELDON_PANEL_PATH`, `SHIELDON_PANEL_SECRET_KEY`, `SHIELDON_PANEL_SESSION_MINUTES`가 채웁니다. 설정에 있는 키가 환경 변수보다 우선하고, 환경 변수는 기본값보다 우선합니다. 다만 환경 변수가 다른 데이터베이스의 절반만 설명하는 일은 없습니다. 설정에 `database.path`가 있으면 `SHIELDON_DB_DRIVER`를 사용하지 않고, `database.connection`이나 `sqlite` 이외의 드라이버가 있으면 `SHIELDON_DB_PATH`를 사용하지 않습니다. `from_mapping()`과 `from_file()`은 기본적으로 프로세스의 환경 변수를 읽습니다. 설정 전체를 코드로 구성하는 경우(테스트 포함)에는 `env={}`를 넘겨 엉뚱한 `SHIELDON_*` 변수가 섞여 들지 않게 합니다. 잘못된 설정은 `ConfigError`가 되며, 문제의 키와 값이 어느 환경 변수에서 왔는지를 알려 줍니다. 예: `database.connection is required for driver mysql ... (database.driver from SHIELDON_DB_DRIVER)`. 전역 상태는 전혀 없습니다. `build()`는 모든 것을 담은 `Setup`을 반환하며, 앱은 이를 마운트하면 됩니다.

어떤 드라이버가 맞는지는 방화벽을 공유하는 프로세스와 서버의 수에 따라 달라집니다:

| 환경 | 데이터베이스 | 카운터 | 관리자 패널 세션 |
| --- | --- | --- | --- |
| 단일 프로세스(테스트, 데모) | `memory` | `memory` | `memory` |
| 한 서버의 여러 프로세스(`gunicorn -w 4`) | `sqlite`, `mysql`, `pgsql` | `database` | `database` |
| 여러 서버 | `mysql`, `pgsql` | `database` 또는 공유 Redis의 `cache` | `database` 또는 공유 Redis의 `cache` |

`memory`는 프로세스 단위입니다. `gunicorn -w 4`에서는 워커마다 차단, 카운터, 관리자 패널 세션이 따로 있어서, 한 워커에서 차단된 방문자가 다음 워커에서는 통과됩니다. `sqlite`는 한 호스트에 있는 파일이라 그 호스트의 프로세스끼리는 공유할 수 있지만 다른 서버는 쓸 수 없습니다. `database` 카운터는 원자적입니다(카운트 한 번에 SQL 문 하나). `cache` 카운터는 PHP 패키지와 마찬가지로 읽기와 쓰기를 두 단계로 처리하므로, 동시에 들어온 두 요청에서 카운트 하나가 누락될 수 있고, 그러면 필터가 조금 늦게 작동합니다. 정확성이 아니라 데이터베이스 부하를 줄이기 위해 선택하는 옵션입니다.

SQLite 파일을 사용하는 경우:

```python
from shieldon.config import ShieldonConfig, build
from shieldon.middleware import AsgiMiddleware

from myapp import app, settings  # your ASGI application and its settings

shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "sqlite", "path": "/var/lib/myapp/shieldon.sqlite"},
            "panel": {"secret_key": settings.SHIELDON_PANEL_KEY},
        }
    )
)
shieldon.migrate()  # creates the tables that are missing; safe on every start

app = AsgiMiddleware(app, shieldon.guard(), visitors=shieldon.visitors())
panel = shieldon.asgi_panel()  # Starlette / FastAPI: app.mount("/shieldon", panel)
```

`shieldon.guard()`는 `shieldon.firewall()`에 대한 미들웨어 `Guard`로, 관리자 패널의 설정 페이지가 저장한 내용을 요청마다 읽습니다. 챌린지를 받은 방문자를 얼마나 오래 차단할지(`bans.temporary_seconds`), 어떤 CAPTCHA를 쓸지(`captcha.driver`, `build(captchas={"image": ImageCaptcha(...), "pow": ...})`에 넘긴 것 중에서 선택), 차단 페이지에 사유와 연락처 링크를 표시할지(`pages.*`)입니다. Cloudflare, CloudFront, Google 로드 밸런서 또는 Azure Front Door 뒤에서 실행한다면 `build(trusted_edge=TrustedEdge.CLOUDFLARE)`를 지정하세요. 그러면 `shieldon.visitors()`는 엣지의 헤더에서 클라이언트 주소를 읽고, 관리자 패널의 엣지 방화벽 페이지가 관리하는 엣지 IP 대역을 신뢰합니다(데이터베이스에 저장되므로 수정 사항은 1분 안에 모든 서버에 적용됩니다). 나머지는 다음 작업을 스케줄링해 처리합니다:

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

(또는 직접 만든 작업에서 `shieldon.prune()`과 `shieldon.sync_edge()`를 호출합니다.) `edge.sync_on_change`가 켜져 있으면 방화벽이 영구 차단을 할 때 백그라운드에서 엣지 동기화도 시작되며, `shieldon.ban_alerts(channels)`는 `notifications.events`에 지정한 이벤트에 대해 알림을 보냅니다(그 `listeners()`를 `build(events=...)`에 넘기는 `EventDispatcher`에 등록하세요).

`shieldon.firewall()`은 PHP 패키지의 기본 단계(IP 규칙, 저장된 규칙, 신뢰할 수 있는 크롤러, 허니팟, 스캐너 프로브, User-Agent 및 헤더 규칙, 빈도 필터)를 실행합니다. 각 단계는 현재 적용 중인 설정으로 만들어지고, 관리자 패널의 규칙 구성 요소 페이지가 저장한 순서와 켜짐/꺼짐에 따라 실행되며, 그 페이지에서 만든 구성 요소도 포함됩니다. 관리자 패널에서 저장한 변경 사항은 재시작 없이 다음 요청부터, 데이터베이스를 공유하는 모든 프로세스와 서버에 적용됩니다. 방화벽은 요청마다 저장된 설정을 읽고(쿼리 한 번, 캐시 없음. 구성 요소가 하나라도 켜져 있으면 해당 행만 대상으로 한 번 더), 단계가 바뀌었을 때만 다시 구성합니다.

사용할 단계는 `stages`로 기본 순서대로 지정합니다. Shieldon이 설정으로부터 만드는 Shieldon 자체 단계의 id(`"ip"`, `"rule_list"`, `"trusted_bots"`, `"honeypot"`, `"probes"`, `"user_agent"`, `"header"`, `"rdns"`, `"frequency"`, `"cookie"`, `"referer"`, `"multi_session"`, `"session_limit"`), 직접 만든 단계 클래스, 또는 이미 만들어진 단계를 넣을 수 있습니다. 지정하지 않은 Shieldon 단계도 꺼진 상태로 관리자 패널에 표시됩니다. `factories`는 id별로 단계를 만들며, 단계가 켜져 있을 때만 `StageContext`(현재 적용 중인 설정, 레이아웃, 저장소들)로부터 만들어집니다. Shieldon 자체 단계의 생성 방식을 대체할 수도 있습니다:

```python
from shieldon.config import build
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.pipeline.stage_context import StageContext

from myapp.firewall import CountryRule  # a stage of your own (describe() gives "country")


def country(context: StageContext) -> CountryRule:
    return CountryRule(context.settings.strings("rules.ip.deny"))


shieldon = build(
    config,
    stages=["ip", "rule_list", "trusted_bots", "user_agent", CountryRule, "frequency"],
    factories={"country": country},
)
app = AsgiMiddleware(app, Guard(shieldon.firewall()))
```

직접 만든 `InspectionPipeline`도 여전히 사용할 수 있습니다(`shieldon.firewall(pipeline)`, 또는 빠른 시작처럼 `Firewall(pipeline)`). 이는 고급 용도로, 단계를 주어진 그대로 실행하므로 관리자 패널에 저장된 순서와 켜짐/꺼짐은 적용되지 않습니다. 관리자 패널이 이를 알아챌 수 있는 경우는 하나뿐입니다. 마지막 `shieldon.firewall(pipeline)` 호출이 관리자 패널을 제공하는 프로세스에서 이루어졌다면 시스템 페이지가 경고를 표시합니다(이후 `shieldon.firewall()`을 호출하면 사라집니다). 직접 만든 `Firewall(...)`이나 다른 프로세스 또는 워커에서의 `shieldon.firewall(pipeline)` 호출은 알 수 없습니다. 이 경우 시스템 페이지는 저장된 단계를 구성할 수 있고 `shieldon.firewall()`이 이를 실행한다는 것만 알려 주며, 경고는 표시하지 않습니다. `shieldon.resolve_challenge()`는 마지막 `shieldon.firewall()` 호출이 실행하는 파이프라인의 카운트를 초기화합니다. `Firewall`을 직접 만든다면 사용 중인 파이프라인을 넘기세요(`resolve_challenge(pipeline)`).

같은 설정을 JSON 파일에서, 또는 환경 변수만으로 읽을 수도 있습니다:

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

앱의 연결로 MySQL을 사용하는 경우(PostgreSQL이라면 `"pgsql"`). Shieldon에는 의존성이 없으므로 드라이버는 직접 선택합니다(PyMySQL, mysqlclient, MySQL Connector, psycopg, psycopg2 등). JSON에는 연결을 담을 수 없으므로 객체로 넘깁니다:

```python
import pymysql

from shieldon.config import ShieldonConfig, build


def connect() -> pymysql.Connection:
    return pymysql.connect(
        host="db.internal",
        user="myapp",
        password=settings.DB_PASSWORD,
        database="myapp",
        charset="utf8mb4",
    )


config = ShieldonConfig.from_file(
    "/etc/myapp/shieldon.json",  # {"database": {"driver": "mysql"}, "panel": {...}}
    objects={"database.connection": connect},
)
shieldon = build(config)
```

카운터와 관리자 패널 세션은 Redis에, 나머지는 데이터베이스에 두는 경우. `Cache`는 메서드가 네 개뿐이라 redis-py 기반 어댑터는 몇 줄이면 됩니다:

```python
import json

import redis

from shieldon.config import ShieldonConfig, build


class RedisCache:
    def __init__(self, client: redis.Redis) -> None:
        self._client = client

    def get(self, key: str, default: object = None) -> object:
        value = self._client.get(key)
        return default if value is None else json.loads(value)

    def set(self, key: str, value: object, ttl: int | None = None) -> bool:
        return bool(self._client.set(key, json.dumps(value), ex=ttl))

    def delete(self, key: str) -> bool:
        self._client.delete(key)
        return True

    def has(self, key: str) -> bool:
        return bool(self._client.exists(key))


cache = RedisCache(redis.Redis(host="cache.internal"))
shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "mysql", "connection": connect},
            "counters": {"driver": "cache", "cache": cache},
            "panel": {
                "secret_key": settings.SHIELDON_PANEL_KEY,
                "sessions": {"driver": "cache", "cache": cache},
            },
        }
    )
)
```

`shieldon` 명령도 같은 설정을 읽습니다(`--config FILE` 또는 환경 변수). `shieldon migrate --config /etc/myapp/shieldon.json`은 테이블을 만들고, `shieldon admin create ada --config /etc/myapp/shieldon.json`은 첫 Owner를 만듭니다. 이 명령은 MySQL이나 PostgreSQL 연결을 열 수 없으므로, 이 경우에는 앱이 구성하는 설정을 사용해 직접 만든 스크립트에서 실행하세요:

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## 관리자 패널(프리뷰)

Shieldon 관리자 패널(PHP 패키지의 React 프런트엔드를 빌드해 wheel에 포함했으므로 Node가 필요 없음)은 독립된 ASGI 또는 WSGI 앱으로 `/shieldon` 아래에서 실행됩니다. 이 프리뷰는 로그인(비밀번호, 2단계 인증이 켜져 있으면 이어서 TOTP 코드 또는 복구 코드)을 지원하고, 세션을 서버 측에 보관하면서 불투명한 쿠키와 CSRF 토큰으로 보호하며, 민감한 변경 전에는 비밀번호를 다시 묻고(sudo 모드), 비밀번호와 코드 추측 시도를 제한하고, 계정 페이지(비밀번호, 2단계 인증, 복구 코드)를 제공합니다. 다른 페이지도 제공합니다. 대시보드, 규칙, 방화벽 로그, 감사 로그(별도의 `panel_audit` 테이블에 보관), 사용자, 설정, 상태 점검이 포함된 시스템 페이지, 엣지 방화벽 페이지(제공자별 테스트와 차단 목록, 엣지 네트워크의 IP 대역), 규칙 구성 요소 페이지(파이프라인, 순서 검사 결과, 요청 테스터, 프로브 테스터)입니다. `shieldon.firewall()`이 만드는 방화벽은 규칙 구성 요소 페이지에 저장된 대로 단계를 실행하므로, 대시보드와 그 페이지에 보이는 것이 곧 방화벽이 실행하는 것입니다. 파이프라인을 받지 않은 관리자 패널(`PanelOptions(pipeline=...)`, `build()`가 설정함)은 이를 알 수 없으며, 시스템 페이지에도 그렇게 표시됩니다. 각 페이지에서 하는 모든 변경(규칙, 설정, 로고, 사용자와 2단계 인증 정책, 엣지 차단 목록, IP 대역과 동기화, 파이프라인과 구성 요소)은 방화벽 저장소에 대해 동일한 Core 액션을 거치므로, 다음 요청부터 저장소를 공유하는 모든 프로세스에 적용됩니다. REST API와 MCP 서버는 아직 이 포팅판에 없습니다. 페이지의 설명은 이 패키지(그 설정, `ShieldonConfig`, 클래스와 명령)에 관한 것이며, 원본인 PHP 패키지에 관한 것이 아닙니다. 개발 단계는 [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)를 참고하세요.

첫 Owner는 명령줄에서 계정을 보관하는 SQLite 파일에 만듭니다(관리자 패널에는 가입 페이지가 없습니다):

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

그런 다음 관리자 패널을 앱 옆에 마운트합니다. 설정(위의 "저장소 선택")으로 얻은 `shieldon.asgi_panel()`은 표시할 방화벽의 규칙, 로그, 설정도 함께 넘기고, 감사 로그를 데이터베이스에 보관합니다:

```python
import sqlite3

from shieldon.panel import AsgiPanel, PanelOptions
from shieldon.panel.stores import (
    PanelSchema,
    SqlAccountStore,
    SqlAuditLog,
    SqlLimitStore,
    SqlSessionStore,
    SqlTwoFactorPolicyStore,
)
from shieldon.storage.sql.database import Database

from myapp import settings  # your settings

panel_db = Database(sqlite3.connect("/var/lib/myapp/panel.sqlite", check_same_thread=False))
PanelSchema(panel_db).create()

panel = AsgiPanel(
    PanelOptions(
        secret_key=settings.SHIELDON_PANEL_KEY,  # 32 characters or more, kept secret
        accounts=SqlAccountStore(panel_db),
        sessions=SqlSessionStore(panel_db),
        limits=SqlLimitStore(panel_db),
        two_factor_policy=SqlTwoFactorPolicyStore(panel_db),
        audit=SqlAuditLog(panel_db),
        # The firewall's stores, the pages show: rules=, logs=, settings=, edge_state=,
        # and its pipeline (pipeline=setup.pipeline) so they show the stages it runs
    )
)
# Starlette / FastAPI: app.mount("/shieldon", panel)
```

`WsgiPanel`은 WSGI용으로 동일한 기능을 합니다. [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)에는 모든 옵션, 프런트엔드를 PHP 저장소에서 복사해 빌드하는 방법, 그리고 차이점이 정리되어 있습니다.

## 문서

전체 문서는 [terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/ko/)에서 볼 수 있습니다.

- **시작하기:** [설치](https://terrylinooo.github.io/shieldon.py/ko/guide/installation.html),
  [동작 방식](https://terrylinooo.github.io/shieldon.py/ko/guide/how-it-works.html),
  [설정](https://terrylinooo.github.io/shieldon.py/ko/guide/configuration.html),
  [미들웨어 및 프레임워크](https://terrylinooo.github.io/shieldon.py/ko/guide/middleware.html).
- **보안 기능:** [규칙 구성 요소](https://terrylinooo.github.io/shieldon.py/ko/guide/rule-components.html),
  [허니팟](https://terrylinooo.github.io/shieldon.py/ko/guide/honeypot.html),
  [스캐너 프로브](https://terrylinooo.github.io/shieldon.py/ko/guide/scanner-probes.html),
  [다른 사이트 대상 요청 차단](https://terrylinooo.github.io/shieldon.py/ko/guide/cross-site-bans.html),
  [JavaScript 쿠키](https://terrylinooo.github.io/shieldon.py/ko/guide/javascript-cookie.html),
  [CAPTCHA 드라이버](https://terrylinooo.github.io/shieldon.py/ko/guide/captcha.html).
- **운영:** [차단, 허용 및 정리](https://terrylinooo.github.io/shieldon.py/ko/guide/actions.html),
  [저장소](https://terrylinooo.github.io/shieldon.py/ko/guide/storage.html),
  [알림](https://terrylinooo.github.io/shieldon.py/ko/guide/alerts.html),
  [엣지 방화벽](https://terrylinooo.github.io/shieldon.py/ko/guide/edge-firewalls.html),
  [fail2ban으로 서버에서 차단](https://terrylinooo.github.io/shieldon.py/ko/guide/fail2ban.html),
  [여러 서버에서 실행하기](https://terrylinooo.github.io/shieldon.py/ko/guide/several-servers.html),
  [알려진 제한 사항](https://terrylinooo.github.io/shieldon.py/ko/guide/known-limitations.html).
- **확장:** [확장하기](https://terrylinooo.github.io/shieldon.py/ko/guide/extending.html).
- **기여자:** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md)는 이 포팅판이 PHP 소스를 어떻게 따르는지와 의도적으로 달라진 모든 부분을 설명합니다.
  [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md)에는 릴리스별 변경 사항이 정리되어 있습니다.

## 개발

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## 다른 언어 버전

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), 최고 수준의 Laravel 통합 제공([문서](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## 제작자

**Terry Lin** 제작 — [terryl.in](https://terryl.in) · [Blog (한국어)](https://terryl.in/ko/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com/ko/)

## 라이선스

MIT. [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE)를 참고하세요.
