# CAPTCHA 드라이버

[전체 문서](README.md)

챌린지를 받은 방문자에게는 CAPTCHA 페이지가 표시됩니다. 이를 풀면 임시 차단이 해제되고 필터 카운트가 초기화되어 다음 요청이 통과됩니다. 이 페이지에서는 각 드라이버를 비교하고, 자체 호스팅(self-hosted) 드라이버가 토큰을 관리하는 방식과 작업 증명(Proof of work) 및 슬라이더 퍼즐의 세부 사항(각각 무엇을 증명하는지, 무엇을 막지 못하는지, 비용은 얼마인지)을 설명합니다.

## 드라이버 선택하기 {#choosing-a-driver}

챌린지를 받은 방문자가 풀어야 할 드라이버를, 답안을 검증하는 `ResolveChallenge`와 함께 `Guard`에 전달합니다:

| 드라이버 | 방문자가 수행하는 작업 | 서드파티 |
|---|---|---|
| `ImageCaptcha` | 이미지 속 문자를 입력합니다. | 없음. |
| `ProofOfWorkCaptcha` | 없음: 브라우저가 잠시 연산을 수행한 뒤 폼을 자동으로 제출합니다. | 없음. |
| `SliderCaptcha` | 그림의 빈칸으로 퍼즐 조각을 드래그합니다(또는 방향키 사용). | 없음. |
| `ReCaptcha`, `ReCaptchaV3` | Google 체크박스를 클릭하거나 아무것도 하지 않습니다(v3는 백그라운드에서 점수 산정). | Google. |
| `Turnstile` | 보통 아무것도 하지 않으며 Cloudflare가 판별합니다. | Cloudflare. |

```python
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.captcha.proof_of_work_captcha import ProofOfWorkCaptcha
from shieldon.captcha.re_captcha import ReCaptcha
from shieldon.captcha.re_captcha_v3 import ReCaptchaV3
from shieldon.captcha.slider_captcha import SliderCaptcha
from shieldon.captcha.turnstile import Turnstile
from shieldon.captcha.urllib_form_poster import UrllibFormPoster
from shieldon.http_client.urllib_client import UrllibClient

secret = config.CAPTCHA_SECRET  # at least 16 bytes: secrets.token_urlsafe(32)

captcha = ImageCaptcha(secret, counters, clock)
captcha = ProofOfWorkCaptcha(secret, counters, clock, max_number=250_000)
captcha = SliderCaptcha(secret, counters, clock, cache_directory="/var/cache/myapp/shieldon")

# reCAPTCHA and Turnstile verify the answer with the provider, here within 5 seconds.
poster = UrllibFormPoster(UrllibClient(timeout=5))
captcha = ReCaptcha(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY)
captcha = ReCaptchaV3(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY, min_score=0.5)
captcha = Turnstile(poster, config.TURNSTILE_SITE_KEY, config.TURNSTILE_SECRET_KEY)

guard = Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))
```

