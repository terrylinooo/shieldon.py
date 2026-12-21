# JavaScript 쿠키

[전체 문서](README.md)

`CookieFilter`는 JavaScript를 실행하지 않는 클라이언트에 챌린지를 부여합니다. 이 페이지에서는 필터 활성화 방법, 쿠키를 설정하는 스크립트, 쿠키가 포함되는 요청(AJAX, SPA, 다른 호스트, API 클라이언트), 그리고 이 필터가 막지 못하는 대상을 설명합니다.

## 활성화하기 {#turning-it-on}

1. 파이프라인에서 빈도(frequency) 필터 뒤에 `CookieFilter`를 추가합니다:

   ```python
   from shieldon.inspection.filters.cookie_filter import CookieFilter

   cookie_filter = CookieFilter(counters, clock, limit=5, window=3600)

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           FrequencyFilter(counters, clock, per_second=5, per_minute=60),
           cookie_filter,
       ]
   )
   ```

2. 방화벽이 보호하는 모든 페이지의 `<head>` 안에, 사용자 정의 스크립트보다 먼저 필터의 스크립트를 출력합니다. `cookie_filter.script(nonce)`가 이 스크립트를 반환하며, Content-Security-Policy nonce를 넘기면 해당 nonce가 포함됩니다:

   ```python
   head = cookie_filter.script()  # or cookie_filter.script(csp_nonce)
   ```

   이는 쿠키를 30일간 설정하는 인라인 스크립트 하나입니다:

   ```html
   <script>document.cookie="ssjd=1; path=/; max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");</script>
   ```

   템플릿에서는 이 문자열을 이스케이프하지 않고 렌더링하십시오(Jinja와 Django에서는 `{{ cookie_script|safe }}`, Flask에서는 `Markup(...)`).

그러면 브라우저는 같은 호스트로 보내는 모든 요청(페이지에서 호출하는 `fetch` 및 XHR 포함)에 이 쿠키를 함께 전송하므로 요청이 통과됩니다. 쿠키가 없는 요청은 클라이언트별로 집계됩니다. 첫 방문에는 아직 쿠키가 없으므로 `window`초(1시간) 동안 `limit`회(5회)까지는 통과되며, 그다음 요청에서 챌린지가 발생하고 해당 클라이언트는 다른 챌린지 대상 방문자와 동일하게 차단됩니다.

## AJAX와 API {#ajax-and-apis}

중요한 것은 요청이 AJAX인지 여부가 아니라 클라이언트가 스크립트를 실행했는지 여부입니다:

| 요청 | 쿠키 포함 여부 |
|---|---|
| 스크립트를 출력한 페이지에서 발생한 `fetch` / XHR / htmx | 예 (같은 호스트인 경우). |
| Python 앱이 HTML을 렌더링하지 않는 같은 호스트의 SPA(단일 페이지 애플리케이션) | 앱이 직접 쿠키를 설정한 경우에만 포함(아래 참조). |
| 다른 호스트의 프론트엔드(`app.example.com`에서 `api.example.com` 호출) | 아니요 (쿠키는 페이지의 호스트에만 설정됨). |
| curl, 모바일 앱, 웹훅, 다른 서버, API 클라이언트 | 아니요. |

쿠키가 없는 클라이언트는 `limit`회 이후 챌린지를 받게 되는데, API 클라이언트는 이를 풀 수 없습니다. 따라서 이러한 클라이언트용 라우트는 방화벽 미들웨어 밖에 두어야 합니다. 사이트에서 페이지를 제공하는 부분만 미들웨어로 감싸고, API는 그 옆에 마운트하십시오([마운트 지점](middleware.md#mount-points) 참조). 스테이지는 미들웨어가 처리하는 모든 요청에 적용되므로 특정 라우트에서만 이 필터를 끌 수는 없습니다.

## 앱이 렌더링하지 않는 프론트엔드 {#a-front-end-not-rendered-by-your-app}

Python 앱이 렌더링하지 않는 프론트엔드는 첫 요청을 보내기 전에, 필터에 지정한 `name`과 `value`로 동일한 쿠키를 직접 설정합니다:

```js
document.cookie = 'ssjd=1; path=/; max-age=2592000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
```

## 이 필터가 막지 못하는 것 {#what-it-does-not-stop}

JavaScript가 직접 기록하므로 쿠키에는 비밀 값이 들어 있지 않으며 `HttpOnly` 속성도 사용할 수 없습니다. 따라서 봇이 이 쿠키를 수동으로 설정하면 통과됩니다. 이 필터는 스크립트를 전혀 실행하지 않는 클라이언트만 걸러내며, 빈도 필터는 여전히 모든 클라이언트를 집계합니다.

## 함께 보기 {#see-also}

- [동작 방식](how-it-works.md#filters): 다른 필터들.
- [CAPTCHA 드라이버](captcha.md): 챌린지를 받은 클라이언트가 보게 되는 화면.
