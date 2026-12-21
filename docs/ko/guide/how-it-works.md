# 동작 방식

[전체 문서](README.md)

이 페이지는 Shieldon이 요청을 어떻게 처리하는지 설명합니다. 사용하는 용어, 방어 계층,
모든 요청이 거치는 검사 파이프라인, 내릴 수 있는 판정, 판정을 내리는 규칙과 필터, 그리고
그에 따른 차단을 다룹니다. 여기서 링크된 각 페이지는 개별 요소를 자세히 설명합니다.

## 용어 {#terms}

| 용어 | 의미 |
|---|---|
| 단계(Stage) | 검사 파이프라인의 한 단계: 규칙 또는 필터. |
| 규칙(Rule) | 요청의 형태(주소, 사용자 에이전트, 헤더, 경로)를 보고 결정하는 단계. |
| 필터(Filter) | 시간에 따른 클라이언트의 행동(카운트)을 보고 결정하는 단계. |
| 구성 요소(Component) | 코드가 아닌 데이터(조건과 액션)로 만든 단계. [규칙 구성 요소](rule-components.md)를 참고하세요. |
| 판정(Verdict) | 단계가 내리는 결정: allow, deny, challenge 또는 queue. |
| 차단됨(Blocked) | allow 외의 판정을 받은 요청. |
| 신뢰할 수 있는 크롤러(Trusted crawler) | DNS로 검증된 검색 엔진 크롤러(Google, Bing 등). |
| 임시 차단(Temporary ban) | 단계(보통 필터)가 방문자에게 챌린지를 표시할 때 시작되는 차단. 일정 시간이 지나거나 방문자가 CAPTCHA를 풀면 해제됩니다. |
| 영구 차단(Permanent ban) | 자동으로 끝나지 않고 CAPTCHA로도 해제할 수 없는 차단. 단계적 차단(escalation)으로 인한 차단, 만료 기한 없는 수동 차단, 만료 기한 없이 단계가 요청한 차단이 해당합니다. 이러한 차단과 만료 기한이 있는 수동 차단은 [엣지 방화벽](edge-firewalls.md)으로 푸시할 수 있습니다. |
| 수동 차단(Manual ban) | 코드에서 `BanIp`로 생성한 차단으로, 만료 기한이 있을 수도 있고 없을 수도 있습니다. CAPTCHA로 해제할 수 없습니다. |
| 단계 요청 차단(Stage-requested ban) | 허니팟처럼 단계가 거부할 때 요청하는 차단. 기본적으로 하루 동안 유지되거나 만료 기한 없이 설정됩니다. |

## 계층 {#layers}

![Shieldon의 계층: 요청은 차단된 클라이언트를 드롭하는 엣지 차단 목록(Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF)을 거친 뒤, fail2ban을 실행하는 선택적 서버 계층을 지나, Python 앱의 ASGI 또는 WSGI 미들웨어와 검사 파이프라인으로 들어가 allow, deny 403, challenge CAPTCHA 또는 queue 503을 반환합니다. 만료되는 차단은 앱에 머무르는 반면 영구 차단(기본적으로 비활성화된 단계적 차단)과 수동 차단은 엣지로 푸시되며 fail2ban용 로그에 기록할 수 있습니다.](../../images/layers.svg)

Shieldon은 계층별로 방어합니다. 바깥쪽에서 안쪽으로 요청이 만나는 계층은 다음과 같습니다.

- **엣지.** 서버 앞에 위치한 Cloudflare, AWS WAF, Google Cloud Armor 또는 Azure WAF입니다.
  영구 차단을 이곳으로 푸시할 수 있으므로 차단된 클라이언트는 서버 비용을 쓰기 전에
  드롭됩니다. 엣지 뒤에서 Shieldon은 엣지의 헤더로부터 클라이언트의 실제 주소를 읽습니다.
  [엣지 방화벽](edge-firewalls.md)을 참고하세요.
