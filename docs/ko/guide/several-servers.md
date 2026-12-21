# 여러 서버에서 실행하기

[전체 문서](README.md)

Shieldon은 서버 한 대에서든, 로드 밸런서 뒤의 여러 앱 서버·VM·컨테이너에서든
똑같이 동작하며, 각 서버에서도 서버가 실행하는 만큼의 워커 프로세스와
스레드에서 동작합니다. 단, 아래의 상태를 서로 공유해야 합니다. 이
페이지에서는 어떤 상태가 어디에 저장되는지, 무엇을 공유해야 하는지, 공유하지
않으면 무엇이 깨지는지, 그리고 여러 서버에 걸쳐 스케줄 작업과 신뢰할 수 있는
프록시를 어떻게 운용하는지 설명합니다.

## 요약 {#in-short}

로드 밸런서 뒤에서는 모든 서버(그리고 한 서버의 모든 워커 프로세스)가 규칙,
로그, 설정을 위한 하나의 데이터베이스, 하나의 카운터 저장소, 그리고 같은
CAPTCHA 시크릿을 공유해야 합니다. 그렇지 않으면 각자 따로 집계하게 되어,
요청을 여러 서버에 분산하는 클라이언트가 한도에 걸리지 않고 빠져나갑니다.
스케줄 작업(정리, 엣지 동기화)은 한 서버에서만 실행하세요.

## 상태별 저장 위치 {#what-state-lives-where}

| 상태 | 저장 위치 | 공유 방법 |
|---|---|---|
| 규칙(차단, 허용, 임시 차단과 그 격상 시도) | 데이터베이스, `shieldon_rules`(`SqlRuleRepository`) | 데이터베이스 |
| 로그(기록하는 경우) | 데이터베이스, `shieldon_logs`(`SqlLogRepository`) | 데이터베이스 |
| 런타임 설정, 파이프라인 순서와 스위치 | 데이터베이스, `shieldon_settings`(`SqlSettingsRepository`) | 데이터베이스. 각 프로세스는 스테이지를 만들 때 이를 읽음 |
| 엣지 동기화 상태(마지막 실행, 보관 중인 항목) | 데이터베이스, `shieldon_edge_syncs`, `shieldon_edge_entries` | 데이터베이스 |
| 필터 카운터(frequency, cookie, referer, multi-session), 차단 전에 집계된 프로브, 세션 한도 풀, 사용된 CAPTCHA 토큰, 슬라이더의 실패 한도, 신뢰할 수 있는 크롤러의 조회 예산과 기억된 결과, 알림 스로틀 | 카운터 저장소(`SqlCounterStore` 또는 `CacheCounterStore`) | 카운터 저장소 |
| rDNS 규칙의 DNS 응답 | `CachedResolver`에 전달한 캐시 | 필요 없음. 서버별 캐시는 다시 조회할 뿐임 |
| 세션 ID(multi-session 및 session-limit 필터가 이를 기준으로 집계) | 방문자의 세션 쿠키. 직접 작성한 `session_id` 함수가 읽음 | 프레임워크의 세션 서명 키. 모든 서버에서 동일해야 함 |
| CAPTCHA 토큰 | 방문자의 폼. 드라이버의 `secret`으로 서명됨 | 모든 서버에서 같은 시크릿 |
| 슬라이더 배경의 축소 사본 | `cache_directory`, 각 서버의 로컬 디스크 | 필요 없음. 각 서버가 이미지를 한 번씩 디코딩함 |
| 허니팟 트랩 파일 | `TrapFile`에 전달한 파일. 앱과 함께 커밋됨 | 배포. 모든 서버가 같은 파일을 받음 |
| 엣지 대역(새로고침하는 경우) | `EdgeRanges.load()`에 전달한 디렉터리 | 모든 서버에서 새로고침하거나, 디렉터리를 공유 스토리지에 둠 |

이미지, 작업 증명(proof-of-work), 슬라이더 CAPTCHA는 세션에 아무것도
저장하지 않습니다. 토큰은 방문자의 IP에 대해 서명되고 카운터 저장소에 사용됨으로
표시되므로, 한 서버가 발급한 토큰은 모든 서버가 같은 `secret`과 같은 카운터
저장소를 사용할 때만 다른 서버에서 받아들여집니다. reCAPTCHA와 Turnstile은
공급자를 통해 검증됩니다.

CAPTCHA를 그리는 데는 챌린지 페이지마다 CPU가 소모됩니다. 이미지
CAPTCHA와 슬라이더는 순수 Python으로 PNG를 그리며 각각 몇 밀리초가
걸립니다. 작업 증명은 서버에는 비용이 들지 않고, 비용은 브라우저에서
발생합니다.

## 공유해야 하는 것 {#what-must-be-shared}

- 모든 서버가 **하나의 데이터베이스**를 사용합니다. 배포마다
  `SqlSchema(db).create()`를 한 번 실행하세요.
