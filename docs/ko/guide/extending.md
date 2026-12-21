# 확장하기

[전체 문서](README.md)

Shieldon은 잘 알려진 몇 가지 지점에서 확장할 수 있도록 만들어졌습니다. 이
페이지에서는 직접 스테이지를 작성하고 설명하는 방법, 스테이지에서 차단을
요청하는 방법, CAPTCHA 드라이버를 추가하는 방법, 런타임 설정을 추가하는
방법, 그리고 저장소를 교체하는 방법을 다룹니다.

## 직접 만드는 스테이지 {#your-own-stage}

스테이지는 `inspect(visitor)`를 가지고 `Verdict` 또는 `None`을 반환하는
모든 객체입니다(`shieldon.inspection.stage.Stage` 계약). 파이프라인에서
알맞은 위치에 넣으세요. 방문자별로 집계하는 스테이지라면
`reset(visitor)` 메서드(`Resettable`)도 구현하여, CAPTCHA를 풀면 집계가
처음부터 다시 시작되도록 하세요. 판정에는 `Reason.CUSTOM_RULE`을 지정하고
detail에 어떤 규칙이 일치했는지 적으세요. 로그에 둘 다 표시되며, 내장
사유는 내장 스테이지용으로 남겨 둡니다.

```python
from shieldon.enums.reason import Reason
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


class BlockWpLoginProbes:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.path.startswith("/wp-login.php"):
            return Verdict.deny(Reason.CUSTOM_RULE, "probe for WordPress")
        return None


pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BlockWpLoginProbes()]
)
```

다음 스테이지가 결정하도록 하려면 `None`을 반환하세요. 어떤 스테이지도
결정하지 않으면 파이프라인의 판정은 `Verdict.undecided_allow()`이며, 그
동작은 `Action.ALLOW`입니다. 판정은 `is_allowed()`나 `action`으로
확인하고, 절대 `Verdict.allow()`와 비교하지 마세요.

스테이지는 모든 요청마다 요청의 스레드에서 실행됩니다. 가볍게 유지하고,
느린 작업(데이터베이스, DNS)은 캐시 뒤에 두세요. 판단할 수 없는 요청이라고
해서 예외를 일으켜서는 안 됩니다. 방화벽은 실패 시 닫힘(fail closed)으로
동작하므로, 예외를 일으키는 스테이지는 그 요청을 실패시킵니다.

### 스테이지 설명하기 {#describing-your-stage}

