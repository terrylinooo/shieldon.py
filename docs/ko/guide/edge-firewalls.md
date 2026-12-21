# 엣지 방화벽

[전체 문서](README.md)

누구를 차단할지는 Shieldon이 결정하고, 엣지 방화벽(Cloudflare, AWS WAF,
Google Cloud Armor, Azure WAF)은 해당 클라이언트가 서버에 도달하기 전에
차단(drop)할 수 있습니다. 이 페이지에서는 무엇이 푸시되고 무엇이 절대
푸시되지 않는지, 동기화 설정 방법, 각 공급자의 설정과 제한 사항, 그리고
엣지 뒤에서 클라이언트의 실제 IP 주소를 읽는 방법을 다룹니다.

- [푸시되는 항목](#what-is-pushed)
- [푸시되지 않는 항목](#what-is-never-pushed)
- [동기화 동작 방식](#how-the-sync-works)
- [설정하기](#setting-it-up)
- [공급자](#providers)
- [엣지 뒤의 실제 클라이언트 IP](#the-real-client-ip-behind-an-edge)

## 푸시되는 항목 {#what-is-pushed}

- **영구 차단과 수동 차단**: 모든 수동 차단(만료 기간 유무와 무관), 영구
  차단으로 격상된 임시 차단, 그리고 스테이지가 요청한 무기한 차단
  ([허니팟](honeypot.md), [스캐너 프로브](scanner-probes.md)가
  `ban_seconds=None`으로 요청한 차단). 만료 기간이 있는 스테이지 차단은
  푸시되지 않습니다. 엣지 목록을 빈번하게 교체하게 되고 수동 차단이
  상한선을 넘어 밀려날 수 있기 때문입니다.
- **임시 차단은 애플리케이션에 남습니다.** 방화벽이 해당 방문자에게
  챌린지를 제시하고 CAPTCHA를 풀면 차단이 해제되는데, 엣지에서 차단된
  클라이언트는 결코 그렇게 할 수 없기 때문입니다.
- **수동 차단이 최우선이며, 그다음 최신 순으로 상한선까지**(`max_entries`,
  기본값 1,000) 푸시되므로 자동 차단이 수동 차단의 자리를 밀어내지
  않습니다. 상한선을 넘은 오래된 차단은 방화벽에 남아 계속 거부됩니다.
  상한선은 공급자의 한도 이내로 유지하세요(각
  [공급자](#providers) 참고).

`DesiredBlocklist.pushes(rule)`로 확인할 수 있습니다. 저장된 규칙이
동기화로 푸시되는 규칙인지 알려 줍니다.

## 푸시되지 않는 항목 {#what-is-never-pushed}

다음 중 어느 것과도 주소가 하나라도 겹치는 항목은 절대 푸시되지 않습니다:

- 특수 목적 대역: 사설(private), 루프백(loopback), 링크-로컬(link-local),
  CGNAT, 문서용(documentation), 벤치마킹, 멀티캐스트 및 예약 대역;
- `never_block`: 서버 자체 주소, 로드 밸런서, 사무실 등 직접 지정한 주소와
  대역;
- `allowed`: `IpRule`이 사용하는 IP 허용 목록;
- `TrustedBotRule`이 검증한 크롤러(해당 규칙의 `is_verified`를
  `is_trusted_bot`으로 전달한 경우).

## 동기화 동작 방식 {#how-the-sync-works}

매 실행마다 공급자의 목록을 읽어 그곳에 있어야 할 차단 목록과 비교한 뒤
차이만 반영하며, 제거를 먼저 수행합니다. 따라서 해제되거나 만료된 차단은
목록에서 빠지고, 실행 실패·공급자 장애·수동 편집이 있었더라도 다음 실행
때 바로잡힙니다. Shieldon은 자신이 넣지 않은 항목을 모두 제거하므로,
**Shieldon 전용 목록을 따로 만들어** 하나의 WAF 규칙으로 차단하도록
구성하세요. 클라우드 SDK는 필요하지 않습니다. 모든 공급자와 표준
라이브러리의 HTTP 클라이언트로 통신하며, AWS 요청은 Signature Version 4로
서명하고 Google 서비스 계정 키는 내장 RSA 서명기로 처리합니다. 요청
경로에서는 이 작업이 전혀 실행되지 않으므로 엣지에 장애가 생겨도 사이트가
느려지지 않습니다.

## 설정하기 {#setting-it-up}

애플리케이션과 같은 규칙 저장소를 사용하여, 한 서버에서 cron으로(예: 5분마다)
동기화를 실행하세요:

```python
import os
import sys

from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient

http = UrllibEdgeHttp(UrllibClient(timeout=10))

sync = EdgeSync(
    DesiredBlocklist(
        rules,
        # Never pushed: your own servers and load balancers, and the list IpRule allows.
        EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config.IP_ALLOW),
        max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
    ),
    EdgeProviders.from_settings(
        http,
        {
            "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN"),
            "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID"),
            "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID"),
        },
    ),
)

# python shieldon_edge.py --dry-run shows the difference and changes nothing.
for result in sync.run(dry_run="--dry-run" in sys.argv).values():
    print(result.summary())
```

- `EdgeProviders.from_settings()`는 설정이 모두 갖춰진 공급자마다 공급자를
  하나씩 만들고, 설정이 비어 있거나 없는 공급자는 제외합니다. 설정은
  되어 있지만 형식이 잘못된 공급자는 제외되고 보고되며(문제가 된 키를
  담은 `InvalidEdgeSetting`이 `report` 콜러블 또는 `shieldon.edge`
  로거로 전달됨), 나머지 공급자는 계속 동기화됩니다. 각 공급자의 키는
  [공급자](#providers) 섹션에 나열되어 있습니다.
- `run()`은 공급자 때문에 예외를 일으키지 않습니다. 각 결과에는 무엇이
  바뀌었는지(`added`, `removed`, `held`, `excluded`, `over_cap`)와, 실패한
  경우 그 이유(`error`)가 자격 증명이 가려진 채로 담기며, `summary()`는 이를
  한 줄로 보여 줍니다.
- 목록 하나당 동기화는 한 번에 하나만 실행하세요. 두 서버가 동시에 실행할
  수 있다면 직접 잠금을 거세요.
- 다음 실행보다 빨리 엣지에 차단을 반영하려면 차단 직후에도 동기화를
  실행하세요. 스레드나 태스크 큐에서 실행하고, 요청 안에서는 절대 실행하지
  마세요.

### 각 실행 기록하기 {#keeping-each-run}

`SyncEdge`는 같은 `EdgeSync`를 실행하고 각 실행을
`EdgeStateRepository`(`SqlEdgeStateRepository`)에 보관하므로, 직접 만든
헬스 체크나 관리 페이지에 활용할 수 있습니다. 실행 후에는 `EdgeSynced`를
디스패치합니다:

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

dry run은 아무것도 변경하지 않으며 아무것도 기록하지 않습니다. 런타임
설정 `edge.drivers`, `edge.max_entries`, `edge.never_block`,
`edge.dry_run`, `edge.skip_trusted_bots`, `edge.providers.<provider>.<field>`
(아래 필드들이며 자격 증명은 봉인됨.
[구성](configuration.md#credentials) 참고)에 같은 선택 사항이 담기므로,
관리자가 이를 변경하도록 허용할 수도 있습니다.

## 공급자 {#providers}

공급자 이름은 `cloudflare`, `aws`, `google`, `azure`입니다. 각 섹션에서는
최소 권한 설정 방법, `EdgeProviders.from_settings()`가 읽는 설정, 그리고
`max_entries`를 넘지 말아야 할 한도를 설명합니다.

### Cloudflare {#cloudflare}

계정 수준의 **IP 목록** 하나를, 클라이언트를 차단해야 하는 각 영역(zone)의
**WAF 사용자 지정 규칙** 하나가 사용합니다.

1. 계정에서 IP 유형의 사용자 지정 목록을 만듭니다(Manage Account >
   Configurations > Lists). 예: `shieldon_bans`. 다른 용도로는 사용하지
   마세요. 동기화가 자신이 넣지 않은 항목을 모두 제거합니다.
2. 영역에 WAF 사용자 지정 규칙을 추가합니다. 표현식은
   `ip.src in $shieldon_bans`, 동작은 Block입니다
   ([표현식에서 목록 사용하기](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)).
3. 해당 계정에 대해 **Account Filter Lists Edit** 권한 하나만 가진 API
   토큰을 만듭니다.
4. `cloudflare_api_token`, `cloudflare_account_id`,
   `cloudflare_list_id`를 설정합니다(ID는 각각 16진수 32자이며, 목록 ID는
   대시보드에서 해당 목록의 URL에 있습니다).

한도([사용자 지정 목록](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)):

- IP 목록에는 /8~/32의 IPv4 주소와 대역, /12~/128의 IPv6 주소와 대역을
  넣을 수 있으며, 그보다 넓은 대역은 거부됩니다.
- 모든 사용자 지정 목록을 합친 항목 수: Free, Pro, Business는 10,000개,
  Enterprise는 500,000개이며, Free에서는 사용자 지정 목록을 하나만 만들 수
  있습니다. `max_entries`는 요금제 한도에서 다른 목록이 차지한 항목 수를
  뺀 값보다 작게 설정하세요.
- 12시간 동안 항목 변경은 최대 1,000,000건, 항목을 변경하는 API 요청은
  최대 30,000건입니다. 배치 하나가 요청 하나이며, 기본 배치 크기 1,000과
  5분마다 실행하는 구성이라면 두 한도 모두 한참 여유가 있습니다.

### AWS WAF {#aws-waf}

**IP 세트** 두 개(`IPV4` 하나, `IPV6` 하나. IP 세트 하나에는 한 가지 주소
버전만 담김)를 만들고, 각각을 웹 ACL의 Block 규칙 안에서 IP 세트 참조
구문으로 참조합니다. 공급자 하나가 두 세트를 모두 관리합니다. 세트를
하나만 지정하면 다른 버전의 차단은 미지원으로 제외됩니다.

1. 웹 ACL의 리전에 IP 세트를 비어 있는 상태로 만듭니다(CloudFront의 경우
   `us-east-1`에서 범위 `CLOUDFRONT`). 예: `shieldon-v4`(IPv4)와
   `shieldon-v6`(IPv6). 다른 용도로는 사용하지 마세요.
2. 웹 ACL에 규칙을 추가합니다. 각 세트에 대해 "IP set" 일치 조건, 동작은
   Block입니다(또는 두 세트를 OR 구문으로 묶은 규칙 하나).
3. 동기화용 IAM 자격 증명을 만들고 다음 정책만 부여합니다(두 ARN은 각 IP
   세트 페이지에 있습니다):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": ["wafv2:GetIPSet", "wafv2:UpdateIPSet"],
       "Resource": [
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v4/a1b2c3d4-...",
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v6/a1b2c3d4-..."
       ]
     }]
   }
   ```

   `aws_scope`가 `CLOUDFRONT`이면 세트가 글로벌이므로 ARN은
   `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...` 형태가
   됩니다.
4. `aws_access_key_id`, `aws_secret_access_key`, `aws_region`,
   `aws_ipv4_set_name`과 `aws_ipv4_set_id`, `aws_ipv6_set_name`과
   `aws_ipv6_set_id`, 그리고 `aws_scope`(기본값 `REGIONAL` 또는
   `CLOUDFRONT`)를 설정합니다. 임시 자격 증명을 쓴다면 `aws_session_token`도
   설정합니다. 임시 자격 증명은 만료되므로 동기화를 실행하는 쪽에서 이를
   갱신해야 합니다.

상용 리전과 GovCloud(`us-gov-*`) 리전을 지원합니다. 중국(`cn-*`) 리전과
격리(`*-iso*-*`) 리전은 `aws_region` 설정 오류로 거부됩니다. 주소는 CIDR
표기법(`192.0.2.44/32`)으로 전송됩니다.

한도([AWS WAF 할당량](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)):
IP 세트당 CIDR 표기 주소 10,000개(고정값이며, 공급자는 그보다 많이 쓰기를
거부하므로 `max_entries`를 버전별 10,000개 이내로 유지하세요), 계정 및
리전당 기본 IP 세트 100개, 계정 및 리전당 Update 작업 초당 1회와 Get 작업
초당 5회. 배치 크기 10,000이면 한 번의 실행이 이 한도 안에 넉넉히 들어갑니다.

### Google Cloud Armor {#google-cloud-armor}

Cloud Armor 보안 정책 규칙 하나에는 대역을 10개까지만 담을 수 있으므로,
차단은 하나의 deny 규칙이 참조하는 Network Security **주소 그룹**으로
들어갑니다. 그룹은 IPv4 또는 IPv6 중 하나이며 용량과 마찬가지로 생성 시
고정되므로, 공급자는 버전별로 하나씩 두 그룹을 관리합니다(어느 한쪽은
생략 가능). 주소 그룹은 **Cloud Armor Enterprise**가 필요하며 글로벌 백엔드
보안 정책에서만 동작합니다.

1. Network Security API(`networksecurity.googleapis.com`)를 활성화합니다.
2. 그룹을 만듭니다. 예:

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. 백엔드 보안 정책에 deny 규칙을 추가합니다. 표현식은
   `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)`입니다.
4. 서비스 계정과 그 JSON 키를 만들고, 프로젝트에서
   `networksecurity.addressGroups.get`,
   `networksecurity.addressGroups.update`,
   `networksecurity.operations.get`만 가진 사용자 지정 역할을 부여합니다.
   사전 정의된 Compute Network Admin 역할도 동작하지만 훨씬 많은 권한을
   부여합니다.
5. `google_credentials`(JSON 키 자체 또는 키가 담긴 파일의 경로이며, 이
   파일은 동기화만 읽을 수 있어야 함), `google_ipv4_group` 및/또는
   `google_ipv6_group`을 설정하고, 필요하면 `google_project_id`(기본값은
   키의 `project_id`)와 `google_location`(`global`)도 설정합니다.

한도([할당량](https://docs.cloud.google.com/armor/quotas)): 그룹에는 생성 시
지정한 용량까지, 최대 IPv4 대역 150,000개 또는 IPv6 대역 50,000개를 담을
수 있으며, 호출 한 번으로 최대 IPv4 대역 50,000개 또는 IPv6 대역
20,000개를 변경할 수 있습니다. `max_entries`는 그룹 용량 이내로
유지하세요. 이를 넘으면 Google이 변경을 거부하며 결과에 그 사실이
표시됩니다.

### Azure WAF {#azure-waf}

**Front Door** 또는 **Application Gateway** WAF 정책에서 `IPMatch` 조건을
가진 사용자 지정 규칙을 사용합니다. 공급자는 `azure_first_priority`부터
시작하는 우선순위(기본값 90~99)를 가진 `{prefix}1`, `{prefix}2`, ...
(기본값 `ShieldonBans1`, ...)라는 이름의 규칙을 소유하며, 정책의 다른 모든
규칙과 설정은 읽은 그대로 둡니다. 규칙 하나에는 최대 600개 대역만 담을 수
있으므로, 차단은 `azure_max_rules`(기본값 10)까지 필요한 만큼의 규칙에
나뉘어 들어갑니다.

1. Front Door 엔드포인트 또는 Application Gateway에 연결된 WAF 정책을
   만들거나 선택합니다. 우선순위 `azure_first_priority`부터
   `azure_first_priority + azure_max_rules - 1`까지는 비워 두세요. 다른
   규칙이 그중 하나를 차지하고 있으면 동기화가 실행을 거부합니다.
2. Entra ID에 앱을 등록하고 클라이언트 시크릿을 만든 다음, 해당 서비스
   주체에 정책에 대해서만 다음 권한을 가진 사용자 지정 역할을 부여합니다:
   - Front Door: `Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read`
     및 `/write`;
   - Application Gateway: `Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read`
     및 `/write`.
3. `azure_tenant_id`, `azure_client_id`, `azure_client_secret`,
   `azure_subscription_id`, `azure_resource_group`, `azure_policy_name`,
   `azure_policy_type`(기본값 `front_door` 또는
   `application_gateway`)을 설정하고, 필요하면 `azure_rule_prefix`,
   `azure_first_priority`, `azure_max_rules`, `azure_values_per_rule`,
   `azure_match_variable`, `azure_ipv6`(아래 참고)도 설정합니다.

규칙이 비교하는 주소:

- Front Door에는 Front Door에 연결한 주소인 `SocketAddr`와, 보통
  `X-Forwarded-For`에서 가져오는 원래 클라이언트 주소인 `RemoteAddr`가
  있는데, `X-Forwarded-For`는 클라이언트가 직접 쓸 수 있습니다. 공급자는
  기본적으로 차단된 클라이언트가 바꿀 수 없는 `SocketAddr`를 사용합니다.
  `azure_match_variable`은 Shieldon이 클라이언트 IP를 읽는 헤더와
  일치해야 합니다. `SocketAddr`를 쓴다면 `X-Azure-SocketIP`를 읽어야 하며
  (`VisitorFactory.for_edge(TrustedEdge.AZURE)`가 읽는 헤더),
  `X-Azure-ClientIP`는 절대 읽으면 안 됩니다. 그렇지 않으면 Shieldon은
  클라이언트가 쓴 주소를 차단하고 엣지 규칙은 다른 주소를 비교하게
  됩니다. `RemoteAddr`는 신뢰할 수 있는 프록시가 Front Door 앞에 있고
  Shieldon이 그 프록시가 전달하는 주소를 읽을 때만 설정하세요.
- Application Gateway 규칙은 연결 주소인 `RemoteAddr`를 비교하며, 그
  `IPMatch`는 IPv4만 받으므로 IPv6 차단은 미지원으로 제외됩니다.
- Front Door 문서에는 `IPMatch`가 IPv6를 받는지 나와 있지 않으므로,
  `azure_ipv6`를 설정하지 않으면 그곳에서도 IPv6 차단은 제외됩니다.
  쓰기가 거부되면 IPv4 차단까지 멈추므로, 설정하기 전에 먼저 정책에서
  시험해 보세요.

한도: 두 서비스 모두 정책당 사용자 지정 규칙 100개(직접 만든 규칙과
공유), 사용자 지정 규칙당 IP 대역 600개(Front Door), Application Gateway는
일치 조건당 540개(CRS 3.2 또는 DRS에서는 600개). `azure_values_per_rule`의
기본값은 Front Door에서 600, Application Gateway에서 540이며(최대 600),
Application Gateway의 우선순위는 1부터 100까지입니다. 공급자는
`azure_max_rules` x `azure_values_per_rule`개(기본값 6,000 또는 5,400)를
넘는 항목은 쓰기를 거부하므로, `max_entries`를 그 이내로 유지하세요.

## 엣지 뒤의 실제 클라이언트 IP {#the-real-client-ip-behind-an-edge}

엣지 뒤에서는 연결이 엣지로부터 오므로 모든 차단이 엣지의 주소에 걸리게
됩니다. `VisitorFactory.for_edge()`로 방문자를 만들어 미들웨어에
전달하세요. 그러면 Shieldon은 연결이 엣지의 공개 대역(또는 엣지와 서버
사이의 자체 로드 밸런서처럼 `proxies`에 나열한 주소)에서 들어왔을 때만
엣지의 헤더에서 클라이언트를 읽으며, `X-Forwarded-For`를 오른쪽부터
거슬러 올라갑니다. 엣지마다 보내는 헤더가 다르므로 한 번에 하나의 엣지만
사용할 수 있습니다.

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware

visitors = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=["10.0.0.0/8"])
app = AsgiMiddleware(app, guard, visitors)

# With ranges refreshed into a directory of your own (below):
visitors = VisitorFactory.for_edge(
    TrustedEdge.CLOUDFLARE, EdgeRanges.load(TrustedEdge.CLOUDFLARE, "/var/lib/myapp/edge-ranges")
)
```

| 엣지 | 헤더 | 신뢰하는 대역 |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | Cloudflare의 IP 대역 |
| `TrustedEdge.AWS` | `X-Forwarded-For` | CloudFront의 오리진 대면 서버(`CLOUDFRONT_ORIGIN_FACING`) |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`(로드 밸런서 자체 주소 제외) | `130.211.0.0/22`, `35.191.0.0/16`, `2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | `AzureFrontDoor.Backend` 서비스 태그 |

- Google 로드 밸런서는 `X-Forwarded-For`에 `client, load-balancer`를
  덧붙이므로, 팩토리는 Google 대역에서 온 홉마다 항목 하나를 건너뛰며,
  오직 그 경우에만 건너뜁니다.
- `X-Azure-SocketIP`는 Front Door의 `SocketAddr` 규칙이 비교하는
  주소이며, 클라이언트가 임의로 쓸 수 있는 `X-Azure-ClientIP`는 절대 읽지
  않습니다.
- AWS Application Load Balancer에는 공개된 대역이 없으므로 그 서브넷을
  `proxies`에 추가하세요. CloudFront와 ALB 뒤에 있다면 팩토리는 둘 다
  신뢰합니다.
- 대역은 공개 날짜와 함께 Shieldon에 포함되어 배포되며, 요청 중에 가져오는
  일은 없습니다. 더 최신 대역을 쓰려면 주간 작업에서 Cloudflare나 AWS의
  목록(`EdgeRanges.SOURCES`)을 가져와 `EdgeRanges.parse(edge, body)`로
  파싱하고 `EdgeRanges.write(edge, ranges, updated, source, directory)`로
  저장하세요. Azure의 서비스 태그 파일은 매주 위치가 바뀌므로 직접
  내려받아야 합니다(`EdgeRanges.AZURE_DOWNLOAD`).
  `EdgeRanges.load(edge, directory)`는 내장 데이터보다 그 파일을 우선
  사용합니다. Google은 대역을 문서 본문으로만 안내하므로, Google 대역은
  Shieldon 릴리스와 함께 바뀝니다.

```python
from datetime import UTC, datetime

from shieldon.http_client.message import HttpRequest

edge = TrustedEdge.CLOUDFLARE
response = UrllibClient(timeout=10).send(HttpRequest("GET", EdgeRanges.SOURCES[edge.value]))
ranges = EdgeRanges.parse(edge, response.body.decode())
EdgeRanges.write(
    edge, ranges, datetime.now(UTC).date().isoformat(), EdgeRanges.SOURCES[edge.value], "/var/lib/myapp/edge-ranges"
)
```

엣지의 헤더는 Shieldon 자체의 `Visitor`에만 적용됩니다. 앱의 나머지
부분을 위해 프레임워크의 프록시 처리(Werkzeug의 `ProxyFix`, Django의
`SECURE_PROXY_SSL_HEADER`, Uvicorn의 `--forwarded-allow-ips`)도 함께
구성하세요. 엣지와 앱 사이에 로드 밸런서가 있다면
[여러 서버에서 실행하기](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge)를
참고하세요.

## 함께 보기 {#see-also}

- [fail2ban](fail2ban.md): 엣지 없이 직접 접근하는 단일 서버에서
  차단하기.
- [차단, 허용 및 정리](actions.md): 푸시되는 차단.
