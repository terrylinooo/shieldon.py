# 허니팟

[전체 문서](README.md)

스캐너는 사이트의 스크립트에서 API 엔드포인트를 추출해 요청해 봅니다. 허니팟은
스캐너가 찾아낼 미끼를 제공합니다. 결제, 주문, 계정 엔드포인트처럼 보이지만 실제
사람은 절대 요청하지 않는 미끼 URL을 빌드된 JavaScript 안에 숨겨 둡니다. 이
페이지에서는 미끼 URL이 요청되었을 때 일어나는 일, 차단 없이 거부만 되는 요청,
트랩을 설정하는 방법, 그리고 트랩을 계속 제대로 동작하게 유지하는 방법을 다룹니다.

![허니팟: TrapGenerator가 미끼 경로를 shieldon-honeypot.json에 쓰고, 프런트엔드 빌드가 이를 빌드된 JavaScript에 넣습니다. 미끼를 요청한 스캐너는 미들웨어에 도달해 거부되고 차단되는 반면, 크로스 사이트 브라우저 요청은 기본적으로 거부되지만 차단되지는 않습니다.](../../images/honeypot.svg)

## 트랩의 동작 {#what-a-trap-does}

어떤 메서드로든 트랩에 요청이 들어오면 거부되고, 해당 주소는 `ban_seconds`(하루.
`None`이면 영구 차단이며 [엣지 방화벽](edge-firewalls.md)으로도 푸시됩니다.
만료되는 차단은 앱 안에 머무릅니다) 동안 차단됩니다. 이 요청은 `honeypot` 사유를
받으며 `honeypot_ban`으로 [알림](alerts.md)이 전송됩니다. 이 단계는 차단을
요청하기만 합니다. 차단을 저장하려면 `Firewall`에 `RequestedBans`를 지정하세요.

## 차단되지 않는 요청 {#hits-that-do-not-ban}

일부 요청은 차단 없이 거부만 됩니다. 누구도 허니팟을 사이트 방문자에게 악용할 수
없도록 하기 위해서입니다.

- 사이트 자체 스크립트의 fetch가 아닌 브라우저 요청: `Sec-Fetch-Site`가
  `same-origin`(또는 `none`), `Sec-Fetch-Dest`가 `empty`, `Sec-Fetch-Mode`가
  `cors`(또는 `same-origin`)이면서 `Sec-Purpose`가 없는 요청만 차단됩니다. 다른
  사이트에서 트랩을 가리키는 `<img>`, 트랩으로 이어지는 링크, 사용자가 게시한 HTML
  안의 `<a ping>`이나 `<link rel=prefetch>`로는 아무도 차단되지 않습니다. 이러한
  헤더가 전혀 없는 요청(스캐너, 스크립트, 명령줄 클라이언트)은 `Sec-Purpose`
  (프리페치 또는 프리렌더)를 보내지 않는 한 차단됩니다.

  이 헤더들은 클라이언트가 스스로 밝히는 값입니다. 모든 요청에
  `Sec-Fetch-Site: cross-site`를 보내는 스캐너는 차단을 피합니다. 트랩에 대한 각
  요청은 여전히 거부되지만, 그 주소가 사이트의 나머지 부분에서 차단되지는 않습니다.
  그래도 차단하려면 `ban_cross_site=True`를 넘기세요. 그러면 `Sec-Fetch-Site:
  cross-site`나 `same-site`를 밝힌 요청은 다른 헤더가 무엇이든 차단됩니다. 그
  대가는 기본값이 막아 주는 공격입니다. 방문자가 여는 어떤 페이지든 `<img>`에
  트랩을 넣어 방문자를 차단당하게 만들 수 있습니다. 트랩은 스크립트 안에 숨겨져
  있으므로, 그런 페이지가 트랩을 찾으려면 번들을 읽어야 합니다.
  [다른 사이트 대상 요청 차단](cross-site-bans.md)을 참고하세요.
