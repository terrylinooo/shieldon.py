# Edge firewall

[Semua dokumentasi](README.md)

Shieldon menentukan siapa yang diblokir; edge firewall (Cloudflare, AWS WAF,
Google Cloud Armor, Azure WAF) dapat menjatuhkan klien tersebut sebelum mereka
mencapai server. Halaman ini membahas apa saja yang dikirim dan yang tidak
pernah dikirim, cara menyiapkan sinkronisasi, penyiapan serta batas
masing-masing penyedia, dan cara membaca alamat asli klien di balik edge.

- [Yang dikirim](#what-is-pushed)
- [Yang tidak pernah dikirim](#what-is-never-pushed)
- [Cara kerja sinkronisasi](#how-the-sync-works)
- [Menyiapkannya](#setting-it-up)
- [Penyedia](#providers)
- [IP klien sebenarnya di balik edge](#the-real-client-ip-behind-an-edge)

## Yang dikirim {#what-is-pushed}

- **Pemblokiran permanen dan pemblokiran manual**: setiap pemblokiran manual
  (dengan atau tanpa masa kedaluwarsa), pemblokiran sementara yang mengalami
  eskalasi menjadi permanen, dan pemblokiran permanen yang diminta oleh sebuah
  stage (milik [honeypot](honeypot.md), milik
  [pemeriksaan pemindai](scanner-probes.md), dengan `ban_seconds=None`).
  Pemblokiran yang diminta oleh stage dengan masa kedaluwarsa tidak dikirim:
  hal itu akan membuat daftar edge sering berubah-ubah dan dapat mendorong
  pemblokiran manual melewati batas kapasitas.
- **Pemblokiran sementara tetap berada di aplikasi.** Firewall menantang
  pengunjung tersebut, dan menyelesaikan CAPTCHA akan mencabut pemblokiran, hal
  yang tidak pernah bisa dilakukan klien jika sudah dijatuhkan di edge.
- **Pemblokiran manual didahulukan, lalu yang terbaru, hingga batas kapasitas**
  (`max_entries`, bawaannya 1.000), sehingga pemblokiran otomatis tidak pernah
  menggantikan pemblokiran manual. Pemblokiran lama di luar batas tetap berada
  di firewall aplikasi, yang masih tetap menolaknya. Pastikan batas kapasitas
  ini berada di bawah batas penyedia (lihat masing-masing
  [penyedia](#providers)).

`DesiredBlocklist.pushes(rule)` adalah pengujinya: ia menyatakan apakah suatu
aturan yang tersimpan termasuk yang dikirim oleh sinkronisasi.

## Yang tidak pernah dikirim {#what-is-never-pushed}

Sebuah entri tidak pernah dikirim jika berbagi alamat dengan:

- rentang tujuan khusus: ruang privat, loopback, link-local, CGNAT,
  dokumentasi, benchmarking, multicast, dan ruang cadangan;
- `never_block`: alamat dan rentang yang Anda cantumkan, seperti alamat server
  itu sendiri, load balancer-nya, dan jaringan kantor;
- `allowed`: daftar izin (allow list) IP yang dipakai `IpRule` Anda;
- crawler yang diverifikasi oleh `TrustedBotRule`, bila Anda meneruskan
  `is_verified` miliknya sebagai `is_trusted_bot`.

## Cara kerja sinkronisasi {#how-the-sync-works}

Setiap proses membaca daftar milik penyedia, membandingkannya dengan
pemblokiran yang seharusnya ada di sana, lalu menerapkan selisihnya, dengan
penghapusan lebih dulu, sehingga pemblokiran yang dicabut atau kedaluwarsa
keluar dari daftar, dan proses yang gagal, gangguan pada penyedia, atau
suntingan manual akan diperbaiki pada proses berikutnya. Shieldon menghapus apa
pun yang bukan ditaruh olehnya, sehingga **berikan Shieldon daftar tersendiri**,
yang diblokir oleh satu aturan WAF. Tidak perlu cloud SDK: setiap penyedia
dihubungi melalui HTTP client dari pustaka standar, permintaan AWS ditandatangani
dengan Signature Version 4, dan kunci akun layanan (service account) Google
dengan penanda tangan RSA bawaan. Tidak ada bagian proses ini yang berjalan di
jalur permintaan, sehingga gangguan di edge tidak pernah memperlambat situs
Anda.

## Menyiapkannya {#setting-it-up}

Jalankan sinkronisasi dari cron, misalnya setiap lima menit, pada satu server,
dengan store aturan yang sama seperti aplikasi Anda:

```python
import os
import sys

from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient

http = UrllibEdgeHttp(UrllibClient(timeout=10))

sync = EdgeSync(
    DesiredBlocklist(
        rules,
        # Never pushed: your own servers and load balancers, and the list IpRule allows.
        EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config.IP_ALLOW),
        max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
    ),
    EdgeProviders.from_settings(
        http,
        {
            "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN"),
            "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID"),
            "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID"),
        },
    ),
)

# python shieldon_edge.py --dry-run shows the difference and changes nothing.
for result in sync.run(dry_run="--dry-run" in sys.argv).values():
    print(result.summary())
```

- `EdgeProviders.from_settings()` membangun penyedia untuk setiap kumpulan
  pengaturan yang lengkap, dan melewatkan penyedia yang pengaturannya kosong
  atau tidak ada. Penyedia yang diisi tetapi salah format akan dilewatkan dan
  dilaporkan (sebuah `InvalidEdgeSetting` yang menyebutkan kunci yang
  bermasalah, ke callable `report` miliknya atau ke logger `shieldon.edge`),
  sedangkan penyedia lainnya tetap disinkronkan. Kunci tiap penyedia
  tercantum di bawah [Penyedia](#providers).
- `run()` tidak pernah melempar exception karena suatu penyedia: setiap hasil
  menyatakan apa yang berubah (`added`, `removed`, `held`, `excluded`,
  `over_cap`) dan, jika gagal, alasannya (`error`), dengan kredensial yang
  disamarkan; `summary()` berupa satu baris.
- Jalankan satu sinkronisasi dalam satu waktu per daftar: pegang kunci (lock)
  milik Anda sendiri jika dua server bisa menjalankannya bersamaan.
- Agar pemblokiran sampai di edge lebih cepat dari proses berikutnya,
  jalankan juga sinkronisasi setelah pemblokiran terjadi, dari sebuah thread
  atau task queue Anda, jangan pernah di dalam permintaan.

### Menyimpan setiap proses {#keeping-each-run}

`SyncEdge` menjalankan `EdgeSync` yang sama dan menyimpan setiap proses di
sebuah `EdgeStateRepository` (`SqlEdgeStateRepository`), untuk health check
atau halaman admin buatan Anda sendiri; ia memicu event `EdgeSynced`:

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

Dry run tidak mengubah dan tidak mencatat apa pun. Pengaturan runtime
`edge.drivers`, `edge.max_entries`, `edge.never_block`, `edge.dry_run`,
`edge.skip_trusted_bots`, dan `edge.providers.<provider>.<field>` (kolom-kolom
di bawah, dengan kredensial yang disegel; lihat
[Konfigurasi](configuration.md#credentials)) menyimpan pilihan yang sama,
seandainya Anda mengizinkan administrator mengubahnya.

## Penyedia {#providers}

Nama penyedianya adalah `cloudflare`, `aws`, `google`, dan `azure`. Setiap
bagian menjelaskan penyiapan dengan izin paling minimal, pengaturan yang dibaca
`EdgeProviders.from_settings()`, dan batas yang harus dipatuhi `max_entries`.

### Cloudflare {#cloudflare}

Satu **daftar IP** tingkat akun, yang dipakai oleh satu **aturan kustom WAF** di
setiap zona yang harus menjatuhkan klien tersebut.

1. Buat daftar kustom bertipe IP di akun Anda (Manage Account >
   Configurations > Lists), misalnya `shieldon_bans`. Jangan gunakan untuk hal
   lain: sinkronisasi menghapus apa pun yang tidak ditaruh olehnya.
2. Tambahkan aturan kustom WAF ke zona, ekspresi `ip.src in $shieldon_bans`,
   aksi Block
   ([menggunakan daftar dalam ekspresi](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)).
3. Buat token API dengan satu izin saja, **Account Filter Lists Edit**, untuk
   akun tersebut.
4. Atur `cloudflare_api_token`, `cloudflare_account_id`, dan
   `cloudflare_list_id` (masing-masing 32 karakter heksadesimal untuk ID-nya;
   ID daftar ada di URL daftar pada dasbor).

Batas ([daftar kustom](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)):

- Daftar IP menerima alamat dan rentang IPv4 dari /8 hingga /32 serta alamat
  dan rentang IPv6 dari /12 hingga /128; yang lebih lebar ditolak.
- Item daftar di seluruh daftar kustom: 10.000 pada paket Free, Pro, dan
  Business, 500.000 pada Enterprise; satu daftar kustom pada Free. Atur
  `max_entries` di bawah batas paket Anda dikurangi item yang ada di daftar
  lain.
- Maksimal 1.000.000 perubahan item, dan maksimal 30.000 permintaan API yang
  mengubah item, dalam 12 jam. Setiap batch adalah satu permintaan; dengan
  batch bawaan 1.000 dan proses setiap lima menit, kedua batas tersebut masih
  jauh.

### AWS WAF {#aws-waf}

Dua **IP set**, satu `IPV4` dan satu `IPV6` (satu IP set hanya menampung satu
versi alamat), masing-masing dirujuk oleh pernyataan referensi IP set di dalam
aturan Block pada web ACL. Satu penyedia mengelola keduanya; jika hanya
diberikan satu set, pemblokiran versi lainnya akan dilewati sebagai tidak
didukung.

1. Buat IP set di Region milik web ACL (untuk CloudFront, cakupan `CLOUDFRONT`
   di `us-east-1`), misalnya `shieldon-v4` (IPv4) dan `shieldon-v6` (IPv6),
   dalam keadaan kosong. Jangan gunakan untuk hal lain.
2. Tambahkan aturan ke web ACL: kecocokan "IP set" pada masing-masing set, aksi
   Block (atau satu aturan dengan pernyataan OR atas keduanya).
3. Buat identitas IAM untuk sinkronisasi dengan kebijakan ini saja (kedua ARN
   ada di halaman masing-masing IP set):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": ["wafv2:GetIPSet", "wafv2:UpdateIPSet"],
       "Resource": [
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v4/a1b2c3d4-...",
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v6/a1b2c3d4-..."
       ]
     }]
   }
   ```

   Dengan `aws_scope` `CLOUDFRONT`, set bersifat global, sehingga ARN-nya
   berbunyi `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...`.
4. Atur `aws_access_key_id`, `aws_secret_access_key`, `aws_region`,
   `aws_ipv4_set_name` beserta `aws_ipv4_set_id`, `aws_ipv6_set_name` beserta
   `aws_ipv6_set_id`, dan `aws_scope` (`REGIONAL`, bawaan, atau
   `CLOUDFRONT`). Dengan kredensial sementara, sertakan juga
   `aws_session_token`; kredensial ini kedaluwarsa, sehingga apa pun yang
   menjalankan sinkronisasi harus menyegarkannya.

Region komersial dan GovCloud (`us-gov-*`) didukung; Region Tiongkok (`cn-*`)
dan terisolasi (`*-iso*-*`) ditolak sebagai galat pengaturan `aws_region`.
Alamat dikirim dalam notasi CIDR (`192.0.2.44/32`).

Batas ([kuota AWS WAF](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)):
10.000 alamat dalam notasi CIDR per IP set (tetap; penyedia menolak menulis
lebih dari itu, jadi jaga `max_entries` di dalam batas 10.000 per versi);
bawaannya 100 IP set per akun dan Region; satu panggilan per detik ke aksi
Update dan lima per detik ke aksi Get, per akun dan Region, yang dengan batch
10.000 membuat proses berjalan jauh di bawah batas tersebut.

### Google Cloud Armor {#google-cloud-armor}

Aturan kebijakan keamanan Cloud Armor hanya menampung sepuluh rentang,
sehingga pemblokiran dikirim ke **grup alamat (address groups)** Network
Security yang dirujuk oleh satu aturan deny. Satu grup bersifat IPv4 atau IPv6,
ditetapkan saat pembuatan, begitu pula kapasitasnya, sehingga penyedia
mengelola dua grup, satu per versi (salah satunya boleh tidak disertakan). Grup
alamat memerlukan **Cloud Armor Enterprise** dan hanya bekerja dengan kebijakan
keamanan backend global.

1. Aktifkan Network Security API (`networksecurity.googleapis.com`).
2. Buat grupnya, misalnya:

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. Tambahkan aturan deny ke kebijakan keamanan backend, ekspresi
   `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)`.
4. Buat akun layanan beserta kunci JSON untuknya, lalu berikan peran kustom
   pada proyek tersebut dengan izin `networksecurity.addressGroups.get`,
   `networksecurity.addressGroups.update`, dan
   `networksecurity.operations.get` saja. Peran bawaan Compute Network Admin
   juga bisa digunakan, tetapi memberikan izin yang jauh lebih luas.
5. Atur `google_credentials` (JSON kunci itu sendiri, atau jalur berkas yang
   menyimpannya, yang hanya dapat dibaca oleh proses sinkronisasi),
   `google_ipv4_group` dan/atau `google_ipv6_group`, serta secara opsional
   `google_project_id` (bawaannya `project_id` milik kunci) dan
   `google_location` (`global`).

Batas ([kuota](https://docs.cloud.google.com/armor/quotas)): satu grup menampung
hingga kapasitas yang ditetapkan saat pembuatannya, maksimal 150.000 rentang
IPv4 atau 50.000 rentang IPv6; satu panggilan mengubah maksimal 50.000 rentang
IPv4 atau 20.000 rentang IPv6. Jaga `max_entries` di dalam kapasitas grup; jika
melebihi, Google menolak perubahan tersebut dan hasilnya akan melaporkannya.

### Azure WAF {#azure-waf}

Aturan kustom dengan kondisi `IPMatch` di dalam kebijakan WAF **Front Door**
atau **Application Gateway**. Penyedia mengelola aturan bernama `{prefix}1`,
`{prefix}2`, ... (`ShieldonBans1`, ... secara bawaan) dengan prioritas mulai
dari `azure_first_priority` ke atas (bawaannya 90 hingga 99), dan membiarkan
setiap aturan serta pengaturan kebijakan lain sebagaimana dibacanya. Satu
aturan menampung maksimal 600 rentang, sehingga pemblokiran dipecah ke beberapa
aturan sesuai kebutuhan, hingga `azure_max_rules` (bawaannya 10).

1. Buat (atau pilih) kebijakan WAF yang terhubung dengan endpoint Front Door
   atau Application Gateway. Biarkan prioritas `azure_first_priority` hingga
   `azure_first_priority + azure_max_rules - 1` tetap kosong: sinkronisasi
   menolak berjalan jika ada aturan lain yang memakai salah satunya.
2. Daftarkan aplikasi di Entra ID, buat client secret untuknya, dan berikan
   service principal-nya, khusus pada kebijakan tersebut, peran kustom dengan:
   - Front Door: `Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read`
     dan `/write`;
   - Application Gateway: `Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read`
     dan `/write`.
3. Atur `azure_tenant_id`, `azure_client_id`, `azure_client_secret`,
   `azure_subscription_id`, `azure_resource_group`, `azure_policy_name`,
   `azure_policy_type` (`front_door`, bawaan, atau `application_gateway`),
   serta secara opsional `azure_rule_prefix`, `azure_first_priority`,
   `azure_max_rules`, `azure_values_per_rule`, `azure_match_variable`, dan
   `azure_ipv6` (di bawah).

Alamat yang dibandingkan oleh aturan:

- Front Door memiliki `SocketAddr`, alamat yang terhubung ke Front Door, dan
  `RemoteAddr`, alamat klien asli, biasanya dari `X-Forwarded-For`, yang dapat
  ditulis oleh klien. Secara bawaan penyedia menggunakan `SocketAddr`, yang
  tidak dapat diubah oleh klien yang diblokir. `azure_match_variable` harus
  selaras dengan header tempat Shieldon membaca IP klien: dengan `SocketAddr`,
  baca `X-Azure-SocketIP` (yang dibaca oleh
  `VisitorFactory.for_edge(TrustedEdge.AZURE)`), jangan pernah
  `X-Azure-ClientIP`, jika tidak Shieldon akan memblokir alamat yang ditulis
  klien sementara aturan edge membandingkan alamat lain. Gunakan `RemoteAddr`
  hanya bila ada proxy tepercaya di depan Front Door dan Shieldon membaca
  alamat yang diteruskannya.
- Aturan Application Gateway membandingkan `RemoteAddr`, alamat koneksi, dan
  `IPMatch`-nya hanya menerima IPv4; pemblokiran IPv6 dilewati sebagai tidak
  didukung.
- Referensi Front Door tidak menyebutkan apakah `IPMatch` menerima IPv6,
  sehingga pemblokiran IPv6 di sana juga dilewati kecuali `azure_ipv6` disetel;
  uji terlebih dahulu pada kebijakan Anda sebelum mengaktifkannya, karena
  penulisan yang ditolak juga menghentikan pemblokiran IPv4.

Batas: 100 aturan kustom per kebijakan pada keduanya, berbagi dengan aturan
milik Anda sendiri; 600 rentang IP per aturan kustom (Front Door) dan 540 per
kondisi kecocokan di Application Gateway (600 dengan CRS 3.2 atau DRS).
`azure_values_per_rule` bawaannya adalah 600 di Front Door dan 540 di
Application Gateway (maksimal 600), dan prioritas Application Gateway berjalan
dari 1 hingga 100. Penyedia menolak menulis lebih dari `azure_max_rules` x
`azure_values_per_rule` entri (bawaannya 6.000 atau 5.400); jaga `max_entries`
di dalamnya.

## IP klien sebenarnya di balik edge {#the-real-client-ip-behind-an-edge}

Di balik edge, koneksi datang dari edge: setiap pemblokiran akan jatuh pada
alamat milik edge. Bangun visitor dengan `VisitorFactory.for_edge()` lalu
teruskan ke middleware. Shieldon kemudian membaca klien dari header milik edge
hanya bila koneksi datang dari rentang resmi milik edge (atau dari `proxies`
yang Anda cantumkan, seperti load balancer milik Anda sendiri di antara edge
dan server), dengan menelusuri `X-Forwarded-For` dari kanan. Satu edge dalam
satu waktu: tiap edge mengirim header yang berbeda.

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware

visitors = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=["10.0.0.0/8"])
app = AsgiMiddleware(app, guard, visitors)

# With ranges refreshed into a directory of your own (below):
visitors = VisitorFactory.for_edge(
    TrustedEdge.CLOUDFLARE, EdgeRanges.load(TrustedEdge.CLOUDFLARE, "/var/lib/myapp/edge-ranges")
)
```

| Edge | Header | Rentang yang dipercaya |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | Rentang IP Cloudflare |
| `TrustedEdge.AWS` | `X-Forwarded-For` | Server CloudFront yang menghadap origin (`CLOUDFRONT_ORIGIN_FACING`) |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`, dikurangi alamat load balancer itu sendiri | `130.211.0.0/22`, `35.191.0.0/16`, `2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | Tag layanan `AzureFrontDoor.Backend` |

- Load balancer Google menambahkan `client, load-balancer` ke
  `X-Forwarded-For`, sehingga factory melewati satu entri setelah setiap hop
  dari rentang Google, dan hanya saat itu.
- `X-Azure-SocketIP` adalah alamat yang dibandingkan aturan `SocketAddr` milik
  Front Door; `X-Azure-ClientIP` yang bisa ditulis klien tidak pernah dibaca.
- AWS Application Load Balancer tidak memiliki rentang yang dipublikasikan:
  tambahkan subnet-nya ke `proxies`. Di balik CloudFront dan ALB sekaligus,
  factory mempercayai keduanya.
- Rentang tersebut disertakan bersama Shieldon, lengkap dengan tanggal
  publikasinya, dan tidak pernah diambil saat ada permintaan. Untuk memakai
  yang lebih baru, ambil daftar milik Cloudflare atau AWS
  (`EdgeRanges.SOURCES`) dari job mingguan, urai dengan
  `EdgeRanges.parse(edge, body)`, lalu simpan dengan
  `EdgeRanges.write(edge, ranges, updated, source, directory)`; berkas tag
  layanan Azure berpindah setiap minggu dan diunduh secara manual
  (`EdgeRanges.AZURE_DOWNLOAD`). `EdgeRanges.load(edge, directory)`
  mengutamakan berkas tersebut dibanding data bawaan paket. Google hanya
  mendokumentasikan rentangnya dalam teks biasa, sehingga nilainya berubah
  mengikuti rilis Shieldon.

```python
from datetime import UTC, datetime

from shieldon.http_client.message import HttpRequest

edge = TrustedEdge.CLOUDFLARE
response = UrllibClient(timeout=10).send(HttpRequest("GET", EdgeRanges.SOURCES[edge.value]))
ranges = EdgeRanges.parse(edge, response.body.decode())
EdgeRanges.write(
    edge, ranges, datetime.now(UTC).date().isoformat(), EdgeRanges.SOURCES[edge.value], "/var/lib/myapp/edge-ranges"
)
```

Header milik edge hanya berlaku untuk `Visitor` milik Shieldon sendiri:
konfigurasikan juga penanganan proxy pada framework Anda (`ProxyFix` milik
Werkzeug, `SECURE_PROXY_SSL_HEADER` milik Django, `--forwarded-allow-ips`
milik Uvicorn) untuk bagian aplikasi lainnya. Jika ada load balancer di antara
edge dan aplikasi Anda, lihat
[Menjalankan di beberapa server](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge).

## Lihat juga {#see-also}

- [fail2ban](fail2ban.md): pemblokiran pada satu server yang diakses langsung,
  tanpa edge.
- [Pemblokiran, pengizinan, dan pembersihan](actions.md): pemblokiran yang
  dikirim.
