# Shieldon for Python 문서

ASGI 및 WSGI 미들웨어를 제공하며 모든 Python 웹 애플리케이션에서 사용할 수 있는 웹 애플리케이션 방화벽인
Shieldon for Python의 설치, 구성 및 운영 가이드입니다. [설치](installation.md)와
[작동 방식](how-it-works.md)부터 시작하세요. 나머지는 어떤 순서로 읽어도 좋습니다.
프로젝트의 첫 페이지는 [README](../../../README.md)입니다.

이 패키지는 PHP 패키지인 [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core를 이식한 것으로, 탐지 규칙, 기본값, 저장 테이블 및 데이터 형식이 동일합니다.
PHP 패키지의 Laravel 관련 페이지(관리자 패널, REST API, MCP 서버, Artisan 명령)에 해당하는
Python 기능은 없습니다. 여기서는 방화벽을 코드로 연결하고, 런타임에
[액션](actions.md)과 [런타임 설정](configuration.md#run-time-settings)으로 변경합니다.

## 시작하기 {#getting-started}

| 문서 | 다루는 내용 |
|---|---|
| [설치](installation.md) | 요구 사항, 패키지, 테이블, 방화벽 구성, CDN 또는 로드 밸런서 뒤의 클라이언트 주소, 예약된 정리 작업, Shieldon 업데이트. |
| [작동 방식](how-it-works.md) | 용어, 계층, 검사 파이프라인, 판정, 규칙, 필터 및 차단. |
| [구성](configuration.md) | 각 단계의 옵션, 런타임 설정 및 방문자에게 표시되는 페이지. |
| [미들웨어와 프레임워크](middleware.md) | ASGI 및 WSGI 미들웨어가 반환하는 응답과 Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon, Pyramid, Bottle, Sanic, aiohttp용 레시피. |

## 보호 기능 {#protection}

| 문서 | 다루는 내용 |
|---|---|
| [규칙 컴포넌트](rule-components.md) | 단계 정렬 및 전환, 순서 검사, 데이터로 만드는 컴포넌트, 요청 테스트. |
| [허니팟](honeypot.md) | JavaScript에 숨겨져 있어 요청하는 대상을 차단하는 미끼 URL. |
| [스캐너 프로브](scanner-probes.md) | 취약점 스캐너가 시도하는 경로를 거부하고 계속 시도하는 대상을 차단하는 기능. |
| [다른 사이트를 위해 보낸 요청 차단](cross-site-bans.md) | 브라우저가 다른 사이트를 위해 보낸 요청이 기본적으로 차단되지 않는 이유와 이를 차단하는 스위치. |
| [JavaScript 쿠키](javascript-cookie.md) | JavaScript를 실행하지 않는 클라이언트에 챌린지를 표시하고, AJAX 및 API 클라이언트가 계속 동작하도록 유지하는 방법. |
| [CAPTCHA 드라이버](captcha.md) | 이미지, 작업 증명(PoW), 슬라이더 퍼즐, reCAPTCHA, Turnstile: 각 방식이 검증하는 항목과 비용. |

## 운영 {#operations}

| 문서 | 다루는 내용 |
|---|---|
| [차단, 허용 및 정리](actions.md) | 코드에서 주소를 차단하고 허용하는 방법과 만료된 항목의 정리. |
| [스토리지](storage.md) | SQLite, MySQL, MariaDB 또는 PostgreSQL 기반 SQL 스토어, 카운터 스토어 및 테이블. |
| [알림](alerts.md) | Slack, Discord, Telegram을 통한 차단 알림 및 플러드 방지. |
| [에지 방화벽](edge-firewalls.md) | Cloudflare, AWS WAF, Google Cloud Armor 또는 Azure WAF로 영구 차단을 푸시하고, 에지 뒤에서 클라이언트 주소를 읽는 방법. |
| [fail2ban으로 서버에서 차단하기](fail2ban.md) | 직접 연결되는 단일 서버에서 차단된 주소를 드롭하는 방법. |
| [여러 서버에서 실행하기](several-servers.md) | 각 상태가 어디에 저장되며 모든 서버가 무엇을 공유해야 하는지 설명. |
| [알려진 제한 사항](known-limitations.md) | 알아 두어야 할 트레이드오프. |

## 확장 {#extending}

| 문서 | 다루는 내용 |
|---|---|
| [확장하기](extending.md) | 직접 만드는 단계, CAPTCHA 드라이버, 스토어 및 설정. |

## 기여자용 {#for-contributors}

[PORTING.md](../../../PORTING.md)는 이 이식 버전이 PHP 소스를 어떻게 따르는지 설명하고,
의도적인 차이점을 모두 나열합니다.
[CHANGELOG.md](../../../CHANGELOG.md)에는 릴리스별 변경 사항이 나열되어 있습니다.