- 내부 주소(루프백, 사설, CGNAT). `VisitorFactory`가 신뢰하지 않는 프록시 뒤에서는
  모든 클라이언트가 프록시로 보이므로, 이를 차단하면 모두가 차단됩니다. 먼저
  프록시를 신뢰하도록 설정하세요.
  [설치](installation.md#behind-a-cdn-or-a-load-balancer)를 참고하세요.

## 설정 방법 {#setting-it-up}

1. 트랩 파일을 한 번 만들어 앱과 함께 커밋합니다.

   ```python
   from shieldon.honeypot.trap_file import TrapFile
   from shieldon.honeypot.trap_generator import TrapGenerator

   traps = TrapFile("/srv/myapp/shieldon-honeypot.json")
   # 12 traps around the default keywords (payment, order, paypal, invoice, ...),
   # leaving out any path your app already serves.
   traps.write(TrapGenerator().generate(12, allowed=lambda path: not path.startswith("/api/")))
   # Or your own keywords:
   traps.write(TrapGenerator().generate(20, ["paypal", "invoice"]))
   ```

   이렇게 하면 `/api/v2/payments/paypal/capture/8f3a1c`나
   `/billing/invoices/2210984/pdf` 같은 경로가 각각의 이름
   (`paymentsPaypalCapture`)과 함께 기록됩니다. `allowed`는 경로를 사용해도 되는지
   판단합니다. 앱이 실제로 서비스하는 경로를 거부하면 생성기가 다른 경로를 만듭니다.

2. 스캐너는 살펴보지만 어떤 페이지도 호출하지 않는 곳, 즉 빌드된 JavaScript에
   경로를 넣습니다. 파일은 일반 JSON이므로, 빌드 과정에서 읽어 엔드포인트 맵처럼
   번들이 임포트하는 모듈로 작성하세요.

   ```python
   import json
   from pathlib import Path

   trap_set = traps.load()  # None when the file is missing or unusable
   endpoints = {trap.name: trap.path for trap in trap_set.traps}
   Path("/srv/myapp/assets/endpoints.js").write_text(
       "export const endpoints = " + json.dumps(endpoints, indent=2) + ";\n"
   )
   ```

   페이지가 불러오는 스크립트에서 이 모듈을 임포트하고(번들러가 제거하지 않도록
   참조도 하세요), 스크립트를 읽는 스캐너라면 엔드포인트로 여길 문자열로 두세요.
   이 코드는 절대 호출되지 않으며 아무것도 요청하지 않습니다.

3. 파이프라인에서 `HoneypotRule`을 IP 규칙과 저장된 규칙 아래에 두고,
   `Firewall`에 `RequestedBans`를 지정합니다.

   ```python
   from shieldon.inspection.rules.honeypot_rule import HoneypotRule
   from shieldon.rules.requested_bans import RequestedBans

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           # None bans for good. No crawler is spared: pass crawlers
           # (TrustedBot.defaults()) only with a TrustedBotRule above that denies impostors.
           HoneypotRule(traps, ban_seconds=86400),
           # ...
       ]
   )

   firewall = Firewall(
       pipeline,
       temporary_bans=TemporaryBans(rules, clock, seconds=3600),
       requested_bans=RequestedBans(rules, clock),
   )
   ```

4. 트랩 파일과 함께 배포합니다. 미들웨어가 모든 요청을 보므로 라우트 구성과 관계없이
   트랩 요청이 이 단계에 도달하며, 라우트는 필요하지 않습니다.
   [여러 서버](several-servers.md) 환경에서는 코드와 마찬가지로 매 배포마다 이
   파일을 함께 배포합니다.

## 트랩 관리 {#managing-the-traps}

프로세스당 `TrapFile` 하나를 유지하세요. 파일을 한 번 읽은 뒤 파일이 바뀌지 않는
동안에는 읽은 내용을 그대로 사용하므로, 요청마다 `stat()` 한 번의 비용만 듭니다.
`traps.problem()`은 파일을 사용할 수 없는 이유(없음, 읽을 수 없음, 올바른 트랩
세트가 아님)를 알려 줍니다. `traps.load()`는 예외를 발생시키지 않으며, 트랩이
없으면 이 단계는 모든 요청을 통과시킵니다.

트랩을 교체하려면 새 파일을 쓰고 프런트엔드를 다시 빌드한 뒤 둘을 함께 배포하세요.
이 단계는 다음 요청에서 새 파일을 읽습니다. 요청은 대소문자와 메서드에 관계없이,
쿼리 문자열과 끝의 `/`를 제거한 상태로 트랩과 비교됩니다.

## 순서상의 위치 {#where-it-sits-in-the-order}

`HoneypotRule`은 IP 규칙, 저장된 규칙, 신뢰할 수 있는 크롤러 아래에 두세요
(그렇지 않으면 [순서 검사](rule-components.md#the-order-check)가 경고합니다).
이렇게 해야 허용된 주소와, 스크립트를 렌더링하고 발견한 URL을 따라갈 수 있는
신뢰할 수 있는 크롤러가 이 단계를 건너뜁니다.

크롤러의 User-Agent(넘겨준 `crawlers` 중 하나)를 내세우지만 신뢰할 수 있는 크롤러
단계가 검증하지 못한(조회 예산을 소진했거나 DNS가 실패한) 클라이언트는 최대 10분
동안만 차단됩니다. 그 단계가 위에 없으면 아무도 그 주장을 확인하지 않으므로,
`crawlers`를 비워 두면 다른 클라이언트와 똑같이 차단됩니다. 이미 임시 차단을 받은
방문자는 다른 페이지와 마찬가지로 트랩에서도 챌린지 페이지를 보게 됩니다. 차단
조치는 임시 차단 이후에 적용되기 때문입니다. 자체 모니터링 도구와 보안 스캐너를
사이트에 실행하기 전에 먼저 허용하세요.

## 참고 {#see-also}

- [스캐너 프로브](scanner-probes.md): 어떤 방문자도 요청하지 않는 URL에 대해
  차단하는 또 하나의 단계.
- [다른 사이트 대상 요청 차단](cross-site-bans.md).
