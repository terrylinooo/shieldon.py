# Pemblokiran di server dengan fail2ban

[Semua dokumentasi](README.md)

Shieldon tidak mengubah firewall milik server sendiri (iptables, nftables).
Halaman ini menunjukkan cara agar satu server yang diakses langsung oleh
pengunjung tetap dapat menjatuhkan alamat yang diblokir sebelum mencapai
Python: listener buatan Anda menulis setiap pemblokiran permanen ke sebuah log,
dan [fail2ban](https://github.com/fail2ban/fail2ban) membacanya.

## Kapan menggunakannya {#when-to-use-it}

Mengubah firewall server memerlukan akses root, yang tidak boleh dimiliki
aplikasi web Anda, dan di balik CDN, load balancer, atau reverse proxy, server
hanya melihat alamat proxy tersebut, sehingga pemblokiran di sana akan
memblokir proxy, dan bersamanya seluruh pengunjung. Di balik edge, gunakan
[Edge firewall](edge-firewalls.md) sebagai gantinya.

fail2ban berjalan sebagai root secara terpisah dan membaca sebuah log. Tulis
satu baris per pemblokiran permanen ke log tersendiri. Pemblokiran sementara
sengaja tidak disertakan: menyelesaikan CAPTCHA akan mencabutnya, hal yang
tidak akan pernah bisa dilakukan jika koneksi sudah dijatuhkan.

## Menulis pemblokiran ke log {#write-the-bans-to-a-log}

Dengarkan `IpBanned` dan `BanEscalated` menggunakan `logging` dari pustaka
standar, pada dispatcher yang Anda berikan ke `Firewall` dan ke action:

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

`DesiredBlocklist.pushes()` adalah pengujian yang dipakai oleh
[sinkronisasi edge](edge-firewalls.md#what-is-pushed): metode ini meloloskan
pemblokiran manual serta pemblokiran yang diminta oleh stage tanpa masa
kedaluwarsa, dan mengecualikan pemblokiran sementara serta pemblokiran dari
stage yang kedaluwarsa sendiri, seperti pemblokiran satu hari milik
[honeypot](honeypot.md) dan [pemeriksaan pemindai](scanner-probes.md). Tanpa
itu, pemblokiran tersebut akan berlangsung selama `bantime` fail2ban (satu
minggu pada contoh di bawah), bukan satu hari. Pemblokiran yang mengalami
eskalasi datang sebagai `BanEscalated`. Berikan dispatcher yang sama kepada
`BanIp` agar pemblokiran manual juga ikut ditulis.

Setiap pemblokiran menulis baris seperti
`[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7`, dalam waktu lokal
server.

## Mengonfigurasi fail2ban {#configure-fail2ban}

Di server, buat `/etc/fail2ban/filter.d/shieldon.conf`:

```ini
[Definition]
failregex = ^\s*WARNING: Shieldon ban <HOST>\s*$
datepattern = ^\[%%Y-%%m-%%d %%H:%%M:%%S\]
```

dan `/etc/fail2ban/jail.d/shieldon.local`:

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

- `logging` menulis waktu dalam zona waktu lokal server, yang diasumsikan oleh
  fail2ban; jika aplikasi Anda berjalan di zona lain, tambahkan `logtimezone`.
- `backend = auto` membaca berkas secara langsung; pada distribusi yang
  bawaannya `systemd`, tanpanya jail tidak pernah melihat log tersebut.
- `maxretry = 1`: satu baris berarti satu pemblokiran. `bantime` adalah milik
  fail2ban sendiri: masa kedaluwarsa yang disetel di Shieldon tidak diteruskan,
  dan mencabut pemblokiran di Shieldon tidak mencabutnya di fail2ban. Cabut di
  sana juga: `sudo fail2ban-client set shieldon unbanip 203.0.113.7`.
- Masukkan alamat Anda sendiri dan alamat layanan pemantauan Anda ke dalam
  `ignoreip`.
- Periksa filter dengan
  `fail2ban-regex /var/log/myapp/fail2ban.log shieldon` dan periksa
  konfigurasi dengan `sudo fail2ban-client --test`.

## Lihat juga {#see-also}

- [Edge firewall](edge-firewalls.md): pemblokiran yang sama dikirim ke CDN atau
  WAF cloud.
- [Pemblokiran, pengizinan, dan pembersihan](actions.md#events): event yang
  dikirimkan oleh Shieldon.
