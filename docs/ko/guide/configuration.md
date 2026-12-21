# 설정

[전체 문서](README.md)

Shieldon for Python은 코드로 구성합니다. 옵션을 지정해 단계를 생성하고 이를 `Firewall`에
전달합니다. 일부 옵션은 런타임에 변경할 수도 있으며, 이 값은 데이터베이스에 저장되어 정적
구성 위에 덧씌워집니다. 이 페이지는 각 단계의 옵션과 기본값, 런타임 설정과 이를 재시작 없이
적용하는 방법, 그리고 방문자에게 표시되는 페이지를 다룹니다.

## 단계 {#the-stages}

모든 옵션은 생성자 인수입니다. 아래 표는 각 단계에 필요한 것과 옵션 및 기본값을 정리한
것입니다.

| 단계 | 필요한 것 | 옵션(기본값) |
|---|---|---|
| `IpRule` | | `allow=()`, `deny=()`, `deny_all=False`. IPv4 및 IPv6 주소와 CIDR 대역. |
| `RuleListRule` | 규칙 저장소, 시계 | `escalation=None`: `Escalation(attempts=10, within=5, reset_after=1800)`을 지정하면 반복되는 임시 차단을 영구 차단으로 전환합니다. |
| `TrustedBotRule` | 리졸버, 카운터 스토어, 시계 | `bots=None`(`TrustedBot.defaults()`: Google, Bing, Yahoo, Yandex, Facebook, Twitter), `deny_impostors=True`, `lookups_per_client=10` 및 `lookups_total=100`(1분 기준, `None`이면 전체 제한 없음), `remember_verified=3600`, `remember_impostors=300`, `ipv6_prefix=64`. |
| `HoneypotRule` | 트랩 파일 또는 트랩 세트 | `ban_seconds=86400`(`None`이면 영구), `crawlers=()`, `ban_cross_site=False`. [허니팟](honeypot.md)을 참고하세요. |
| `ProbeRule` | 프로브 카탈로그 | `ban_seconds=86400`, `ban_after=3`, `ban_window=600`, `crawlers=()`, `ban_cross_site=False`, `routes=None`. [스캐너 프로브](scanner-probes.md)를 참고하세요. |
| `UserAgentRule` | | `deny=()`(대소문자를 구분하지 않는 일반 텍스트 조각), `deny_empty=False`. |
| `HeaderRule` | | `deny=None`(헤더 이름과 조각 목록의 매핑), `require=()`(`Accept-Language`처럼 반드시 전송되어야 하는 헤더). |
| `RdnsRule` | 리졸버 | `deny=()`(도메인), `require_hostname=False`, `require_forward_match=False`. 옵션을 하나도 설정하지 않으면 아무것도 조회하지 않습니다. |
| `FrequencyFilter` | 카운터 스토어, 시계 | `per_second`, `per_minute`, `per_hour`, `per_day`. 각각 기본값은 `None`(꺼짐). `ipv6_prefix=64`. |
| `CookieFilter` | 카운터 스토어, 시계 | `name="ssjd"`, `value="1"`, `limit=5`, `window=3600`, `ipv6_prefix=64`. [JavaScript 쿠키](javascript-cookie.md)를 참고하세요. |
| `RefererFilter` | 카운터 스토어, 시계 | `limit=10`, `window=3600`, `ipv6_prefix=64`. |
| `MultiSessionFilter` | 카운터 스토어 | `limit=5`, `window=3600`, `ipv6_prefix=64`. |
| `SessionLimitFilter` | 카운터 스토어 | `limit=1000`(동시 접속 방문자 수), `period=300`(마지막 요청 이후 초), `ipv6_prefix=64`. |

`Firewall`이 파이프라인 외에 받는 인수는 다음과 같습니다.

| 인수 | 역할 |
|---|---|
| `events` | 로그와 [알림](alerts.md)을 위한 이벤트 디스패처. `EventDispatcher`는 최소한의 구현입니다. |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)`: 챌린지를 받은 방문자를 CAPTCHA를 풀 때까지 차단합니다. [차단](how-it-works.md#bans)을 참고하세요. |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)`: 허니팟, 스캐너 프로브, 직접 만든 단계가 요청한 차단을 저장합니다. `counters`가 없으면 `ban_after`를 기다리지 않고 첫 요청에서 바로 차단합니다. |
| `clock` | 이벤트 시각에 사용할 시계. 기본값은 `SystemClock`. |

