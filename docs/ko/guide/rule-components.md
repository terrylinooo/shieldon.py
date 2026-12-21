# 규칙 구성 요소

[전체 문서](README.md)

PHP 패키지에서는 관리자 패널의 규칙 구성 요소 페이지에서 검사 단계의 순서를 정하고,
단계를 켜고 끄며, 코드 없이 새 구성 요소를 만듭니다. Python 포팅판에는 패널이 없지만
그 페이지를 이루는 모든 요소를 제공하므로, 같은 기능을 직접 운영하는 관리자에게
제공하거나 코드로 관리할 수 있습니다. 이 페이지에서는 순서가 어디에서 정해지는지,
순서를 판단하는 순서 검사, 실행 중 순서 변경, 데이터로 만드는 구성 요소, 그리고
요청 하나를 파이프라인에 시험해 보는 드라이 런을 다룹니다. 단계 자체에 대해서는
[동작 방식](how-it-works.md)을 참고하세요.

## 순서는 어디에서 정해지는가 {#where-the-order-comes-from}

가장 단순한 파이프라인은 `InspectionPipeline`에 넘기는 목록입니다. 단계는 그
순서대로 실행되며, 목록에서 뺀 단계는 아무 비용도 들지 않습니다. 배포 없이 순서를
바꿀 수 있게 하려면 파이프라인을 `PipelineLayout`으로 기술하세요. 설정한 단계,
Shieldon 자체 단계(`BuiltinStages.CLASSES`), 그리고 구성 요소에 더해, 세 가지
런타임 설정에 저장된 값이 그 위에 적용됩니다.

- `pipeline.order`: 순서입니다. 기본값과 달라졌을 때만 저장됩니다.
- `pipeline.enabled`와 `pipeline.disabled`: 기본값과 달리 켜거나 끈 단계입니다.
  한 번도 전환하지 않은 단계는 계속 설정을 따릅니다.

레이아웃을 구성할 때마다 이 값들이 설정과 병합됩니다.

- 저장된 값이 없으면 설정한 단계가 그 순서대로 실행됩니다. 설정에서 빠진
  Shieldon 자체 단계도 꺼진 상태로 목록에 포함되며, 기본 순서에서 바로 앞에 있는
  내장 단계 뒤에 놓입니다. 구성 요소는 첫 번째 필터 앞에 꺼진 상태로 놓입니다.
- 저장된 순서는 유지됩니다. 그 뒤에 추가된 단계(설정에 추가된 클래스, 새 구성
  요소)는 기본 순서에서 바로 앞에 있는 단계 뒤에 놓이고, 사라진 단계는 제외되어
  `layout.unknown`에 기록됩니다.
- `pipeline.disabled`에 있는 단계는 꺼지고, `pipeline.enabled`에 있는 단계는 켜지며,
  그 밖의 단계는 설정에 포함되어 있으면 켜집니다.

```python
from shieldon.components.component_stage import ComponentStage
from shieldon.enums.stage_source import StageSource
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
settings = Settings.resolve({}, store.all(), schema)

# How each stage is built when it is switched on.
factories = {
    IpRule: lambda: IpRule(allow=config.IP_ALLOW),
    RuleListRule: lambda: RuleListRule(rules, clock),
    ProbeRule: lambda: ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
    UserAgentRule: lambda: UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
    FrequencyFilter: lambda: FrequencyFilter(counters, clock, per_second=5, per_minute=60),
}


def entry(stage_class: type) -> PipelineEntry:
    return PipelineEntry(stage_class.describe(), StageSource.BUILTIN, True, stage_class)


layout = PipelineLayout.arrange(
    [entry(stage_class) for stage_class in factories],  # configured, in this order
    [entry(stage_class) for stage_class in BuiltinStages.CLASSES],
    [],  # components, below
    settings.get("pipeline.order"),
    settings.strings("pipeline.enabled"),
    settings.strings("pipeline.disabled"),
)


def build(entry: PipelineEntry):
    if entry.component is not None:
        return ComponentStage(entry.component)
    return factories[entry.stage_class]()


pipeline = InspectionPipeline([build(entry) for entry in layout.enabled()])
```

