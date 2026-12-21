# Shieldon for Python dokümantasyonu

Bu kılavuzlar, ASGI ve WSGI middleware'i ile her Python web uygulaması için
bir web uygulaması güvenlik duvarı olan Shieldon for Python'un kurulumunu,
yapılandırmasını ve çalıştırılmasını anlatır. [Kurulum](installation.md) ve
[Nasıl çalışır](how-it-works.md) sayfalarıyla başlayın; geri kalanı herhangi bir
sırayla okunabilir. Projenin ana sayfası [README](../../../README.md) dosyasıdır.

Bu paket, PHP paketi olan [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core'un aynı algılama kuralları, varsayılanlar, saklanan tablolar ve veri
biçimleriyle yapılmış Python sürümüdür. PHP paketinin Laravel sayfalarının
(yönetim paneli, REST API, MCP sunucusu, Artisan komutları) Python'da bir
karşılığı yoktur: burada güvenlik duvarını kodla bağlarsınız ve çalışma
zamanında [eylemler](actions.md) ve [çalışma zamanı ayarları](configuration.md#run-time-settings)
ile değiştirirsiniz.

## Başlarken {#getting-started}

| Belge | Neleri kapsar |
|---|---|
| [Kurulum](installation.md) | Gereksinimler, paket, tablolar, güvenlik duvarını oluşturma, bir CDN veya yük dengeleyici arkasında istemcinin adresi, zamanlanmış temizlik, Shieldon'u güncelleme. |
| [Nasıl çalışır](how-it-works.md) | Terimler, katmanlar, denetim hattı, kararlar, kurallar, filtreler ve yasaklamalar. |
| [Yapılandırma](configuration.md) | Her aşamanın seçenekleri, çalışma zamanı ayarları ve ziyaretçilerin gördüğü sayfalar. |
| [Middleware ve framework'ler](middleware.md) | ASGI ve WSGI middleware'inin ne yanıt verdiği ile Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon, Pyramid, Bottle, Sanic ve aiohttp için tarifler. |

## Koruma {#protection}

| Belge | Neleri kapsar |
|---|---|
| [Kural bileşenleri](rule-components.md) | Aşamaları sıralama ve açıp kapatma, sıra denetimi, veriden oluşturulan bileşenler, bir isteği deneme. |
| [Honeypot](honeypot.md) | JavaScript kodunuzda gizlenen ve bunlardan birini isteyen herkesi yasaklayan tuzak URL'ler. |
| [Tarayıcı yoklamaları](scanner-probes.md) | Zafiyet tarayıcılarının denediği yolları reddetme ve denemeye devam edenleri yasaklama. |
| [Başka siteler için yapılan istekleri yasaklama](cross-site-bans.md) | Bir tarayıcının başka bir site için yaptığı isteğin neden varsayılan olarak yasaklanmadığı ve onu yasaklayan anahtar. |
| [JavaScript çerezi](javascript-cookie.md) | JavaScript çalıştırmayan istemcilere doğrulama sunma ve AJAX ile API istemcilerini çalışır durumda tutma. |
| [CAPTCHA sürücüleri](captcha.md) | Görsel, iş kanıtı (proof of work), kaydırmalı bulmaca, reCAPTCHA ve Turnstile: her birinin neyi kanıtladığı ve maliyeti. |

## Operasyonlar {#operations}

| Belge | Neleri kapsar |
|---|---|
| [Yasaklamalar, izinler ve temizlik](actions.md) | Kodunuzdan adresleri yasaklama ve izin verme, süresi dolanları ayıklama. |
| [Depolama](storage.md) | SQLite, MySQL, MariaDB veya PostgreSQL üzerindeki SQL depoları, sayaç depoları ve tablolar. |
| [Uyarılar](alerts.md) | Slack, Discord ve Telegram üzerinden yasaklama uyarıları ve sel (flood) koruması. |
| [Uç güvenlik duvarları](edge-firewalls.md) | Kalıcı yasaklamaları Cloudflare, AWS WAF, Google Cloud Armor veya Azure WAF'a gönderme ve bir ucun arkasında istemcinin adresini okuma. |
| [fail2ban ile sunucuda engelleme](fail2ban.md) | Doğrudan erişilen tek bir sunucuda yasaklı adresleri düşürme. |
| [Birden fazla sunucuda çalıştırma](several-servers.md) | Hangi durumun nerede tutulduğu ve her sunucunun neyi paylaşması gerektiği. |
| [Bilinen sınırlamalar](known-limitations.md) | Bilinmesi gereken ödünleşimler. |

## Genişletme {#extending}

| Belge | Neleri kapsar |
|---|---|
| [Genişletme](extending.md) | Kendi aşamalarınız, CAPTCHA sürücüleriniz, depolarınız ve ayarlarınız. |

## Katkıda bulunanlar için {#for-contributors}

[PORTING.md](../../../PORTING.md), bu sürümün PHP kaynağını nasıl izlediğini
açıklar ve bilinçli olarak yapılan her farkı listeler.
[CHANGELOG.md](../../../CHANGELOG.md), sürüm başına değişiklikleri listeler.
