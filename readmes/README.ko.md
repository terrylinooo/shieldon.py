<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="빌드 상태"></a>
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
```

## 다른 언어 버전

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), 최고 수준의 Laravel 통합 제공([문서](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## 제작자

**Terry Lin** 제작 — [terryl.in](https://terryl.in) · [Blog (한국어)](https://terryl.in/ko/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com/ko/)

## 라이선스

MIT. [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE)를 참고하세요.