스테이지에 이름, 설명, 옵션, 그리고 무엇을 판정하는지를 부여하려면 대신
`DescribedStage`를 상속하세요. 클래스 메서드 `describe()`는 스테이지를 만들지
않고도 읽히므로, 꺼져 있는 스테이지에는 비용이 들지 않습니다. id는 저장된
순서가 가리키는 이름이므로(소문자 하나로 시작하고 이어서 소문자, 숫자, `_`,
`.`, `-`로 구성되며 최대 64자), 한 번 릴리스한 뒤에는 바꾸지 마세요.
[순서 검사](rule-components.md#the-order-check)는 스테이지의 종류, 판정,
비용으로 스테이지를 평가합니다.

```python
from shieldon.enums.action import Action
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.stage_description import StageDescription


class BlockCountries(DescribedStage):
    def __init__(self, country_of, blocked: set[str]) -> None:
        self._country_of = country_of  # your GeoIP lookup: an address to a country code
        self._blocked = blocked

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="app.countries",
            name="Countries",
            description="Denies requests from the blocked countries. One GeoIP lookup in memory.",
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.MEMORY,
            settings=["app.countries."],
            translations={"zh_TW": {"name": "國家"}},
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        country = self._country_of(visitor.ip)
        if country in self._blocked:
            return Verdict.deny(Reason.CUSTOM_RULE, f"country {country}")
        return None


stage = BlockCountries(lambda ip: "XX", {"XX"})
```

`settings`에는 이 스테이지의 옵션인 런타임 설정의 키 접두사를
나열합니다([직접 만드는 설정](#your-own-settings)). 직접 만든 관리 페이지에서
스테이지 옆에 표시하기 위한 것입니다. `StageCost.MEMORY`는
`PipelineTrial`에게 샘플 요청으로 이 스테이지를 실행해도 된다고 알립니다.
스테이지가 요청만 읽고 아무것도 보관하지 않을 때만 지정하세요.

### 차단 요청하기 {#asking-for-a-ban}

스테이지는 허니팟과 스캐너 프로브처럼 방화벽에 방문자를 차단하도록 요청할
수 있습니다. `Verdict.deny(reason, ban=BanRequest.for_seconds(3600))`(또는
`BanRequest.for_good()`)를 반환하고, `bans=True`로 설명하세요. 그러면
방문자를 통과시키는 스테이지보다 위에서 실행될 때 순서 검사가 경고합니다.
`BanRequest.for_seconds(3600).waiting_for(3, 600)`은 해당 주소에서 600초
안에 그런 요청이 세 번째로 들어올 때까지 기다리며, 집계는 `RequestedBans`에
전달한 카운터 저장소에서 이루어집니다. 내부 주소는 절대 차단되지 않으며,
수동 차단을 대체하지도 않습니다. 차단은 `stage_ban`으로
[알림](alerts.md)이 전송되며, 무기한 차단은
[엣지 방화벽](edge-firewalls.md)으로 푸시됩니다.

```python
from shieldon.inspection.ban_request import BanRequest
from shieldon.rules.requested_bans import RequestedBans


class BanXmlRpc:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.normalized_path == "/xmlrpc.php" and visitor.method == "POST":
            ban = BanRequest.for_seconds(3600).waiting_for(3, 600)
            return Verdict.deny(Reason.CUSTOM_RULE, "xmlrpc", ban=ban)
        return None


firewall = Firewall(
    InspectionPipeline([IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BanXmlRpc()]),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

## 직접 만드는 CAPTCHA {#your-own-captcha}

드라이버는 챌린지 폼에 넣을 필드의 HTML을 반환하는
`form(visitor, options)`와, 전송된 필드가 문제를 풀었는지 알려 주는
`verify(visitor, input)`를 가진 모든 객체입니다(`CaptchaInterface` 계약).
폼에 스타일시트가 필요하다면 `HasStyles`(메서드 하나, `styles()`)를
상속하세요. 미들웨어가 이를 챌린지 페이지의 `<head>`에 넣습니다. 다른
드라이버와 마찬가지로 `Guard`에 전달하세요:

```python
from collections.abc import Mapping

from shieldon.captcha.form_options import FormOptions


class QuestionCaptcha:
    """A question only a person who read the page could answer."""

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        label = options.text("question.label", "What is the name of this site?")
        return f'<label>{label} <input name="answer" required></label>'

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        return str(input.get("answer", "")).strip().lower() == "example"


guard = Guard(firewall, captcha=QuestionCaptcha(), resolve=ResolveChallenge(rules, pipeline))
```

실제 드라이버는 자체 호스팅 드라이버가 서명된 토큰과 카운터 저장소로 하듯이,
정답을 방문자에게 묶어 두고 한 번만 사용되도록 해야 합니다. 폼에 넣는
내용은 무엇이든 이스케이프하세요.

## 직접 만드는 설정 {#your-own-settings}

스키마에 설정을 추가하면 직접 만든 옵션을 런타임에 편집할 수 있으며,
Shieldon의 설정과 똑같이 검증됩니다:

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

이 스키마를 `Settings.resolve()`와 `UpdateSettings`에 전달하세요.
[런타임 설정](configuration.md#run-time-settings)을 참고하세요.

## 다른 저장소 {#other-stores}

모든 저장소는 계약(`shieldon.contracts`의 `typing.Protocol`)이므로, 직접
만드는 저장소에는 기반 클래스가 필요하지 않습니다:

| 계약 | Shieldon 제공 구현 | 보관하는 내용 |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`, `InMemoryRuleRepository` | 차단과 허용. |
| `LogRepository` | `SqlLogRepository`, `InMemoryLogRepository` | 차단된 요청. |
| `SettingsRepository` | `SqlSettingsRepository`, `InMemorySettingsRepository` | 런타임 설정. |
| `EdgeStateRepository` | `SqlEdgeStateRepository`, `InMemoryEdgeStateRepository` | 엣지 동기화의 실행 기록. |
| `CounterStore` | `SqlCounterStore`, `CacheCounterStore`, `InMemoryCounterStore` | 카운터와 풀. |
| `Cache` | 없음. 사용 중인 캐시 위에 직접 작성하세요. [스토리지](storage.md#a-cache-of-your-own) 참고 | `CacheCounterStore`와 `CachedResolver`가 보관하는 내용. |
| `ComponentRepository` | 없음 | [컴포넌트](rule-components.md#components-built-from-data). |
| `HostnameResolver` | `SystemResolver`, `CachedResolver` | DNS 조회. |
| `EventDispatcherInterface` | `EventDispatcher` | 이벤트. `dispatch(event)`를 가진 모든 객체. |

테스트 스위트는 Shieldon이 제공하는 모든 저장소에 같은 계약 테스트를
실행합니다. 패키지 저장소에서 여러분의 저장소에도 이 테스트를 실행해 보세요.

## 함께 보기 {#see-also}

- [동작 방식](how-it-works.md): 스테이지가 합류하는 파이프라인.
- [규칙 컴포넌트](rule-components.md): 순서 검사와 dry run.
- [PORTING.md](../../../PORTING.md): 포트가 PHP 소스를 따르는 방식.