켜진 단계만 만들어지므로, 꺼진 단계는 생성자가 실행되지 않으며 잘못된 옵션이
있어도 요청을 망가뜨리지 않습니다. `layout.entries`는 켜졌든 꺼졌든 모든 단계를
설명(이름, 무엇을 판정하는지, 요청 하나에 드는 비용)과 함께 나열하며, 직접 만든
관리자 페이지라면 이것을 보여 주면 됩니다. 직접 작성한 단계의 `PipelineEntry`에는
소스로 `StageSource.APP`을 지정하세요.

## 순서 검사 {#the-order-check}

`OrderJudge().judge(layout, temporary_bans)`는 켜진 단계를 순서대로 판단하고 그
결과를 반환합니다. `finding.is_error()`는 어떤 결과를 거부해야 하는지 알려 줍니다.
자신이 무엇인지 설명하는 단계([`DescribedStage`](extending.md#describing-your-stage))만
판단 대상입니다.

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

일부 규칙은 단계가 스스로 밝힌 동작을 바탕으로 모든 단계에 적용됩니다.

| 결과 | 종류 | 이유 |
|---|---|---|
| 허용할 수 있는 단계가 필터 아래에서 실행됨 | Shieldon 자체 단계는 오류, 구성 요소나 앱 단계는 경고 | 이 단계가 통과시키는 방문자가 먼저 집계되고 챌린지를 받을 수도 있습니다. 구성 요소라면 의도한 것일 수 있습니다(모두 집계한 다음 API는 쿠키 검사를 건너뛰게 하는 경우). |
| 거부하거나 챌린지하는 단계(필터가 아니며 허용할 수 없는 단계)가 필터 아래에서 실행됨 | 경고 | 요청이 먼저 집계되고, 필터가 대신 챌린지하거나 차단할 수 있습니다. |
| 허용할 수 없는 DNS 조회가, 거부하는 더 저렴한 단계보다 먼저 실행됨 | 경고 | 저렴한 단계가 거부했을 요청에 조회 비용이 듭니다. |
| 모든 단계가 꺼져 있음 | 경고 | 모든 요청이 통과합니다. |

다른 규칙들은 ID를 기준으로, 관리자가 Shieldon 자체 단계에 기대하는 동작을 지킵니다.

| 결과 | 종류 | 이유 |
|---|---|---|
| 저장된 규칙(`rule_list`)이 IP 규칙과 허용할 수 있는 단계(다음 행)를 제외한, 차단하는 단계(필터 제외) 아래에서 실행됨 | 오류 | `AllowIp`로 허용한 주소가 여전히 차단될 수 있습니다. |
| IP 규칙이 아닌, 허용할 수 있는 단계가 저장된 규칙 위에서 실행됨 | 신뢰할 수 있는 크롤러는 오류, 구성 요소나 앱 단계는 경고 | 이 단계가 들여보내는 대상은 수동 차단과 임시 차단을 건너뜁니다. |
| IP 규칙(`ip`)이 저장된 규칙을 제외한, 차단하는 단계 아래에서 실행됨 | 오류 | IP 허용 목록이 더 이상 우선하지 않습니다. |
| 저장된 규칙이 IP 규칙 위에서 실행됨 | 경고 | 차단이 IP 허용 목록보다 우선합니다. |
| 허용할 수 있는 구성 요소나 앱 단계가 IP 규칙 위에서 실행됨 | 경고 | 이 단계가 들여보내는 대상은 IP 차단 목록을 건너뜁니다. |
| IP 규칙, 저장된 규칙, 차단을 요청하는 단계를 제외하고, 차단하며(필터 제외) 허용할 수 없는 단계가 신뢰할 수 있는 크롤러 위에서 실행됨 | 경고 | 이 단계에 걸린 실제 검색 엔진이 검증되기 전에 차단됩니다. |
| 차단을 요청하는 단계(허니팟, 스캐너 프로브)가 IP 규칙과 저장된 규칙을 제외한, 허용할 수 있는 단계 위에서 실행됨 | 경고 | 그 단계가 들여보냈을 대상(예: 신뢰할 수 있는 크롤러)이 대신 차단됩니다. |
| 온라인 제한이 그 위에 빈도 필터 없이 실행됨 | 경고 | 쿠키를 버리는 봇이 요청할 때마다 자리를 하나씩 차지합니다. |
| 임시 차단이 켜져 있는데 저장된 규칙이 꺼져 있음 | 경고 | 차단은 저장되지만 아무것도 그것을 적용하지 않습니다. |

따라서 [허니팟](honeypot.md#where-it-sits-in-the-order)과
[스캐너 프로브](scanner-probes.md#hits-that-do-not-ban)는 IP 규칙, 저장된 규칙,
신뢰할 수 있는 크롤러보다 아래에 두세요.

방화벽을 느슨하게 만드는 경고(저장된 규칙이나 IP 규칙 위에서 허용할 수 있는 구성
요소나 앱 단계, 임시 차단이 켜진 상태에서 꺼진 저장된 규칙, 모든 단계가 꺼진 상태)는
`finding.problem.needs_confirmation()`으로 그 사실을 알려 줍니다. 직접 만든 관리자
페이지라면 PHP 패널처럼 저장하기 전에 비밀번호를 다시 요구해야 합니다.

## 실행 중 순서 변경 {#changing-the-order-at-run-time}

`ArrangePipeline`은 새 순서와 켜고 끈 상태를 저장합니다. 먼저 검사가 실행되어,
오류가 있는 순서는 `PipelineRefused`를 발생시키고(그 `findings`가 이유를 알려
줍니다) 아무것도 저장하지 않습니다. 그렇지 않으면 설정과 다른 부분만
[`UpdateSettings`](configuration.md#changing-a-setting)를 통해 기록되므로, 모든
서버가 다음 요청부터 그 값을 읽습니다.

```python
from shieldon.actions.arrange_pipeline import ArrangePipeline
from shieldon.actions.update_settings import UpdateSettings
from shieldon.pipeline.pipeline_refused import PipelineRefused

update = UpdateSettings(store, schema, {})
order = layout.ids()  # every stage id, once, in the new order
# Every stage to switch off: those off now, and the user agent rule.
disabled = [entry.id() for entry in layout.entries if not entry.enabled] + ["user_agent"]

try:
    layout, warnings = ArrangePipeline(update)(layout, order, disabled, temporary_bans=True)
except PipelineRefused as refused:
    print([finding.problem.value for finding in refused.findings])
```

`order`에는 모든 단계를 한 번씩 적고, `disabled`에는 변경 후 꺼져 있을 모든 단계를
적습니다. `disabled`에 없는 단계는 켜집니다.

`layout.reset()`은 저장된 값이 없는 레이아웃을 반환하고, `layout.to_settings()`는
직접 구성한 레이아웃에 대해 저장할 값과 지울 키를 반환합니다. 두 사람이 동시에
저장하면 각각 따로는 검사를 통과할 수 있습니다. 관리자 페이지에서 그런 상황이
가능하다면 변경 작업을 직접 잠금으로 보호하세요.

## 데이터로 만드는 구성 요소 {#components-built-from-data}

구성 요소는 코드가 아닌 데이터로 만드는 단계입니다. 이름, 용도, 1~20개의 조건,
요청이 조건을 모두 충족해야 하는지 하나만 충족하면 되는지, 그리고 허용, 거부,
챌린지 중 어떤 동작을 할지로 이루어집니다. `ComponentStage`는 이를 파이프라인의
자기 자리에서 `component:<id>`로 실행합니다. 조건은 경로(일치, 접두사, 패턴 일치),
메서드, 헤더(전송 여부, 일치, 포함), User-Agent(포함, 일치), 주소(IPv4 또는 IPv6
범위 포함)를 읽으며, 부정할 수 있습니다.

```python
import json

from shieldon.components.component import Component
from shieldon.components.condition import Condition
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.component_match import ComponentMatch
from shieldon.enums.condition_field import ConditionField
from shieldon.enums.condition_operator import ConditionOperator

admin = Component(
    1,
    "Admin area",
    "Challenges the admin area from outside the office.",
    ComponentMatch.ALL,
    ComponentAction.CHALLENGE,
    [
        Condition(ConditionField.PATH, ConditionOperator.PREFIX, "/admin"),
        Condition(ConditionField.IP, ConditionOperator.IN_RANGE, "203.0.113.0/24", negate=True),
    ],
)

# The same component, as stored: to_dict() and from_dict() are JSON-safe.
stored = json.dumps(admin.to_dict())
admin = Component.from_dict(json.loads(stored), id=1)

pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), ComponentStage(admin)]
)
```

`Component.from_dict()`는 모든 것을 확인하며, 손으로 수정한 행처럼 맞지 않는
데이터에 대해서는 `InvalidComponent`(`field`가 잘못된 항목을 알려 주는
`ValueError`)를 발생시킵니다. 레이아웃에 참여시키려면 각 구성 요소에
`PipelineEntry(component.describe(), StageSource.PANEL, False,
component=component)`를 지정하세요. 새 구성 요소는 꺼진 상태로 시작합니다. 구성
요소는 `ComponentRepository` 계약을 따르는 직접 만든 저장소에 보관하세요(최대
100개, `Component.MAX_COMPONENTS`).

### 경로 일치 방식 {#how-a-path-is-matched}

- 요청 경로는 두 가지 방식으로 읽히며, 둘 다 한 번 디코딩됩니다. 라우터가 일치시키는
  방식(`Visitor.router_path`: 끝의 `/`를 잘라낸 뒤 디코딩하므로 앞쪽의 `//`, `.`,
  `..`, 인코딩된 `/`가 남습니다)과, 이것들을 정리한 해석된 경로
  (`Visitor.normalized_path`)입니다. 따라서 `/%61dmin`과 `/admin/`은 어느 쪽으로
  읽어도 `/admin`이지만, `/x/../admin`, `//admin`, `/admin%2F`는 라우터에게는 다른
  라우트이고 해석하면 `/admin`입니다. 허용하려면 두 해석 모두 충족해야 하므로 안전한
  쪽으로 판단합니다. "접두사"는 빈 세그먼트를 경로 아래로 보지 않으므로
  `/webhooks//x`는 `/webhooks` 아래가 아닙니다.
- 거부하거나 챌린지하는 구성 요소는 두 해석 중 하나에서라도 조건이 성립하면
  일치하므로, `/x/../admin`은 `/admin`에 대한 거부에 여전히 차단됩니다. 허용하는
  구성 요소는 두 해석 모두에서 조건이 성립할 때만 일치하므로, `/x/../webhooks`나
  `/webhooks/../admin`이 `/webhooks`용으로 작성된 허용을 빌려 쓸 수 없습니다.
  부정된 경로 조건도 같은 규칙을 따릅니다.
- 조건의 경로는 해석된 형태(디코딩되고, `//`, `.`, `..`, 끝의 `/`가 없는 형태)로
  작성합니다.
- "일치"는 경로 전체를 비교합니다. "접두사"는 세그먼트 단위로 끊어 판단하므로
  `/webhooks`는 `/webhooks`와 `/webhooks/github`에는 일치하지만
  `/webhooksevil`에는 일치하지 않습니다. 패턴의 `*`는 `/`를 포함한 임의의 문자열을
  나타냅니다.
- 메서드 `GET`은 `HEAD`에도 일치합니다. 모든 프레임워크가 `HEAD`를 `GET`처럼
  응답하기 때문입니다.

정규 표현식은 없으므로 조건 때문에 처리가 느려질 수 없으며, 패턴에는 `*`를 최대
8개까지 쓸 수 있습니다. 구성 요소가 차단한 요청은 사유로 `custom_rule`을, 상세
정보로 구성 요소 이름을 받습니다. 구성 요소는 쿼리 문자열이나 본문을 읽을 수 없습니다
(`Visitor`에는 둘 다 없습니다). 조건으로 표현할 수 없는 것은
[직접 작성한 단계](extending.md#your-own-stage)로 처리하세요.

## 요청 시험하기 {#try-a-request}

`PipelineTrial`은 샘플 요청을 레이아웃에 통과시켜 어느 단계가 왜 판정하는지
알려 줍니다. 메모리에서 확인하는 단계(IP, User-Agent, 헤더 규칙, 허니팟, 스캐너
프로브, 구성 요소, 그리고 그렇다고 밝힌 직접 작성한 단계)만 실행됩니다. 저장된
규칙, 신뢰할 수 있는 크롤러, 역방향 DNS 규칙, 필터는 건너뛰므로, 시험은 아무것도
집계하거나 저장하거나 조회하지 않습니다.

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## 참고 {#see-also}

- [동작 방식](how-it-works.md): 단계와 판정 결과.
- [확장하기](extending.md): 레이아웃과 검사에 참여하는 직접 작성한 단계.
- [설정](configuration.md#run-time-settings): 레이아웃이 읽는 설정.
