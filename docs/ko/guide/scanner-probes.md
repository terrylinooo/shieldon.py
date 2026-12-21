# 스캐너 프로브

[전체 문서](README.md)

취약점 스캐너는 모든 사이트에서 같은 경로를 시도합니다. `/.env`,
`/.git/config`, `/wp-login.php`, `/phpmyadmin/`, `/backup.sql`,
`/vendor/phpunit/.../eval-stdin.php`, 웹 셸 이름 같은 것들입니다. `ProbeRule`
단계는 이러한 요청을 거부하고 계속 시도하는 클라이언트를 차단합니다. 이
페이지에서는 차단 방식, 경로 카탈로그, 그룹을 선택하고 패턴을 작성하는 방법, 그리고
앱 자체 라우트가 항상 우선하는 이유를 다룹니다.

## 동작 방식 {#what-it-does}

`ProbeRule`은 프로브 경로에 대한 요청을 메서드와 관계없이 `scan_probe` 사유로
거부하고, 클라이언트가 `ban_window`초 안에 그런 요청을 `ban_after`번 보내면
(기본값은 10분 안에 3번) `ban_seconds`(하루. `None`이면 영구 차단이며
[에지 방화벽](edge-firewalls.md)으로도 푸시됩니다) 동안 차단합니다. 어느 쪽이든
각 프로브 요청은 거부됩니다. 횟수 기준은 오래된 링크를 한 번 따라간 사람을 봐주기
위한 것일 뿐이며, 스캐너는 수십 번을 시도합니다.

- 횟수는 `RequestedBans`에 지정한 카운터 저장소에 보관되므로, 저장소를 공유하면
  서버 간에도 공유됩니다. 카운터 저장소가 없으면 `RequestedBans`는 첫 프로브에서
  차단합니다.
- 현재 구간과 직전 구간을 합산하므로, 구간 경계에 맞춰 프로브 속도를 조절하는
  스캐너도 계속 집계됩니다.
- IPv6 클라이언트는 빈도 필터와 마찬가지로 네트워크 단위(`ipv6_prefix`, 기본값
  /64)로 집계합니다. 집계에 걸린 주소는 각각 차단됩니다.
- 차단은 `probe_ban`으로 [알림](alerts.md)이 전송됩니다. 프로브는 모든 공개
  사이트의 배경 소음과 같으므로, 공개 사이트에서는 알림의 `kinds`에서 제외하세요.

미들웨어가 모든 요청을 보므로, 라우트 구성과 관계없이 모든 프로브가 이 단계에
도달합니다.

![스캐너 프로브가 방화벽을 만나는 과정: 미들웨어는 라우터보다 먼저 모든 요청을 보고, 스캐너 프로브 단계는 경로를 카탈로그와 비교해 앱이 서비스하는 경로(AppRoutes)는 통과시키고, 나머지는 scan_probe로 기록되는 403으로 거부하며, 10분 안에 세 번째 프로브가 오면 해당 주소를 하루 동안 차단합니다.](../../images/probes.svg)

## 카탈로그 {#the-catalogue}

경로는 그룹으로 나뉘어 `shieldon.probes.default_catalogue.DefaultCatalogue`에
보관되며, 패키지와 함께 업데이트됩니다.

| 그룹 | 예시 |
|---|---|
| `dotfiles` | 모든 깊이의 `.env`, `.env.*`, `.git/`, `.svn/`, `.aws/`, `.ssh/`, `.htpasswd`, `.DS_Store`, `.idea/` |
| `wordpress` | `wp-login.php`, `xmlrpc.php`, `wp-config*`, `wp-admin/`, `wp-includes/`, `wp-content/plugins/`(`wp-content/uploads`는 제외) |
| `db_admin` | 모든 깊이의 `phpmyadmin*/`, `adminer*.php`, 루트부터의 `/pma/`, `/adminer/` |
| `server_info` | `phpinfo.php`, `info.php`, `server-status` |
| `cms` | Drupal, Joomla, Magento, TYPO3 및 기타 CMS 경로 |
| `frameworks` | `_ignition/`, `telescope/`, `horizon/`, `_debugbar/`, `vendor/phpunit/`, 루트부터의 `/actuator/` |
| `config_files` | `config.json`, `config.php.bak`, `web.config`, `docker-compose.yml`, `appsettings.json` |
| `backups` | `*.sql`과 그 압축 파일, `backup.zip`, `site.tar.gz` 및 기타 편집기 사본, 루트부터의 `/backup/`, `/backups/` |
| `webshells` | `shell*.php`, `c99.php`, `wso*.php`, `alfa*.php` |
| `devices` | 라우터, VPN 게이트웨이, Exchange, Tomcat, WebLogic, Solr 경로 |
| `php_files` | 모든 `.php`, `.asp`, `.aspx`, `.jsp` URL. 기본적으로 꺼져 있음 |