- **하나의 카운터 저장소**: 같은 데이터베이스의 `SqlCounterStore`(원자적),
  또는 Redis처럼 모든 서버가 접근할 수 있는 캐시의
  `CacheCounterStore`(읽은 뒤 쓰는 방식이므로 경쟁하는 요청이 카운트를
  잃을 수 있음). 프로세스 내 저장소(`InMemoryCounterStore`)는 워커 프로세스
  하나 안에서만 집계합니다. 워커가 4개라면 클라이언트는 한도의 4배를 얻게
  됩니다.
- 모든 서버에서 **같은 CAPTCHA 시크릿**, 그리고 세션 필터를 위한 같은 세션
  서명 키. 세션 필터는 세션에 담긴 내용이 아니라 방문자 쿠키의 세션 ID를
  기준으로 집계하므로, 공유 세션 백엔드나 고정 세션(sticky session)이 아니라
  공유 카운터 저장소와 하나의 서명 키가 필요합니다.

## 공유하지 않으면 깨지는 것 {#what-breaks-when-it-is-not}

- **프로세스별 또는 서버별 카운터 저장소.** 각자 따로 집계합니다. 요청을
  N개의 워커에 분산하는 공격자는 필터가 작동하기 전까지 한도의 N배를
  보낼 수 있고, 한쪽에서 이미 사용된 CAPTCHA 토큰이 다른 쪽에서 다시
  받아들여지며, 각자 신뢰할 수 있는 크롤러 조회 예산을 따로 소모합니다.
- **시작 시 한 번만 읽는 설정.** `UpdateSettings`로 저장한 변경 사항은
  변경한 프로세스에는 즉시(`SettingsUpdated`를 통해) 반영되고, 나머지
  프로세스에는 다음에 스테이지를 만들 때 반영됩니다.
  [재시작 없이 변경 사항 적용하기](configuration.md#applying-changes-without-a-restart)를
  참고하세요.
- **동시에 실행되는 두 개의 엣지 동기화.** 동기화는 결국 수렴하지만, 일부
  공급자는 동시 변경을 거부합니다(Cloudflare는 한 번에 하나의 일괄 작업만
  허용하며, AWS WAF와 Azure는 잠금 토큰을 확인함). 한 서버에서만 실행하거나
  직접 잠금을 걸어 감싸세요.
- **서버마다 다른 CAPTCHA 시크릿.** 한 서버에서 서명한 토큰이 다른
  서버에서 거부되어, 방문자에게 "the check failed"가 표시됩니다.

## 스케줄링 {#scheduling}

스케줄 작업은 cron, systemd 타이머 또는 태스크 큐의 스케줄러로 한 서버에서
실행하세요:

| 작업 | 실행 주기 |
|---|---|
| `PruneExpired(...)(log_days=30)` 및 `counters.prune()` | 매일. [정리](actions.md#the-clean-up) 참고. |
| 엣지 동기화(`EdgeSync.run()` 또는 `SyncEdge`) | 몇 분마다. [엣지 방화벽](edge-firewalls.md#setting-it-up) 참고. |
| 스로틀을 사용하는 경우 `alerts.flush()` | 스로틀 구간마다 최소 한 번. [알림](alerts.md#how-alerts-are-sent) 참고. |
| 엣지 대역 새로고침(`EdgeRanges.write()`) | 매주, 모든 서버에서 또는 공유 스토리지로. |

## 로드 밸런서와 엣지 뒤의 신뢰할 수 있는 프록시 {#trusted-proxies-behind-a-load-balancer-and-an-edge}

클라이언트 주소는 모든 홉을 거쳐도 유지되어야 합니다:

- **로드 밸런서만 있는 경우.** 그 주소나 서브넷을
  `VisitorFactory(trusted_proxies=[...])`에 나열하세요.
- **로드 밸런서 앞에 엣지(Cloudflare, CloudFront, Google, Azure Front
  Door)가 있는 경우.** `proxies`에 로드 밸런서의 서브넷을 넣어
  `VisitorFactory.for_edge(edge, proxies=[...])`를 사용하세요. 그러면
  Shieldon은 엣지의 대역과 로드 밸런서를 신뢰하고, `X-Forwarded-For`를
  오른쪽부터 거슬러 올라가며 둘 다 지나칩니다.
  [엣지 방화벽](edge-firewalls.md#the-real-client-ip-behind-an-edge)을
  참고하세요.
- 앱의 나머지 부분을 위해 프레임워크의 프록시 처리도 구성하고, 서버에는
  로드 밸런서를 통해서만 접근할 수 있도록 하세요. 그렇지 않으면
  클라이언트가 직접 연결해 헤더에 원하는 아무 주소나 지정할 수 있습니다.
- 서버, 로드 밸런서, NAT 게이트웨이의 주소를 IP 허용 목록과 엣지 동기화의
  `never_block`에 나열하여, 이 주소들이 차단되거나 엣지로 푸시되지 않도록
  하세요.

## 함께 보기 {#see-also}

- [설치](installation.md).
- [스토리지](storage.md).