- **서버**(선택 사항). 엣지와 앱 사이에 위치한 fail2ban입니다. Shieldon은 서버 자체의
  방화벽을 직접 변경하지 않지만, 직접 작성한 몇 줄의 코드로 각 영구 차단을 fail2ban이 읽는
  로그에 기록하여 Python이 실행되기 전에 서버 방화벽이 클라이언트를 드롭하게 할 수 있습니다.
  이는 방문자가 직접 도달하는 단일 서버에 적합합니다. 엣지 뒤에서는 서버에 엣지의 주소만
  보입니다. [fail2ban](fail2ban.md)을 참고하세요.
- **애플리케이션.** 미들웨어는 여러분의 코드 앞에서 실행됩니다. 규칙은 요청의 형태를 보고
  결정하고, 필터는 클라이언트의 행동을 보고 결정합니다. 의심스러운 클라이언트는 CAPTCHA와
  임시 차단을 받으며, 계속 시도를 이어가면 영구 차단될 수 있습니다.

## 검사 파이프라인 {#the-inspection-pipeline}

![검사 파이프라인을 통과하는 요청 흐름: 단계들은 순서대로 실행되며 IP 규칙과 저장된 규칙이 먼저, 그다음 신뢰할 수 있는 크롤러, 허니팟, 스캐너 프로브 및 기타 규칙, 마지막으로 필터가 실행됩니다. 판정을 반환하는 첫 번째 단계가 결과를 결정합니다. allow는 앱으로 통과시키고, deny는 403을 응답하며, challenge는 CAPTCHA를 표시하고 임시 차단을 시작하고, queue는 503을 응답합니다. 어떤 단계도 결정하지 않은 요청은 허용됩니다.](../../images/pipeline.svg)

각 요청은 WSGI environ 또는 ASGI scope로부터 `VisitorFactory`가 만든 하나의
`Visitor`(IP, 사용자 에이전트, 헤더, 세션, 메서드, 경로)가 됩니다. `Firewall`은 이를
`InspectionPipeline`, 즉 나열한 단계들을 순서대로 통과시킵니다. 판정을 반환하는 첫 번째
단계가 결과를 결정하며, 모든 단계를 통과한 방문자는 허용됩니다.

Shieldon 자체 단계가 의미 있게 동작하는 순서(`BuiltinStages.CLASSES`)이자 PHP 패키지의
기본 순서는 다음과 같습니다.

| 단계 | PHP 패키지 기본값에서 활성화 여부 | 결정 기준 |
|---|---|---|
| `IpRule` | 예 | IP 허용 및 거부 목록. |
| `RuleListRule` | 예 | 데이터베이스에 저장된 허용 및 차단 목록. |
| `TrustedBotRule` | 예 | 신뢰할 수 있는 크롤러: DNS로 검증된 검색 엔진. |
| `HoneypotRule` | 예(트랩 파일이 있을 때까지 아무것도 하지 않음) | [미끼 URL](honeypot.md)에 대한 요청. |
| `ProbeRule` | 예 | [취약점 스캐너](scanner-probes.md)가 시도하는 경로. |
| `UserAgentRule` | 예 | 사용자 에이전트. |
| `HeaderRule` | 예(목록은 비어 있는 상태로 시작) | 요청의 헤더. |
| `RdnsRule` | 아니오 | 클라이언트의 역방향 DNS 이름. |
| `FrequencyFilter` | 예 | 클라이언트가 보낸 요청 수. |
| `CookieFilter` | 아니오 | 클라이언트가 [JavaScript 쿠키](javascript-cookie.md) 스크립트를 실행했는지 여부. |
| `RefererFilter` | 아니오 | `Referer`가 없는 요청. |
| `MultiSessionFilter` | 아니오 | 클라이언트당 세션 수. |
| `SessionLimitFilter` | 아니오 | 동시에 접속 중인 방문자 수. |