일반 단어로 된 패턴(`backups`, `adminer`, `actuator`)은 루트부터만 일치하므로
`/settings/backups`는 그대로 앱의 경로로 남습니다. Python 사이트는 `.php` 파일을
서비스하지 않으므로 `php_files`를 켜도 대개 안전하며, 다른 그룹에 명시되지 않은
모든 PHP 프로브를 잡아냅니다.

## 그룹과 패턴 선택 {#choosing-groups-and-patterns}

`DefaultCatalogue.groups()`는 기본적으로 꺼진 그룹(`DefaultCatalogue.OFF`, 즉
`php_files`)을 뺀 기본 제공 그룹을 반환합니다. 대신 제외할 그룹 이름을 넘길 수도
있습니다. `ProbeCatalogue`는 시도할 순서대로 그룹을 받고, 예외도 받습니다. 예외는
절대 프로브가 아닌 경로로, 앱을 거치지 않고 웹 서버가 서비스하는 경로나 예전에
서비스하던 경로(WordPress에서 옮겨 온 사이트에 남아 있는 `/wp-content/...` 링크)
등이 있습니다.

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

probes = ProbeCatalogue(
    {
        "custom": ["/old-admin/"],  # your own patterns, tried first
        **DefaultCatalogue.groups(off=["devices"]),  # every group but devices, php_files on
    },
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes.
        ProbeRule(probes, ban_seconds=86400, ban_after=3, ban_window=600),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)

print(probes.find("/api/.env"))  # which group and pattern take a path, or None
```

카탈로그는 시작 시점에 한 번만 만드세요. 그때 패턴이 컴파일됩니다.
`probes.find(path)`는 어떤 패턴이 경로를 잡는지 알려 주며, PHP 패널이 제공하는
테스터에 해당합니다. 경로는 단계가 보는 형태, 즉 디코딩되고 해석된 형태(`/%2eenv`가
아니라 `/.env`)로 받습니다. 원본 요청 경로라면 방문자의 `visitor.normalized_path`를
넘기세요. 런타임 설정 `probes.disabled_groups`, `probes.enabled_groups`,
`probes.patterns`, `probes.exceptions`와 차단 관련 키에도 같은 선택 사항을 담을 수
있으므로, 관리자가 이를 변경하도록 할 수 있습니다.
[설정](configuration.md#run-time-settings)을 참고하세요.

## 패턴 작성 {#writing-a-pattern}

패턴은 카탈로그의 패턴과 같은 방식으로, 정규 표현식 없이 작성합니다.

| 패턴 | 일치 대상 |
|---|---|
| `/wp-login.php` | 루트부터의 해당 경로. |
| `/wp-admin/` | 끝에 `/`가 있으면 해당 경로와 그 아래의 모든 경로. |
| `/*.sql` | `*`는 한 세그먼트 안의 임의의 문자를 나타냅니다. |
| `**/.env` | 첫 세그먼트가 `**`이면 모든 깊이에서 일치합니다. `/.env`, `/api/.env`, `/django/core/.env` 모두 해당됩니다. |

대소문자는 구분하지 않습니다. 어떤 패턴도 모든 경로를 잡을 수 없도록, 패턴에는
`*`와 `/`를 제외하고 최소 3자가 필요하며 `*`는 최대 8개까지 쓸 수 있습니다. 맞지
않는 패턴은 `InvalidProbePattern`을 발생시킵니다. 패턴의 세그먼트는 점으로 끝날 수
없습니다. 비교되는 경로에는 끝의 점이 남지 않기 때문입니다.

경로는 디코딩되고 해석된 상태로 비교되며, `\`는 `/`로 읽고, 각 세그먼트는 NUL
바이트에서 잘리고 끝의 점과 공백이 제거됩니다. 따라서 `/%2eenv`, `//.env`,
`/x/../.env`, `/.ENV`, `/.env.`는 모두 `/.env`입니다.

