# fail2ban ile sunucuda engelleme

[Tüm dokümantasyon](README.md)

Shieldon, sunucunun kendi güvenlik duvarını (iptables, nftables)
değiştirmez. Bu sayfa, ziyaretçilerin doğrudan eriştiği tek bir sunucunun
yasaklanmış adresleri Python'a ulaşmadan önce nasıl yine de
düşürebileceğini gösterir: sizin yazdığınız bir dinleyici her kalıcı
yasaklamayı bir günlüğe yazar ve
[fail2ban](https://github.com/fail2ban/fail2ban) bu günlüğü okur.

## Ne zaman kullanılır {#when-to-use-it}

Sunucunun güvenlik duvarını değiştirmek root yetkisi gerektirir; web
uygulamanız ise bu yetkiye asla sahip olmamalıdır. Ayrıca bir CDN, yük
dengeleyici veya ters proxy arkasında sunucu yalnızca proxy'nin adresini
görür; dolayısıyla orada yapılan bir yasaklama proxy'yi ve onunla birlikte
her ziyaretçiyi engeller. Bir uç arkasındaysanız bunun yerine
[Uç güvenlik duvarları](edge-firewalls.md) sayfasını kullanın.

fail2ban kendi başına root olarak çalışır ve bir günlük okur. Her kalıcı
yasaklama için, yalnızca bu amaca ayrılmış bir günlüğe bir satır yazın.
Geçici yasaklamalar bilerek dışarıda bırakılır: CAPTCHA'yı çözmek onları
kaldırır, düşürülmüş bir bağlantı ise bunu hiçbir zaman yapamaz.

## Yasaklamaları bir günlüğe yazın {#write-the-bans-to-a-log}

`Firewall` ve eylemlere verdiğiniz dağıtıcı (dispatcher) üzerinde, standart
kütüphanenin `logging` modülüyle `IpBanned` ve `BanEscalated` olaylarını
dinleyin:

```python
import logging

from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned

fail2ban = logging.getLogger("shieldon.fail2ban")
fail2ban.propagate = False
handler = logging.FileHandler("/var/log/myapp/fail2ban.log")
handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s: %(message)s", "%Y-%m-%d %H:%M:%S"))
fail2ban.addHandler(handler)
fail2ban.setLevel(logging.INFO)


def on_ban(event: IpBanned) -> None:
    if DesiredBlocklist.pushes(event.rule):
        fail2ban.warning("Shieldon ban %s", event.rule.ip)


def on_escalation(event: BanEscalated) -> None:
    fail2ban.warning("Shieldon ban %s", event.visitor.ip)


events = EventDispatcher({IpBanned: [on_ban], BanEscalated: [on_escalation]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))
```

`DesiredBlocklist.pushes()`, [uç senkronizasyonunun](edge-firewalls.md#what-is-pushed)
kullandığı testtir: manuel yasaklamaları ve bir aşamanın süresiz olarak
istediği yasaklamaları geçirir; geçici yasaklamaları ve bir aşamanın
kendiliğinden süresi dolan yasaklamalarını, örneğin
[honeypot](honeypot.md) ve [tarayıcı yoklamaları](scanner-probes.md)
aşamalarının bir günlük yasaklamalarını dışarıda bırakır. Aksi halde
bunlar bir gün yerine fail2ban'ın `bantime` süresi kadar (aşağıda bir
hafta) sürerdi. Yükseltilmiş bir yasaklama `BanEscalated` olarak gelir.
Manuel yasaklamaların da yazılması için `BanIp` eylemine aynı dağıtıcıyı
verin.

Her yasaklama, sunucunun yerel saatiyle
`[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7` gibi bir satır
yazar.

## fail2ban'ı yapılandırın {#configure-fail2ban}

Sunucuda `/etc/fail2ban/filter.d/shieldon.conf`:

```ini
[Definition]
failregex = ^\s*WARNING: Shieldon ban <HOST>\s*$
datepattern = ^\[%%Y-%%m-%%d %%H:%%M:%%S\]
```

ve `/etc/fail2ban/jail.d/shieldon.local`:

```ini
[shieldon]
enabled     = true
filter      = shieldon
logpath     = /var/log/myapp/fail2ban.log
backend     = auto
maxretry    = 1
bantime     = 1w
port        = http,https
banaction   = nftables-multiport
ignoreip    = 127.0.0.1/8 ::1
```

- `logging`, zamanları fail2ban'ın varsaydığı gibi sunucunun yerel saat
  diliminde yazar; uygulamanız başka bir saat diliminde çalışıyorsa
  `logtimezone` ekleyin.
- `backend = auto` dosyayı okur; varsayılanın `systemd` olduğu
  dağıtımlarda bu ayar olmadan jail günlüğü hiçbir zaman görmez.
- `maxretry = 1`: bir satır bir yasaklamadır. `bantime` fail2ban'ın
  kendisine aittir: Shieldon'da belirlenen bir son kullanma süresi
  aktarılmaz ve Shieldon'da bir yasaklamayı kaldırmak onu fail2ban'da
  kaldırmaz. Orada da kaldırın:
  `sudo fail2ban-client set shieldon unbanip 203.0.113.7`.
- Kendi adreslerinizi ve izleme sisteminizin adreslerini `ignoreip`
  içine koyun.
- Filtreyi `fail2ban-regex /var/log/myapp/fail2ban.log shieldon` ile,
  kurulumu ise `sudo fail2ban-client --test` ile denetleyin.

## Ayrıca bakınız {#see-also}

- [Uç güvenlik duvarları](edge-firewalls.md): aynı yasaklamaların bir CDN'e
  veya bir bulut WAF'ına gönderilmesi.
- [Yasaklamalar, izinler ve temizlik](actions.md#events): Shieldon'un
  yayımladığı olaylar.
