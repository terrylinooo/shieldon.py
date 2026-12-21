# Pemblokiran, izin, dan pembersihan

[Semua dokumentasi](README.md)

Apa yang dilakukan administrator (memblokir alamat, mencabut pemblokiran,
mengizinkan alamat, membersihkan apa yang sudah kedaluwarsa) adalah sebuah
*aksi*: kelas kecil yang Anda bangun sekali dengan penyimpanannya dan Anda
panggil dengan nilai dari permintaan. Aksi-aksi ini mengirimkan event untuk
setiap perubahan, sehingga [peringatan](alerts.md), log, dan
[sinkronisasi edge](edge-firewalls.md) ikut mengikutinya. Halaman ini membahas
pemblokiran dan izin, membaca aturan dan log yang tersimpan, serta pembersihan.
Paket PHP menawarkan hal yang sama melalui panel admin, perintah Artisan, dan
REST API-nya; di sini Anda memanggilnya dari view admin, skrip, atau shell
Anda sendiri.

## Pemblokiran dan izin {#bans-and-allows}

```python
from shieldon.actions.allow_ip import AllowIp
from shieldon.actions.ban_ip import BanIp
from shieldon.actions.reset_counters import ResetCounters
from shieldon.actions.revoke_allow import RevokeAllow
from shieldon.actions.unban_ip import UnbanIp
from shieldon.dispatch.event_dispatcher import EventDispatcher

events = EventDispatcher()  # or the one your alerts listen to

BanIp(rules, clock, events)("203.0.113.7")  # for good
BanIp(rules, clock, events)("203.0.113.8", 86400)  # for a day
UnbanIp(rules, events)("203.0.113.8")  # the lifted ban, or None
AllowIp(rules, clock, events)("198.51.100.7")  # skips every later stage
RevokeAllow(rules, events)("198.51.100.7")  # the revoked allow, or None
ResetCounters(pipeline, events)("192.0.2.10")  # the filters start counting over
```

- Pemblokiran menggantikan aturan apa pun yang dimiliki alamat tersebut,
  termasuk izin, dan begitu pula sebaliknya. `UnbanIp` tidak menyentuh izin,
  dan `RevokeAllow` tidak menyentuh pemblokiran.
- Masing-masing memunculkan `ValueError` untuk alamat yang tidak valid, atau
  durasi di luar rentang satu detik hingga seratus tahun (hilangkan durasi
  untuk pemblokiran permanen).
- Pemblokiran manual berarti ditolak, bukan ditantang: CAPTCHA tidak dapat
  mencabutnya. Pemblokiran ini didorong ke [firewall edge](edge-firewalls.md),
  baik dengan maupun tanpa masa kedaluwarsa.
- Setelah `UnbanIp`, filter mungkin masih menantang alamat tersebut karena apa
  yang telah dihitungnya; `ResetCounters` mengulang hitungan tersebut dari
  awal.
- `KeepOffEdge(update)(["198.51.100.7"])` menambahkan alamat ke
  `edge.never_block`, sehingga sinkronisasi edge berikutnya menghapusnya dari
  setiap penyedia sementara firewall tetap memblokirnya.
- `ArrangePipeline` menyimpan urutan tahap yang baru; lihat
  [Komponen aturan](rule-components.md#changing-the-order-at-run-time).

## Aturan yang tersimpan {#the-stored-rules}

Repositori aturan dapat menampilkan daftar isinya, untuk halaman admin milik
Anda sendiri:

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## Mencatat permintaan yang diblokir {#logging-blocked-requests}

Shieldon tidak menulis log dengan sendirinya: `Firewall` mengirimkan
`VisitorBlocked` untuk setiap permintaan yang diblokir, dan Anda yang
menentukan ke mana event itu pergi. Untuk menyimpan log yang sama seperti yang
disimpan paket PHP, di tabel yang sama, tambahkan `LogEntry` ke
`SqlLogRepository`:

```python
from shieldon.events.visitor_blocked import VisitorBlocked
from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

logs = SqlLogRepository(db)


def log_blocked(event: VisitorBlocked) -> None:
    logs.append(LogEntry.from_verdict(event.visitor, event.verdict, event.occurred_at))


events = EventDispatcher({VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

for entry in logs.query(LogQuery(ip="203.0.113.7", limit=20)):
    print(entry.occurred_at, entry.action.value, entry.reason, entry.path)
```

Listener ini berjalan selama permintaan diproses. Saat terjadi serangan, itu
berarti satu penulisan per permintaan yang diblokir; untuk menjauhkannya dari
jalur permintaan, serahkan event tersebut ke antrean atau thread milik Anda
sendiri.

## Pembersihan {#the-clean-up}

Jadwalkan pada satu server, jangan pernah di jalur permintaan:

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None` menyimpan setiap entri log; selain itu nilainya 1 hingga
36.500. Aksi ini mengirimkan `ExpiredPruned`. Dengan beberapa server,
jalankan di satu server saja, atau pasang lock milik Anda sendiri di
sekitarnya; lihat [Berjalan di beberapa server](several-servers.md).

## Event {#events}

Setiap aksi mengirimkan event-nya melalui dispatcher yang Anda berikan:

| Event | Kapan |
|---|---|
| `VisitorBlocked` | Firewall memblokir sebuah permintaan (putusan apa pun selain allow). |
| `IpBanned` | Sebuah alamat diblokir: oleh `BanIp` (`manual` bernilai true), pemblokiran sementara, atau pemblokiran yang diminta oleh suatu tahap. |
| `BanEscalated` | Pemblokiran sementara menjadi permanen ([eskalasi](how-it-works.md#bans)). |
| `IpUnbanned`, `IpAllowed`, `AllowRevoked` | `UnbanIp`, `AllowIp`, `RevokeAllow`. |
| `CaptchaPassed` | Pengunjung menyelesaikan CAPTCHA (`ban_lifted` menyatakan apakah ada pemblokiran yang dicabut). |
| `CountersReset` | `ResetCounters`. |
| `ExpiredPruned` | `PruneExpired`. |
| `SettingsUpdated` | `UpdateSettings` menyimpan atau menghapus pengaturan. |
| `EdgeSynced` | `SyncEdge` dijalankan. |

`shieldon.dispatch.event_dispatcher.EventDispatcher` menerima pemetaan dari
kelas event ke listener, dan menjalankannya secara berurutan. Objek apa pun
yang memiliki `dispatch(event)` juga dapat dipakai sebagai gantinya, misalnya
adaptor ke signal milik framework Anda.

## Lihat juga {#see-also}

- [Peringatan](alerts.md): listener yang mengirim peringatan pemblokiran.
- [fail2ban](fail2ban.md): listener yang menulis pemblokiran permanen ke
  sebuah log.
- [Penyimpanan](storage.md).