## 앱의 라우트가 항상 우선 {#a-route-of-your-app-always-wins}

앱이 서비스하는 경로는 패턴과 관계없이 절대 프로브가 아닙니다. `/info.php`를
서비스하는 앱은 그 경로를 그대로 유지합니다. `ProbeRule`에 라우트를 `AppRoutes`로
넘기세요. `AppRoutes`는 방문자의 경로를 서비스하는 라우트 또는 `None`을 반환하는
`answering(visitor)` 메서드 하나를 가진 객체입니다. `StaticAppRoutes`는 패턴으로
작성한 경로 목록을 받습니다.

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

또는 프레임워크의 라우터에 물어볼 수도 있습니다. `AppRoutes`는 예외를 발생시켜서는
안 되며, 무엇에든 응답하는 라우트(`/<path:anything>` 같은 캐치올, 폴백)를 라우트로
세어서도 안 됩니다. 그런 라우트를 세면 모든 경로가 앱의 경로가 되어 버립니다.

```python
from shieldon.inspection.visitor import Visitor
from werkzeug.exceptions import HTTPException

from myproject.app import app  # a Flask app


class FlaskRoutes:
    """The Flask route that serves a visitor's path, catch-alls left out."""

    def answering(self, visitor: Visitor) -> str | None:
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, _ = adapter.match(visitor.normalized_path, method=visitor.method)
        except HTTPException:
            return None
        return None if endpoint == "catch_all" else endpoint


stage = ProbeRule(probes, routes=FlaskRoutes())
```

이 단계는 패턴에 걸린 경로에 대해서만 물어보므로, 일반 요청에서는 라우터를 조회하지
않습니다. `routes`가 없으면 예외만이 어떤 경로가 앱의 것인지 알려 줍니다.

### 싱글 페이지 앱과 캐치올 라우트 {#single-page-apps-and-catch-all-routes}

싱글 페이지 앱이나 캐치올 라우트는 모든 경로를 하나의 핸들러로 보내므로, 어떤 프로브
경로도 "앱의 경로"가 되지 않고, 이 단계는 핸들러가 실행되기 전에 각 프로브를
거부합니다. 프런트엔드가 패턴 목록에 있는 경로(`/backups` 페이지, `/adminer` 화면)를
라우팅한다면 그 경로를 예외에 추가하거나 해당 그룹을 끄세요. `probes.find()`가 어떤
패턴이 그 경로를 잡는지 알려 줍니다.

## 차단되지 않는 요청 {#hits-that-do-not-ban}

나머지는 [허니팟](honeypot.md#hits-that-do-not-ban)과 같이 동작합니다.

- 내부 주소는 거부되지만 절대 차단되지 않습니다.
- 수동 차단은 그대로 유지됩니다.
- 검증되지 않은 채 신뢰할 수 있는 크롤러의 User-Agent(넘겨준 `crawlers` 중 하나)를
  내세우는 클라이언트는 최대 10분 동안만 차단됩니다.
- 다른 사이트를 위해 만들어진 브라우저 요청(누군가의 페이지에서 `/.env`를 가리키는
  `<img>`)은 `ban_cross_site=True`를 넘기지 않는 한 거부되지만 차단되지는 않습니다.
  이 옵션이 무엇을 잡고 무엇을 잡지 못하는지는
  [다른 사이트 대상 요청 차단](cross-site-bans.md)을 참고하세요.

이 단계는 IP 규칙, 저장된 규칙, 신뢰할 수 있는 크롤러 아래에 두고, 자체 보안
스캐너는 사이트에 실행하기 전에 먼저 허용하세요. 앱 앞단에 캐시된 페이지(CDN, 웹
서버가 서비스하는 정적 파일)는 Python에 도달하지 않습니다. 점 파일을 거부하는 규칙에
걸린 `/.git/config`처럼 웹 서버가 직접 응답하는 프로브도 마찬가지입니다.

## 참고 {#see-also}

- [허니팟](honeypot.md).
- [다른 사이트 대상 요청 차단](cross-site-bans.md).
- [규칙 구성 요소](rule-components.md#try-a-request): 파이프라인에 경로를 시험해
  보기.