Python에서 파이프라인은 나열한 단계만 정확히 포함합니다. 규칙은 필터 앞에 두세요. 허용된
IP나 신뢰할 수 있는 크롤러는 해당 규칙 이후의 모든 단계를 건너뜁니다. `OrderJudge`는 순서를
검사하고 발견한 실수를 알려 줍니다. [규칙 구성 요소](rule-components.md#the-order-check)를
참고하세요. 어떤 단계도 판정하지 않은 요청은 허용을 의미하는 `Verdict.undecided_allow()`를
받습니다. 판정은 `verdict.is_allowed()`로 확인하고, 절대 `Verdict.allow()`와 비교하지
마세요.

## 판정 {#verdicts}

| 판정 | 방문자가 미들웨어로부터 받는 응답 |
|---|---|
| allow | 애플리케이션 응답. |
| deny | 403 페이지. |
| challenge | [CAPTCHA](captcha.md)가 포함된 403 페이지. 이를 풀면 방문자의 임시 차단이 해제되고 카운트가 초기화되며 요청했던 페이지로 돌아갑니다. |
| queue | 사이트가 혼잡하다는 503 페이지(동시 접속자 제한). |

차단이 끝나는 시점이 있을 때는 403 페이지에도 `Retry-After`가 의도적으로 함께 전송됩니다.
임시 차단은 종료 시점이 있으며, 클라이언트가 "나중에 다시 오세요"를 판단하기 위해 이미 읽는
헤더이기 때문입니다. 방금 필터에 걸린 방문자의 경우 이 값은 필터 윈도우가 아니라 임시 차단
기간입니다.

`DefaultPages(show_reason=True)`를 전달하지 않는 한 내부 사유 코드(`minutely_limit` 등)는
절대 표시되지 않습니다. 지원 업무에는 유용하지만 스크래퍼에게 어떤 제한에 걸렸는지 알려 줄
수 있기 때문입니다. [설정](configuration.md#the-pages-visitors-see)을 참고하세요.

## 규칙 {#rules}

**규칙**은 요청의 형태를 보고 결정합니다.

- `IpRule`: IPv4 및 IPv6 주소와 CIDR 대역. 허용 목록이 우선하며, `deny_all=True`는
  허용되지 않은 모든 대상을 거부합니다.
- `RuleListRule`: 데이터베이스에 저장된 허용 및 차단 목록(수동 허용 및 차단, 임시 차단,
  단계가 요청한 차단). `Escalation`을 전달하면 임시 차단을 영구 차단으로 전환합니다(아래 참고).
- `TrustedBotRule`: Google, Bing, Yahoo, Yandex, Facebook, Twitter 및 직접 추가한 크롤러를
  역방향 및 정방향 DNS로 검증합니다. 신뢰할 수 있는 크롤러는 허용되고, 해당 사용자 에이전트를
  사칭하는 클라이언트는 거부됩니다. 각 결과는 주소별로 기억되며, 새 주소는 클라이언트별 및
  전체 조회 예산 내에서 검증되므로 가짜 크롤러가 몰려와도 모든 워커가 DNS 조회에 묶이지
  않습니다.
- `HoneypotRule`: 미끼 URL을 요청하는 클라이언트를 차단합니다.
  [허니팟](honeypot.md)을 참고하세요.
- `ProbeRule`: `/.env`나 `/wp-login.php`처럼 취약점 스캐너가 시도하는 경로를 거부하고
  계속 시도하는 클라이언트를 차단합니다. [스캐너 프로브](scanner-probes.md)를 참고하세요.
- `UserAgentRule`: 거부할 사용자 에이전트의 일부 문자열, 그리고 선택적으로 빈 사용자 에이전트.
- `HeaderRule`: 거부할 헤더 값, 그리고 모든 브라우저가 보내므로 요청에 반드시 있어야 하는
  헤더.
- `RdnsRule`: 나열한 도메인 아래의 호스트 이름을 거부하고, 선택적으로 호스트 이름이 없거나
  호스트 이름이 다시 원래 주소로 해석되지 않는 클라이언트도 거부합니다. 조회 예산 없이 매
  요청마다 DNS를 조회하므로(`CachedResolver`를 전달하면 주소별로 캐시됨) CDN이나 프록시의
  속도 제한처럼 이를 제한해 주는 장치 뒤에서만 사용하세요.

각 규칙의 옵션은 [설정](configuration.md#the-stages)에 정리되어 있습니다.

## 필터 {#filters}

**필터**는 각 클라이언트의 행동을 세고, 제한을 넘은 클라이언트에게 챌린지를 표시합니다.

- `FrequencyFilter`: 초, 분, 시간, 일 단위 요청 수(기본값인 `None`은 해당 제한을
  끕니다).
- `CookieFilter`: JavaScript가 설정하는 쿠키. [JavaScript 쿠키](javascript-cookie.md)를
  참고하세요.
- `RefererFilter`: `Referer`가 없는 요청.
- `MultiSessionFilter`: 클라이언트당 서로 다른 세션 수. 미들웨어에 `session_id` 함수를
  전달하세요. [미들웨어와 프레임워크](middleware.md#sessions)를 참고하세요.
- `SessionLimitFilter`: 동시에 접속 중인 방문자 수. 제한을 넘은 방문자는 챌린지 대신
  대기열에 들어갑니다(503). 방문자는 세션 단위로 집계되므로, 세션 쿠키를 버리는 봇은 요청마다
  새 자리를 차지합니다. 빈도 필터를 앞에 두세요.

클라이언트는 IPv4 주소 또는 IPv6 네트워크(기본값은 `/64`, `ipv6_prefix`)입니다. 카운트는
모든 워커가 공유해야 하는 카운터 스토어에 저장됩니다. `SqlCounterStore` 또는 직접 준비한
캐시 위의 `CacheCounterStore`를 사용하세요. [저장소](storage.md#counter-stores)를
참고하세요.

## 차단 {#bans}

- **임시 차단.** `Firewall`에 `TemporaryBans`를 전달하면, 단계(보통 필터)가 챌린지를 표시한
  방문자는 `seconds`(1시간) 동안 차단되며, CAPTCHA를 풀거나 차단이 끝날 때까지 매 요청마다
  CAPTCHA를 보게 됩니다. 이를 전달하지 않으면 챌린지는 걸린 윈도우가 지속되는 동안만
  유지됩니다.
- **단계적 차단**(`RuleListRule`에 `Escalation`을 전달하지 않으면 비활성화). 차단된 방문자가
  빠른 간격으로 계속 요청을 보내면 영구 차단됩니다. 각 요청이 직전 요청 후 최대
  `within`(5)초 이내에 이어져 `attempts`(10)회에 도달하면 해당하며, `reset_after`(1,800)초보다
  긴 공백이 있으면 카운트가 처음부터 다시 시작됩니다. 차단된 방문자의 요청마다 데이터베이스
  쓰기가 한 번씩 발생합니다. 신중하게 사용하세요. 영구 차단은 절대 만료되지 않으며, 사람도
  여기에 걸립니다(챌린지 페이지를 새로 고치는 사람, 한 화면에서 여러 요청을 보내는 싱글
  페이지 앱, 하나의 공유 IP 뒤에 있는 많은 사용자, 링크를 여러 번 가져가는 소셜 미디어
  크롤러). CAPTCHA 답변 제출은 집계되지 않습니다. 미들웨어는 챌린지 폼을 검사하지 않고
  받아들입니다.
- **수동 차단**은 `BanIp`로 생성하고 `UnbanIp`로 해제합니다.
  [차단, 허용 및 정리](actions.md)를 참고하세요. CAPTCHA로는 해제할 수 없습니다.
- **단계가 요청하는 차단.** [허니팟](honeypot.md)과 [스캐너 프로브](scanner-probes.md)는
  `Firewall`에 전달한 `RequestedBans`를 통해 클라이언트를 직접 차단하며, 기본 기간은
  하루입니다. [직접 만든 단계](extending.md#asking-for-a-ban)도 마찬가지로 차단을 요청할 수
  있습니다.

```python
from shieldon.rules.escalation import Escalation
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock, Escalation(attempts=10, within=5, reset_after=1800)),
        # ...
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

차단은 `RuleListRule`이 읽습니다. 파이프라인에 이 규칙이 없으면 임시 차단은 저장되기는
하지만 아무것도 이를 처리하지 않으므로, `TemporaryBans`도 함께 빼 두세요. 영구 차단은
[엣지 방화벽](edge-firewalls.md)과 [fail2ban](fail2ban.md)으로 푸시할 수 있습니다.

## 함께 보기 {#see-also}

- [규칙 구성 요소](rule-components.md): 단계의 순서를 정하고, 켜고 끄며, 데이터로 직접
  만드는 방법.
- [설정](configuration.md): 규칙, 필터, 차단의 모든 옵션.
- [알려진 제한 사항](known-limitations.md).