- 이미지 및 슬라이더 드라이버는 표준 라이브러리만으로 작성된 작은 PNG 인코더로 그림을 그리므로 따로 설치할 것이 없습니다.
- `ReCaptchaV3`에서는 점수가 `min_score`(0.5) 미만인 방문자에게 대체 퍼즐이 없으므로 차단이 만료될 때까지 "the check failed" 메시지가 계속 표시됩니다. 따라서 사람이 반드시 접근해야 하는 페이지에서는 이것 하나에만 의존하지 마십시오.
- Content-Security-Policy가 제공업체의 스크립트를 허용해야 합니다. `Guard(form_options=...)`가 반환하는 `FormOptions`에 nonce를 전달하십시오([설정](configuration.md#the-pages-visitors-see) 참조).
- 직접 드라이버를 추가하려면 [확장하기](extending.md#your-own-captcha)를 참고하십시오.

## 챌린지 폼 {#the-challenge-form}

미들웨어의 폼은 돌아갈 페이지를 `return` 필드에 담아 `/shieldon/challenge`(앱의 마운트 지점 아래; `Guard(challenge_path=...)`로 변경 가능)로 POST 요청을 보내며, CAPTCHA를 풀면 그 페이지로 리디렉션합니다. PHP 패키지의 챌린지 라우트와 마찬가지로 미들웨어는 이 POST 요청을 검사하지 않고 직접 응답하므로, 답안 제출은 방문자에게 불리하게 집계되지 않으며(필터나 단계적 차단 모두) 차단된 방문으로 로그에 기록되지도 않습니다. 이 요청은 요청한 IP에 대해서만, 그리고 CAPTCHA를 푼 뒤에만 동작하므로 세션이나 CSRF 토큰이 필요 없습니다.

답안 하나마다 서버는 검증을 한 번 수행합니다. 자체 호스팅 드라이버의 토큰은 1회 시도에만 유효하며, 슬라이더의 오답 횟수 제한(아래 참조)은 몇 번 틀린 클라이언트를 붙잡아 둡니다. PHP 패키지는 챌린지 라우트를 분당 10회로 제한하지만 미들웨어는 그렇게 할 수 없습니다. 클라이언트가 답안을 제출할 수 있는 빈도 자체를 제한하려면 프록시에서 챌린지 경로로 들어오는 POST 요청에 속도 제한(예: nginx의 `limit_req`)을 거십시오.

## 자체 호스팅 토큰 {#self-hosted-tokens}

세 가지 자체 호스팅 드라이버는 세션을 사용하지 않습니다. 대신 폼에 방문자의 IP에 바인딩된 토큰이 담기며, 이 토큰은 1회 시도에만 유효하고 카운터 저장소에서 소모됩니다. 토큰은 드라이버에 전달한 `secret`(최소 16바이트, 서버에 보관)으로 서명됩니다. 여러 서버에서 운영할 때는 모든 서버가 동일한 secret과 동일한 카운터 저장소를 사용해야 합니다. [여러 서버에서 실행하기](several-servers.md)를 참고하십시오.

## 작업 증명 (Proof of work) {#proof-of-work}

작업 증명(`ProofOfWorkCaptcha`)은 [ALTCHA](https://altcha.org/)의 아이디어를 따릅니다. 페이지는 무작위 솔트(salt)와 비밀 숫자의 SHA-256 해시를 공개하고, 브라우저의 스크립트가 그 숫자를 찾을 때까지 숫자를 대입한 뒤 폼을 제출하면 서버가 해시 한 번으로 답을 확인합니다. 스크립트는 HTTP 페이지를 포함해 페이지에 인라인으로 삽입되며, 외부 파일이나 쿠키, 추적은 없습니다.

- 이 방식이 증명하는 것은 클라이언트가 JavaScript를 실행한다는 점이며, CPU를 소모시키는 것이 목적이 아닙니다. 같은 탐색을 네이티브 코드로 수행하는 자동 풀이 스크립트는 토큰당 몇 밀리초만 들이면 되고, 풀면 챌린지가 해제되고 필터 카운트가 초기화되므로, 이러한 클라이언트는 답안 제출에 대한 속도 제한으로만 억제되며 단계적 차단(escalation)에도 걸리지 않습니다. 스크래퍼를 막으려면 `ImageCaptcha`, `Turnstile` 또는 `ReCaptcha`를 사용하십시오.
- `max_number`는 난이도, 즉 브라우저가 시도하는 최대 숫자(1,000~10,000,000)를 정합니다. 기본값 250,000 기준 최악의 경우 데스크톱 Chrome에서 약 0.3초, 중급 스마트폰에서 1~1.5초, 오래된 저사양 스마트폰에서 약 3초가 걸리며, 평균은 그 절반입니다. `max_number`를 두 배로 늘리면 모든 시간이 두 배가 됩니다.
- Content-Security-Policy를 사용하는 경우 `FormOptions`에 nonce를 전달하지 않으면 스크립트가 차단됩니다. 이미지 CAPTCHA에는 스크립트가 필요 없습니다.
- 한 번 실패한 뒤에는 폼을 자동으로 제출하지 않고 방문자가 버튼을 누를 때까지 기다립니다.

## 슬라이더 퍼즐 {#slider-puzzle}

슬라이더 퍼즐(`SliderCaptcha`)은 [rc-slider-captcha](https://github.com/caijf/rc-slider-captcha)의 상호작용 방식을 따릅니다. 그림에서 직소 퍼즐 모양의 빈칸을 잘라내면, 방문자는 마우스·손가락·펜으로 조각을 그 안으로 드래그하거나, 방향키로 옮긴 뒤 Enter 또는 버튼을 누릅니다. 조각을 놓으면 핸들이 잠기고 잠시 후 폼이 제출됩니다. 서버가 검증하기 전까지는 통과한 것처럼 보이는 표시가 전혀 나타나지 않습니다.

### 막지 못하는 것 {#what-it-does-not-stop}

이미지 CAPTCHA 대비 장점은 터치스크린에서의 사용성뿐이며 그 이상은 아닙니다:

- **무작위 추측(Blind guessing).** 그림을 전혀 보지 않고 도달 가능한 범위 내의 임의의 x를 전송하는 스크립트는 전체 시도 중 (2 x tolerance + 1) / positions 비율로 통과합니다. 기본값 기준 약 5%입니다. 드라이버는 6%(`MAX_BLIND_RATE`)를 넘는 설정을 거부합니다. 통과할 때마다 챌린지가 해제되고 카운트가 초기화됩니다.
- **빈칸 위치 탐지.** 빈칸은 그림에서 분명히 보입니다. 빈칸의 명암은 렌더링할 때마다 달라지므로 고정 배율 비교는 통하지 않지만, 템플릿 매칭, 엣지 검출 또는 비전 모델은 여전히 빈칸을 찾아냅니다. 빈칸 오른쪽에 다른 모양의 더 흐릿한 미끼(decoy)가 잘려 있을 수 있는데, 이는 사람이 모양을 보도록 할 뿐 기계에 대해서는 아무 효과가 없습니다.
- **가짜 드래그(Faked drags).** 드래그 검사(최소 `min_duration` ms, 기본값 300; 일정한 속도로 자를 대고 그은 듯한 직선이 아닌 포인터 궤적)는 방문자의 브라우저가 만들어 내며, 키보드 응답에는 궤적이 아예 없으므로 봇은 통과하는 값을 무엇이든 보낼 수 있습니다. 이는 스크립트 작성 비용을 높일 뿐 그 이상은 아닙니다.

### 오답 횟수 제한 {#the-miss-limit}

스크립트를 억제하는 것은 **오답 횟수 제한**(miss limit)입니다. 클라이언트(필터가 집계하는 방식과 같이 IPv4 주소 또는 `ipv6_prefix` 비트의 IPv6 네트워크 단위)가 `max_misses`회(3회) 틀리면 최대 `miss_window`초(600초) 동안 대기해야 하며, 폼에는 몇 분 남았는지 표시됩니다. 각 답안은 검증되기 전, 도착하는 즉시 시도 횟수로 차감되므로 동시에 제출된 답안도 모두 집계됩니다. 유효한 토큰이 있는 답안만 집계되므로 누구도 다른 주소를 잠글 수 없습니다. 스크래퍼를 막으려면 `Turnstile`이나 `ReCaptcha`를 사용하십시오.

오답 횟수 제한의 대가는 **하나의 주소 뒤에 있는 모든 사람이 하나의 클라이언트로 취급된다는 점**입니다. 통신사 NAT, 사무실, 학교의 /64 대역에 있는 방문자들은 주소를 공유하므로, 그중 한 명이 세 번 틀리면 그곳에서 챌린지를 받은 모든 방문자가 최대 10분을 기다려야 합니다. `max_misses`를 높이거나, `miss_window`(60~86,400)를 줄이거나, `max_misses=0`으로 제한을 끄거나, 공유 주소 뒤의 방문자가 많은 사이트라면 다른 드라이버를 선택하십시오.

### 답안 검증 {#checking-an-answer}

비밀 값은 x뿐이며 서버 밖으로 절대 나가지 않습니다. 토큰에는 x의 HMAC이 담기며, 서버는 제출된 x와 그로부터 `tolerance`(4, 범위 1~10) 픽셀 이내의 값을 확인합니다. 정답 여부와 관계없이 토큰 하나당 답안은 하나입니다.

### 크기, 이미지 및 비용 {#size-pictures-and-cost}

그림은 `width` × `height`(320 × 160; 가로 200~640, 세로 100~400 픽셀) 크기이며 조각은 `piece_size`(50; 30~80)입니다. `form()`을 호출할 때마다 순수 Python으로 PNG 이미지 두 개, 즉 그림(256색)과 조각을 그려 `data:` URI로 인라인 삽입합니다.

`backgrounds`에는 직접 준비한 PNG 그림(최대 1,200만 화소; 퍼즐 크기의 약 2배면 충분함)을 지정할 수 있으며, 크기에 맞게 잘립니다. 큰 그림은 처음 사용할 때 디코딩되며, 퍼즐의 2배 크기로 축소한 사본이 프로세스 안에, 그리고 `cache_directory`를 지정하면 디스크에도 소유자만 읽을 수 있도록 보관되므로 새 워커가 다시 디코딩하지 않습니다. 디렉터리는 없으면 생성되며, 사이트를 실행하는 사용자가 쓸 수 있어야 합니다.

### 스타일 및 접근성 {#styles-and-accessibility}

- 그림은 페이지 크기에 맞춰 축소됩니다. 스타일은 `styles()`(드라이버가 `HasStyles`를 구현함)에서 오며, 미들웨어가 챌린지 페이지의 `<head>`에 넣습니다. 직접 만든 페이지라면 `<style>` 안에 이 스타일이 필요합니다. 작업 증명과 마찬가지로 CSP를 사용한다면 nonce가 필요합니다.
- 핸들은 값을 가진 `role="slider"`이며, 포커스를 받으면 키보드 조작 안내가 읽히고, 키보드로 움직일 때마다 폼 버튼이 활성화됩니다. 그림을 볼 수 없는 방문자는 이 퍼즐을 풀 수 없으므로, 챌린지 페이지에 연락 방법을 제공하거나 다른 드라이버를 선택하십시오.

## 함께 보기 {#see-also}

- [동작 방식](how-it-works.md#bans): CAPTCHA가 해제하는 임시 차단.
- [미들웨어와 프레임워크](middleware.md#what-the-middleware-answers): 챌린지 페이지.
- [확장하기](extending.md#your-own-captcha): 사용자 정의 드라이버.