Shieldon 단계가 의미 있게 동작하는 순서와 PHP 패키지의 기본 제한값으로 구성한 전체
파이프라인은 다음과 같습니다.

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

원하지 않는 단계는 빼 두세요. 목록에 없는 단계는 비용이 들지 않습니다. 각 생성자는 옵션을
검사하고 맞지 않는 값이 있으면 `ValueError`(또는 `TypeError`)를 발생시키므로, 오타가 있으면
방화벽이 조용히 약해지는 대신 시작 시점에 프로세스가 멈춥니다.

## 런타임 설정 {#run-time-settings}

`SettingsSchema.defaults()`는 런타임에 변경할 수 있는 설정과 각 설정이 허용하는 값을
나열합니다. 키는 PHP 패키지의 구성을 따릅니다.

| 키 | 담고 있는 값 |
|---|---|
| `rules.ip.allow`, `rules.ip.deny`, `rules.ip.deny_all` | IP 규칙의 목록. |
| `rules.user_agent.*`, `rules.header.require`, `rules.rdns.*`, `rules.trusted_bots.deny_impostors` | 그 밖의 규칙 옵션. |
| `filters.frequency.per_second` ... `per_day`, `filters.cookie.*`, `filters.referer.*`, `filters.multi_session.*`, `filters.session_limit.*` | 필터의 제한값과 윈도우. |
| `bans.temporary_seconds`, `bans.escalation.*` | 임시 차단 기간과 단계적 차단. |
| `honeypot.*`, `probes.*` | 허니팟과 스캐너 프로브의 차단, 그룹, 패턴 및 예외. |
| `captcha.driver`, `pages.show_reason`, `pages.contact_url`, `logs.retention_days`, `notifications.events` | CAPTCHA 드라이버 이름, 페이지 옵션, 로그 보존 기간, 알림 이벤트. |
| `pipeline.order`, `pipeline.enabled`, `pipeline.disabled` | 단계의 순서와 켜고 끄는 스위치. [규칙 구성 요소](rule-components.md)를 참고하세요. |
| `edge.*` | 자격 증명을 포함한 [엣지 방화벽](edge-firewalls.md) 설정. |

Shieldon은 이 값들을 저장하고 검사하며, 코드가 단계를 생성할 때(아래 참고) 이 값을 읽습니다.
따라서 읽지 않는 키는 아무것도 바꾸지 않습니다. 클래스, 연결, 파일을 지정하는 항목은
의도적으로 정적으로 유지됩니다. 설정이 코드를 로드해서는 안 되기 때문입니다. 저장된 값은
`SqlSettingsRepository` 같은 `SettingsRepository`에 보관됩니다.

`Settings.resolve()`는 현재 적용 중인 설정을 반환합니다. 정적 구성(중첩된 dict) 위에 저장된
값을 덧씌우고, 각 값의 타입을 지정하고 검사합니다. 환경 변수에서 온 문자열은 해당 타입으로
읽히며("60"은 60, "false"는 False), 맞지 않는 값은 건너뛰지 않고 `InvalidSetting`(설정을
`key`로 알려 주는 `ValueError`)을 발생시키므로, 오타 때문에 방화벽이 모르는 사이에 약해지는
일은 없습니다.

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

아래와 같이 현재 적용 중인 설정으로 단계를 생성하면, 런타임에 변경한 내용이 다음 요청부터
적용됩니다.

### 설정 변경 {#changing-a-setting}

