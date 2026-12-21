# 다른 사이트를 위해 요청된 트래픽 차단

[전체 문서](README.md)

[허니팟](honeypot.md)과 [스캐너 프로브](scanner-probes.md)는 사이트의 일반 방문자가 요청하지 않는 URL을 요청한 클라이언트를 차단합니다. 이 페이지에서는 브라우저가 다른 사이트를 위해 보낸 요청이 기본적으로 거부되기는 하지만 차단되지는 않는 이유, 그러한 요청까지 차단하는 스위치가 무엇을 잡아내는지, 그리고 그 대가가 무엇인지 설명합니다.

## 위험 요소 {#the-risk}

두 URL 모두 공개되어 있으므로 누구나 웹페이지에 삽입할 수 있습니다. 예를 들어 포럼에 `<img src="https://your-site/.env">`를 올리면 그 글을 읽는 모든 사용자의 브라우저가 각자의 주소에서 해당 URL을 요청하게 됩니다. 이런 요청을 차단하면 어떤 웹페이지든 여러분의 방문자를 차단시킬 수 있게 됩니다.

## 브라우저가 전송하는 헤더 {#what-browsers-send}

브라우저는 `Sec-Fetch-Site` 헤더를 통해 요청이 어디에서 왔는지 알립니다:

| 값 | 요청 출처 |
|---|---|
| `same-origin` | 본인 사이트의 페이지에서 발생. |
| `none` | 주소창에 직접 입력하거나 북마크에서 열람. |
| `same-site` | 같은 사이트의 다른 오리진(형제 서브도메인)에서 발생. |
| `cross-site` | 다른 모든 사이트에서 발생. |

기본적으로 다른 사이트나 다른 오리진을 위해 만들어진 요청(`cross-site` 또는 `same-site`)은 거부되지만 아무도 차단하지 않습니다. 각 스테이지에는 이러한 요청도 차단하는 스위치가 있으며, 둘 다 기본적으로 꺼져 있습니다:

```python
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue

honeypot = HoneypotRule(TrapFile("/srv/myapp/shieldon-honeypot.json"), ban_cross_site=True)
probes = ProbeRule(ProbeCatalogue(DefaultCatalogue.groups()), ban_cross_site=False)
```

런타임 설정 `honeypot.ban_cross_site`와 `probes.ban_cross_site`도 같은 스위치입니다. [설정](configuration.md#run-time-settings)을 참고하십시오.

## 스위치 동작 {#the-switch}

- **끔**(기본값): URL을 외부 페이지에 삽입해 방문자를 차단시키는 일은 불가능합니다. 다만 이 헤더는 클라이언트가 스스로 보내는 값이므로, 매 요청마다 `Sec-Fetch-Site: cross-site`를 보내는 스캐너는 매번 거부되지만 차단되지는 않습니다.
- **켬**: 이러한 스캐너가 차단되며, 어떤 사이트의 페이지가 브라우저로 하여금 해당 URL을 요청하게 만든 경우(이미지, 링크 핑, 프리페치, 클릭한 링크 등) 그 방문자도 해당 페이지가 남아 있는 한 계속 차단됩니다.

이 스위치는 `cross-site`를 위조해 보내는 단순한 스캐너만 잡아냅니다. 주소창에 직접 입력한 것과 같은 헤더(`Sec-Fetch-Dest: document`와 함께 `Sec-Fetch-Site: none`)를 보내는 스캐너는 스위치가 어떻게 설정되어 있든 매번 거부될 뿐 차단되지는 않습니다. 사람이 URL을 붙여 넣어 접속할 때도 동일한 헤더를 보내기 때문입니다.

## 스위치가 두 개인 이유 {#why-there-are-two-switches}

위험도가 다르기 때문에 스위치가 분리되어 있습니다. 프로브 경로는 누구나 알고 있으므로 어떤 페이지에든 삽입할 수 있습니다. 반면 허니팟 트랩은 스크립트 안에 숨겨져 있어, 외부 페이지가 이를 악용하려면 먼저 번들 파일을 읽어 트랩을 찾아내야 합니다. 따라서 허니팟 스위치를 켜는 쪽의 대가가 더 작습니다. 그러한 스캐너로 인한 문제가 이 위험보다 더 크지 않다면 프로브 스위치는 꺼 두십시오.

`Sec-Fetch-*` 헤더를 보내지 못하는 오래된 브라우저(2023년 이전의 Safari)는 스위치 설정과 무관하게 스캐너와 마찬가지로 차단됩니다.

## 함께 보기 {#see-also}

- [허니팟](honeypot.md#hits-that-do-not-ban): 허니팟이 차단 없이 거부만 하는 다른 요청.
- [스캐너 프로브](scanner-probes.md#hits-that-do-not-ban).
