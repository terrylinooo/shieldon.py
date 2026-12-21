<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Derleme Durumu"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="Son Sürüm"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Python Sürümü"></a>
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/shieldon.svg" alt="MIT Lisansı"></a>
</p>

<p>
  <a href="../README.md">English</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.zh-cn.md">简体中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt.md">Português</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.ru.md">Русский</a> ·
  <strong>Türkçe</strong> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ar.md">العربية</a>
</p>

Her framework için ASGI ve WSGI middleware'i sunan, Python için bir web
uygulama güvenlik duvarı: [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core'un Python sürümü.

Shieldon, her isteği uygulamanızdan önce inceler. İstemediğiniz adresleri ve
tarayıcıları reddeder, arama motorlarını DNS üzerinden doğrular, her
istemcinin ne kadar hızlı ve olağan dışı gezindiğini sayar ve betik gibi
görünenlere bir CAPTCHA gösterir. Bunu çözen bir ziyaretçi gezinmeye devam
eder; sürekli yük bindiren bir betik ise kalıcı olarak yasaklanabilir ve
kalıcı yasaklamalar Cloudflare, AWS WAF, Google Cloud Armor veya Azure WAF'a
gönderilerek istemci sunucunuza ulaşmadan düşürülebilir.

Yalnızca standart kütüphaneye ihtiyaç duyar (SQLite için `sqlite3`, HTTP için
`urllib`, görsel CAPTCHA için küçük bir yerleşik PNG kodlayıcı), tiplidir
(`py.typed`, `mypy --strict` ile denetlenir) ve Python 3.12, 3.13 ve 3.14
üzerinde %100 satır kapsamıyla test edilir. PHP paketinin tespit kurallarını,
varsayılanlarını, kayıtlı tablolarını ve veri biçimlerini korur; böylece bir
Python uygulaması ile bir PHP uygulaması tek bir veritabanını paylaşabilir.

## Nasıl savunma yapar

![Shieldon katmanları: istekler önce yasaklanmış istemcileri düşüren uç güvenlik duvarından (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF), ardından isteğe bağlı olarak fail2ban'ın çalıştırdığı sunucu güvenlik duvarından, sonra da Python uygulamanızdaki ASGI veya WSGI middleware'inden geçer; bu middleware'in denetim hattı her isteğe izin verir, reddeder, CAPTCHA ile doğrulama ister veya kuyruğa alır. Süresi dolan yasaklamalar uygulamada kalır; kalıcı ve manuel yasaklamalar uca gönderilir.](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

Her istek, uygulamanızdaki aşamalardan oluşan bir hattan geçer. Kurallar
isteğin nasıl göründüğüne göre, filtreler ise istemcinin nasıl davrandığına
göre karar verir. Bir karara varan ilk aşama belirleyicidir:

| Karar | Ziyaretçinin gördüğü |
|---|---|
| allow | Uygulamanız. |
| deny | Bir 403 sayfası. |
| challenge | CAPTCHA içeren bir 403 sayfası. Çözülmesi geçici yasaklamayı kaldırır ve ziyaretçiyi istediği sayfaya geri gönderir. |
| queue | Sitenin meşgul olduğunu bildiren bir 503 sayfası. |

Şüpheli bir istemci CAPTCHA ve geçici bir yasaklama alır; devam eden bir
istemci kalıcı olarak yasaklanabilir ve kalıcı yasaklamalar uç güvenlik
duvarınıza gönderilebilir. Önünde uç katmanı bulunmayan tek bir sunucuda,
bunun yerine [fail2ban](https://terrylinooo.github.io/shieldon.py/tr/guide/fail2ban.html) bu istemcileri sunucunun
kendi güvenlik duvarında düşürebilir. Bkz. [Nasıl çalışır](https://terrylinooo.github.io/shieldon.py/tr/guide/how-it-works.html).

## Özellikler

- **[Kurallar](https://terrylinooo.github.io/shieldon.py/tr/guide/how-it-works.html#rules)**: IP izin ve engelleme
  listeleri, kayıtlı yasaklamalar, kullanıcı aracıları (user agent),
  başlıklar ve ters DNS.
- **[Güvenilir tarayıcılar](https://terrylinooo.github.io/shieldon.py/tr/guide/how-it-works.html#rules)**: Google, Bing ve
  diğerleri DNS ile doğrulanır; taklitçiler reddedilir.
- **[Davranış filtreleri](https://terrylinooo.github.io/shieldon.py/tr/guide/how-it-works.html#filters)**: istek hızları,
  bir [JavaScript çerezi](https://terrylinooo.github.io/shieldon.py/tr/guide/javascript-cookie.html), yönlendiren (referer),
  istemci başına oturumlar ve çevrimiçi ziyaretçiler.
- **[CAPTCHA](https://terrylinooo.github.io/shieldon.py/tr/guide/captcha.html)**: üçüncü taraf gerektirmeyen bir
  görsel, iş kanıtı (proof of work) veya kaydırmalı bulmaca ya da reCAPTCHA ve
  Turnstile.
- **[Bal Küpü (Honeypot)](https://terrylinooo.github.io/shieldon.py/tr/guide/honeypot.html)**: JavaScript kodunuzun
  içine gizlenen tuzak URL'ler, bunları isteyen tarayıcıları engeller.
- **[Tarayıcı yoklamaları](https://terrylinooo.github.io/shieldon.py/tr/guide/scanner-probes.html)**: `/.env`, `/wp-login.php`
  ve tarayıcıların denediği diğer yollar reddedilir; denemeye devam eden
  tarayıcı yasaklanır.
- **[Kural bileşenleri](https://terrylinooo.github.io/shieldon.py/tr/guide/rule-components.html)**: aşamaları çalışma
  zamanında yeniden sıralayın ve açıp kapatın (bir sıra denetleyicisi tarafından
  kontrol edilir) ve kuralları veriden oluşturun.
- **[Uç güvenlik duvarları](https://terrylinooo.github.io/shieldon.py/tr/guide/edge-firewalls.html)**: kalıcı yasaklamalar
  hiçbir bulut SDK'sı olmadan Cloudflare, AWS WAF, Google Cloud Armor veya
  Azure WAF'a gönderilir.
- **[Uyarılar](https://terrylinooo.github.io/shieldon.py/tr/guide/alerts.html)**: taşma korumalı (flood protection)
  Slack, Discord ve Telegram bildirimleri.
- **[Çalışma zamanı ayarları ve eylemler](https://terrylinooo.github.io/shieldon.py/tr/guide/actions.html)**: yeni bir
  dağıtım (deploy) yapmadan yasaklayın, yasaklamayı kaldırın, izin verin, temizleyin
  ve sınırları değiştirin.
- **[Middleware](https://terrylinooo.github.io/shieldon.py/tr/guide/middleware.html)**: bir ASGI ve bir WSGI
  middleware'i; Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon,
  Pyramid, Bottle, Sanic ve aiohttp için tariflerle.
- **[Birden fazla sunucu](https://terrylinooo.github.io/shieldon.py/tr/guide/several-servers.html)**: kurduğunuz DB-API
  sürücüsü üzerinden SQLite, MySQL, MariaDB veya PostgreSQL; tüm sunucular ve
  çalışanlar (worker) tarafından paylaşılır.

## Kurulum

```bash
pip install shieldon
# or
uv add shieldon
```

Python 3.12 veya üzeri gerekir; çalışma zamanı bağımlılığı yoktur. Bkz.
[Kurulum](https://terrylinooo.github.io/shieldon.py/tr/guide/installation.html).

## Hızlı başlangıç

Uygulamanızı middleware ile sarmalayın. Bir ASGI uygulaması için (FastAPI,
Starlette, Litestar, Quart, Django'nun ASGI işleyicisi, ...):

```python
import sqlite3

from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema

from myapp import app, settings  # your ASGI application and its settings

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()  # creates what is missing; safe to run on every start

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=["127.0.0.1"]),
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

guard = Guard(
    firewall,
    # A random secret of at least 16 bytes, kept out of your code.
    captcha=ImageCaptcha(settings.CAPTCHA_SECRET, counters, clock),
    resolve=ResolveChallenge(rules, pipeline),
)

app = AsgiMiddleware(app, guard)
```

Bir WSGI uygulaması için (Flask, Django'nun WSGI işleyicisi, Pyramid,
Bottle, Falcon, ...) yukarıdaki son satır yerine uygulamayı
`WsgiMiddleware` ile sarmalayın:

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

Bir CDN veya yük dengeleyici arkasındaysanız önce Shieldon'a bunu bildirin;
aksi halde her ziyaretçi proxy'nin adresi gibi görünür ve proxy'nin kendisi
yasaklanır:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

Temizliği (süresi dolmuş kurallar, eski günlükler, süresi dolmuş sayaçlar)
tek bir sunucuda zamanlayın; örneğin cron ile günlük olarak:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

[Kurulum](https://terrylinooo.github.io/shieldon.py/tr/guide/installation.html) tüm kurulumu adım adım anlatır,
[Middleware ve framework'ler](https://terrylinooo.github.io/shieldon.py/tr/guide/middleware.html) ise her framework
için bir tarif içerir.

## Dokümantasyon

Dokümantasyonun tamamı
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/tr/) adresindedir.

- **Başlarken:** [Kurulum](https://terrylinooo.github.io/shieldon.py/tr/guide/installation.html),
  [Nasıl çalışır](https://terrylinooo.github.io/shieldon.py/tr/guide/how-it-works.html),
  [Yapılandırma](https://terrylinooo.github.io/shieldon.py/tr/guide/configuration.html),
  [Middleware ve framework'ler](https://terrylinooo.github.io/shieldon.py/tr/guide/middleware.html).
- **Koruma:** [Kural bileşenleri](https://terrylinooo.github.io/shieldon.py/tr/guide/rule-components.html),
  [Bal Küpü (Honeypot)](https://terrylinooo.github.io/shieldon.py/tr/guide/honeypot.html),
  [Tarayıcı yoklamaları](https://terrylinooo.github.io/shieldon.py/tr/guide/scanner-probes.html),
  [Başka siteler için yapılan istekleri yasaklama](https://terrylinooo.github.io/shieldon.py/tr/guide/cross-site-bans.html),
  [JavaScript çerezi](https://terrylinooo.github.io/shieldon.py/tr/guide/javascript-cookie.html),
  [CAPTCHA sürücüleri](https://terrylinooo.github.io/shieldon.py/tr/guide/captcha.html).
- **Operasyonlar:** [Yasaklamalar, izinler ve temizlik](https://terrylinooo.github.io/shieldon.py/tr/guide/actions.html),
  [Depolama](https://terrylinooo.github.io/shieldon.py/tr/guide/storage.html),
  [Uyarılar](https://terrylinooo.github.io/shieldon.py/tr/guide/alerts.html),
  [Uç güvenlik duvarları](https://terrylinooo.github.io/shieldon.py/tr/guide/edge-firewalls.html),
  [fail2ban ile sunucuda engelleme](https://terrylinooo.github.io/shieldon.py/tr/guide/fail2ban.html),
  [Birden fazla sunucuda çalıştırma](https://terrylinooo.github.io/shieldon.py/tr/guide/several-servers.html),
  [Bilinen sınırlamalar](https://terrylinooo.github.io/shieldon.py/tr/guide/known-limitations.html).
- **Genişletme:** [Genişletme](https://terrylinooo.github.io/shieldon.py/tr/guide/extending.html).
- **Katkıda bulunanlar:** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md), bu Python
  sürümünün PHP kaynağını nasıl izlediğini ve bilinçli her farkı açıklar;
  [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) sürüm başına değişiklikleri listeler.

## Geliştirme

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
```

## Diğer diller için de mevcut

- **PHP**: birinci sınıf Laravel entegrasyonuna sahip [Shieldon](https://github.com/terrylinooo/shieldon) ([dokümantasyon](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Yazar

**Terry Lin** tarafından oluşturuldu — [terryl.in](https://terryl.in) · [Blog (Türkçe)](https://terryl.in/tr/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Lisans

MIT. Bkz. [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