설정은 `UpdateSettings`로 변경합니다. 스키마에 있는 키만 허용되고 각 값의 타입이 지정되며,
무엇이든 기록하기 전에 결과를 정적 구성 위에서 해석해 보므로, 다음 요청을 망가뜨릴 값은 이
단계에서 거부됩니다.

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=`는 무엇이든 기록되기 전에, 적용될 설정과 변경된 키를 인수로 호출됩니다.
  거부하려면 `ValueError`를 발생시키세요(예를 들어 키가 없는 CAPTCHA 드라이버를 선택한 경우).
- 이벤트 디스패처(`events=`)를 전달하면 변경할 때마다 `SettingsUpdated`를 디스패치합니다.
- `schema.with_settings(...)`로 직접 정의한 설정을 추가할 수 있습니다.
  [확장하기](extending.md#your-own-settings)를 참고하세요.

### 재시작 없이 변경 적용 {#applying-changes-without-a-restart}

미들웨어는 `Guard` 대신 함수를 받을 수 있으며, 요청마다 한 번씩 이를 호출합니다(ASGI
미들웨어는 워커 스레드에서 호출). 그 함수 안에서 현재 적용 중인 설정으로 Guard를 생성해
보관하고, 설정이 바뀌면 버리세요. `SettingsUpdated`는 변경을 수행한 프로세스에서만
디스패치되므로, 다른 워커는 시간 제한을 두어 따라오게 합니다.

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

스토어(데이터베이스 연결, 카운터 스토어)는 `build_guard()` 밖에 두고 공유하세요. 다시 생성해야
하는 것은 단계와 그 제한값뿐입니다.

### 자격 증명 {#credentials}

엣지 공급자의 자격 증명(`edge.providers.cloudflare.api_token` 등)도 저장할 수 있으므로,
배포 없이 엣지를 설정할 수 있습니다. 자격 증명은 평문이 아니라 항상 봉인된 상태로
저장됩니다. `UpdateSettings`에 `SecretBox`(`secrets=`)를 전달해야 하며, 이는 직접 구현한
인증 암호화 위에서 `seal(secret) -> str`과 `open(sealed) -> str`을 제공하는 객체입니다.
전달하지 않으면 자격 증명 저장을 거부합니다. 표준 라이브러리에는 인증 암호화가 없으므로
Shieldon은 `SecretBox`를 제공하지 않습니다. [cryptography](https://cryptography.io/)의
`Fernet`이나 `AESGCM`처럼 신뢰하는 라이브러리를 사용해 애플리케이션에서 직접 작성하고, 키는
데이터베이스 밖에 보관하세요. `settings.secret(key, box)`는 봉인된 값을 다시 열어 `Secret`을
반환하며, 그 `repr()`은 절대 값을 보여 주지 않습니다. 저장된 시크릿을 열 수 없는 경우(키가
바뀌었거나 값이 변조된 경우)에는 `UnreadableSecret`이 발생하며, 이때 설정 이름만 알려 주고
값은 절대 드러내지 않습니다.

## 방문자에게 표시되는 페이지 {#the-pages-visitors-see}

`Guard`는 `DefaultPages`로 차단 페이지(403 또는 503)와 챌린지 페이지(403, 오답 후에는
422)를 그립니다. 이는 외부 리소스를 사용하지 않는 단순한 영어 페이지입니다. 다음 두 인수로
이를 변경할 수 있습니다.

- `pages`: `blocked(verdict)`와 `challenge(form, styles, options)`를 가진 객체로, 각각
  완전한 HTML 문서를 반환하여 사이트의 스타일과 언어로 페이지를 그립니다. `styles`는
  `<head>` 안의 `<style>`에 넣을 CAPTCHA 스타일시트(슬라이더에 있음)이며,
  `options.nonce`와 함께 사용합니다. `DefaultPages(show_reason=True)`는 차단 페이지에
  `minutely_limit` 같은 사유 코드를 추가합니다.
- `form_options`: 방문자와 직전 답변의 실패 여부를 받아 CAPTCHA의 `FormOptions`를 반환하는
  함수입니다. `FormOptions`에는 언어(`FormOptions("zh-TW")`), 드라이버별 텍스트
  (`"image.label"`, `"pow.working"`, `"noscript"` 등), 그리고 드라이버가 `<script>`와
  `<style>`에 붙이는 Content-Security-Policy nonce가 담깁니다.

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

## 함께 보기 {#see-also}

- [설치](installation.md).
- [차단, 허용 및 정리](actions.md): 규칙과 설정을 변경하는 액션.
- [확장하기](extending.md#your-own-settings): 직접 정의하는 설정.
