# Kurulum

[Tüm dokümantasyon](README.md)

Bu rehber Shieldon'u bir Python web uygulamasına kurar: paket, tabloları,
güvenlik duvarı, middleware, bir vekil sunucu (proxy) arkasında istemcinin
adresi ve zamanlanmış temizlik. Shieldon'u güncelledikten sonra yapılacaklarla
sona erer. Kullandığınız framework'teki middleware için
[Middleware ve framework'ler](middleware.md) sayfasına bakın.

## Gereksinimler {#requirements}

- Python 3.12 veya üzeri. Shieldon'un **hiçbir çalışma zamanı bağımlılığı yoktur**:
  yalnızca standart kütüphane kullanılır (SQLite için `sqlite3`, HTTP için
  `urllib`, görsel CAPTCHA ve kaydırmalı bulmaca için küçük, yerleşik bir PNG
  kodlayıcı).
- Kayıtlı kurallar, günlükler ve ayarlar için bir veritabanı: standart
  kütüphaneyle gelen SQLite ya da kuracağınız DB-API 2.0 sürücüsü (PyMySQL,
  mysqlclient, MySQL Connector, MariaDB Connector, psycopg, psycopg2 veya
  pg8000) üzerinden MySQL, MariaDB ve PostgreSQL. Bkz. [Depolama](storage.md).
- Her çalışanın paylaştığı bir sayaç deposu: veritabanı (`SqlCounterStore`)
  veya Redis gibi kendi önbelleğiniz (`CacheCounterStore`).
- WSGI (PEP 3333) veya ASGI 3 konuşan herhangi bir framework ya da hiçbiri.
- Google reCAPTCHA ve Cloudflare Turnstile kendi anahtarlarını gerektirir;
  kendi sunucunuzda barındırılan üç CAPTCHA ise yalnızca bir gizli anahtar
  (secret) ister. Bkz. [CAPTCHA sürücüleri](captcha.md).

## Paketi kurun {#install-the-package}

```bash
pip install shieldon
# or
uv add shieldon
```

## Tabloları oluşturun {#create-the-tables}

`SqlSchema(db).create()`, henüz var olmayan tabloları ve indeksleri oluşturur.
Her ifade idempotenttir, yani her dağıtımda çalıştırmak güvenlidir ve bir
yükseltmeden sonra yeniden çalıştırmak yeni sürümün getirdiklerini ekler:

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

Tablolar `shieldon_rules`, `shieldon_logs` gibi adlar taşır; `Database`'in ikinci
argümanı ön eki değiştirir. Bunlar PHP paketinin tablolarıdır, dolayısıyla bir
Python uygulaması ile bir PHP uygulaması tek bir veritabanını paylaşabilir.

> **Middleware'i uygulamanızın önüne koymadan önce tabloları oluşturun.**
> Kayıtlı kurallar her istekte okunur. Tablolar var olana kadar ve veritabanı
> her devre dışı kaldığında, middleware üzerinden geçen istekler denetlenmeden
> geçmek yerine bir hatayla başarısız olur: güvenlik duvarı kapalı (fail-closed)
> davranır.

## Güvenlik duvarını oluşturun {#build-the-firewall}

Depoları, aşamaları ve `Firewall` nesnesini süreç başlarken bir kez, kendi
modülünüzde oluşturun (aşağıda `myapp/firewall.py`):

```python
from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository

from myapp import config  # your own settings, outside the web root

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),  # e.g. ["127.0.0.1", "203.0.113.7"]
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

# A random secret of at least 16 bytes, kept out of your code.
captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)
resolve = ResolveChallenge(rules, pipeline)
guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Aşamalar sizin listelediğiniz sırayla çalışır ve karara ulaşan ilk aşama
sonucu belirler; tam sıra [Nasıl çalışır](how-it-works.md#the-inspection-pipeline)
sayfasında, her aşamanın seçenekleri ise [Yapılandırma](configuration.md#the-stages)
sayfasındadır. PHP paketinden farklı olarak hiçbir şey varsayılan olarak açık
değildir: sınırı olmayan bir `FrequencyFilter` hiçbir şey saymaz, bu yüzden ona
istediğiniz sınırları verin (5, 60, 1.000 ve 5.000, PHP paketinin
varsayılanlarıdır).

`secrets.token_urlsafe(32)` bir CAPTCHA gizli anahtarı üretir. Bunu
yapılandırmanızda veya ortam değişkenlerinde, her sunucuda aynı olacak şekilde
saklayın.

## Uygulamanızı sarmalayın {#wrap-your-application}

Middleware'i uygulamanızın önüne, en dış katman olarak koyun; böylece gerçek iş
yapan her şeyden (oturumlar, kimlik doğrulama, veritabanı) önce çalışır:

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

[Middleware ve framework'ler](middleware.md) sayfasında her framework için tarif
ve middleware'in engellenen veya doğrulamaya düşen bir ziyaretçiye ne yanıt
verdiği yer alır.

## Bir CDN veya yük dengeleyici arkasında {#behind-a-cdn-or-a-load-balancer}

Bir CDN veya yük dengeleyici arkasında bağlantı ziyaretçiden değil vekil
sunucudan gelir. Shieldon'a bildirilene kadar her ziyaretçi vekil sunucunun
adresine sahip olur: hepsi tek bir sayaç kümesini paylaşır, birkaç yoğun dakika
herkesi doğrulamaya düşürür ve bir yasaklama vekil sunucuya, dolayısıyla her
ziyaretçiye uygulanır. Middleware'i uygulamanızın önüne koymadan önce bunu, ona
verdiğiniz `VisitorFactory` ile yapılandırın:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **Bir uç (edge) arkasında**, `VisitorFactory.for_edge()` istemcinin adresini
  ucun başlığından okur, ancak yalnızca bağlantı ucun yayınladığı IP
  aralıklarından geldiğinde. Uç ile uygulamanız arasında kendi yük
  dengeleyiciniz varsa onu da listeleyin (`proxies=[...]`). Bkz.
  [Bir ucun arkasında istemcinin gerçek IP'si](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- **Kendi yük dengeleyiciniz veya ters vekil sunucunuz arkasında**, onun
  adreslerini `trusted_proxies` içinde listeleyin; Shieldon `X-Forwarded-For`
  başlığını sağdan başlayarak bu adresleri geçecek şekilde tarar.
- **Unix soketi üzerinde nginx arkasında** (`gunicorn --bind unix:...`,
  `uvicorn --uds ...`), sunucu hiçbir istemci adresi görmez ve her istek
  `ValueError` fırlatır. nginx'in istemciyi göndermesini sağlayın
  (`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`) ve
  `VisitorFactory(trust_unix_socket=True)` kullanın; bunu yalnızca sokete
  vekil sunucunuzdan başka hiçbir şey erişemiyorsa yapın.

## Temizliği zamanlayın {#schedule-the-clean-up}

Süresi dolmuş kurallar, eski günlükler ve süresi dolmuş sayaçlar hiçbir zaman
bir istek sırasında değil, zamanlanmış bir işle silinir. Bunu tek bir sunucuda,
örneğin cron ile her gün çalıştırın:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

Bkz. [Yasaklamalar, izinler ve temizlik](actions.md#the-clean-up).

## Shieldon'u güncelledikten sonra {#after-updating-shieldon}

`pip install --upgrade shieldon` sonrasında yeni tablolar ve indeksler için
`SqlSchema(db).create()` komutunu bir kez daha çalıştırın (veya dağıtımınızın
çalıştırmasına izin verin), ardından çalışanlarınızı yeniden başlatın.
[CHANGELOG.md](../../../CHANGELOG.md), sürüm başına değişiklikleri listeler.

## Ayrıca bakınız {#see-also}

- [Nasıl çalışır](how-it-works.md): middleware'in her istekle ne yaptığı.
- [Yapılandırma](configuration.md): her aşamanın seçenekleri.
- [Depolama](storage.md): MySQL, MariaDB ve PostgreSQL.
