# Komponen aturan

[Semua dokumentasi](README.md)

Pada paket PHP, halaman Rule components di panel admin mengatur urutan
tahap inspeksi, mengaktifkan dan menonaktifkannya, serta membangun komponen
baru tanpa kode. Port Python tidak memiliki panel, tetapi menyediakan setiap
bagian yang menjadi fondasi halaman tersebut, sehingga Anda dapat
menawarkan hal yang sama kepada administrator Anda sendiri atau tetap
mengaturnya di kode. Halaman ini membahas asal urutan tahap, pengecekan
urutan yang menilai sebuah urutan, mengubah urutan saat runtime, komponen
yang dibangun dari data, dan uji coba (*dry run*) untuk menguji permintaan
terhadap alur inspeksi. Untuk tahap-tahapnya sendiri, lihat
[Cara kerja](how-it-works.md).

## Dari mana urutan berasal {#where-the-order-comes-from}

Alur inspeksi yang paling sederhana adalah daftar yang Anda berikan ke
`InspectionPipeline`: tahap-tahapnya berjalan sesuai urutan tersebut, dan
tahap yang tidak Anda masukkan tidak memakan biaya apa pun. Agar urutannya
dapat berubah tanpa deploy, gambarkan alur inspeksi sebagai
`PipelineLayout`: tahap yang Anda konfigurasi, tahap milik Shieldon sendiri
(`BuiltinStages.CLASSES`), dan komponen Anda, beserta apa yang disimpan di
atasnya dalam tiga pengaturan runtime:

- `pipeline.order`: urutan tahap, disimpan hanya jika sudah berbeda dari
  bawaan.
- `pipeline.enabled` dan `pipeline.disabled`: tahap yang dinyalakan atau
  dimatikan relatif terhadap bawaannya. Tahap yang tidak pernah diubah
  sakelarnya tetap mengikuti konfigurasi.

Ketiganya digabungkan dengan konfigurasi setiap kali Anda menyusun layout:

- Jika belum ada yang disimpan, tahap yang dikonfigurasi berjalan sesuai
  urutannya. Tahap milik Shieldon yang tidak tercantum dalam konfigurasi
  juga ikut dicantumkan, dalam keadaan nonaktif, setelah tahap bawaan
  sebelumnya pada urutan bawaan; komponen ditempatkan sebelum filter
  pertama, dalam keadaan nonaktif.
- Urutan yang sudah disimpan tetap dipertahankan. Tahap yang ditambahkan
  setelahnya (class yang ditambahkan ke konfigurasi, komponen baru)
  ditempatkan setelah tahap sebelumnya pada urutan bawaan; tahap yang sudah
  hilang dikeluarkan dan dicantumkan di `layout.unknown`.
- Tahap di dalam `pipeline.disabled` berstatus nonaktif, tahap di
  `pipeline.enabled` berstatus aktif, dan tahap lainnya aktif apabila
  tercantum dalam konfigurasi.

```python
from shieldon.components.component_stage import ComponentStage
from shieldon.enums.stage_source import StageSource
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
settings = Settings.resolve({}, store.all(), schema)

# How each stage is built when it is switched on.
factories = {
    IpRule: lambda: IpRule(allow=config.IP_ALLOW),
    RuleListRule: lambda: RuleListRule(rules, clock),
    ProbeRule: lambda: ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
    UserAgentRule: lambda: UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
    FrequencyFilter: lambda: FrequencyFilter(counters, clock, per_second=5, per_minute=60),
}


def entry(stage_class: type) -> PipelineEntry:
    return PipelineEntry(stage_class.describe(), StageSource.BUILTIN, True, stage_class)


layout = PipelineLayout.arrange(
    [entry(stage_class) for stage_class in factories],  # configured, in this order
    [entry(stage_class) for stage_class in BuiltinStages.CLASSES],
    [],  # components, below
    settings.get("pipeline.order"),
    settings.strings("pipeline.enabled"),
    settings.strings("pipeline.disabled"),
)


def build(entry: PipelineEntry):
    if entry.component is not None:
        return ComponentStage(entry.component)
    return factories[entry.stage_class]()


pipeline = InspectionPipeline([build(entry) for entry in layout.enabled()])
```

Hanya tahap yang dinyalakan yang dibangun, sehingga konstruktor tahap yang
dimatikan tidak pernah dijalankan, dan opsi yang rusak di dalamnya tidak
dapat merusak permintaan. `layout.entries` mencantumkan setiap tahap, aktif
maupun nonaktif, beserta deskripsinya (nama, apa yang diputuskannya,
biayanya pada satu permintaan), yang merupakan isi yang akan ditampilkan
oleh halaman admin buatan Anda sendiri. Berikan `PipelineEntry` untuk tahap
buatan Anda sendiri sumber `StageSource.APP`.

## Pengecekan urutan {#the-order-check}

`OrderJudge().judge(layout, temporary_bans)` menilai tahap-tahap yang
dinyalakan, sesuai urutannya, lalu mengembalikan temuannya;
`finding.is_error()` menunjukkan mana yang harus ditolak. Hanya tahap yang
mendeklarasikan karakteristiknya
([`DescribedStage`](extending.md#describing-your-stage)) yang dinilai.

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

Sebagian aturan berlaku untuk tahap apa pun, berdasarkan apa yang
dinyatakannya:

| Temuan | Jenis | Alasan |
|---|---|---|
| Tahap yang dapat mengizinkan berjalan di bawah sebuah filter | galat untuk tahap milik Shieldon, peringatan untuk komponen atau tahap aplikasi | Pengunjung yang diloloskannya sudah terhitung, dan bisa jadi sudah ditantang, terlebih dahulu. Sebuah komponen mungkin memang sengaja begitu (menghitung semua orang, lalu meloloskan API melewati pemeriksaan cookie). |
| Tahap yang menolak atau memberi tantangan (bukan filter, dan tidak dapat mengizinkan) berjalan di bawah sebuah filter | peringatan | Permintaan dihitung terlebih dahulu, dan filter mungkin justru menantang atau memblokirnya sebagai gantinya. |
| Pencarian DNS yang tidak dapat mengizinkan berjalan sebelum tahap lebih murah yang menolak | peringatan | Permintaan yang seharusnya ditolak oleh tahap murah terlanjur memakan biaya pencarian DNS. |
| Semua tahap nonaktif | peringatan | Semua permintaan diloloskan. |

Aturan lain menjaga ekspektasi administrator terhadap tahap milik Shieldon
sendiri, berdasarkan id-nya:

| Temuan | Jenis | Alasan |
|---|---|---|
| Aturan tersimpan (`rule_list`) berjalan di bawah tahap yang memblokir (bukan filter), selain aturan IP dan tahap yang dapat mengizinkan (baris berikutnya) | galat | Alamat yang diizinkan dengan `AllowIp` masih bisa diblokir. |
| Tahap yang dapat mengizinkan, selain aturan IP, berjalan di atas aturan tersimpan | galat untuk crawler tepercaya, peringatan untuk komponen atau tahap aplikasi | Siapa pun yang diloloskannya melewati pemblokiran manual dan pemblokiran sementara. |
| Aturan IP (`ip`) berjalan di bawah tahap yang memblokir, selain aturan tersimpan | galat | Daftar izinnya tidak lagi menang. |
| Aturan tersimpan berjalan di atas aturan IP | peringatan | Pemblokiran mengalahkan daftar izin IP. |
| Komponen atau tahap aplikasi yang dapat mengizinkan berjalan di atas aturan IP | peringatan | Siapa pun yang diloloskannya melewati daftar tolak IP. |
| Tahap yang memblokir (bukan filter) dan tidak dapat mengizinkan, selain aturan IP, aturan tersimpan, dan tahap yang meminta pemblokiran, berjalan di atas crawler tepercaya | peringatan | Mesin pencari asli yang cocok dengan tahap itu diblokir sebelum sempat diverifikasi. |
| Tahap yang meminta pemblokiran (honeypot, probe pemindai) berjalan di atas tahap yang dapat mengizinkan, selain aturan IP dan aturan tersimpan | peringatan | Siapa pun yang seharusnya diloloskan tahap tersebut, seperti crawler tepercaya, justru diblokir. |
| Batas online berjalan tanpa filter frekuensi di atasnya | peringatan | Bot yang membuang cookie mengambil satu kursi pada setiap permintaan. |
| Aturan tersimpan nonaktif sementara pemblokiran sementara aktif | peringatan | Pemblokiran disimpan tetapi tidak ada yang menindaklanjutinya. |

Oleh karena itu, pertahankan [honeypot](honeypot.md#where-it-sits-in-the-order)
dan [probe pemindai](scanner-probes.md#hits-that-do-not-ban) di bawah aturan
IP, aturan tersimpan, dan crawler tepercaya.

Peringatan yang melonggarkan firewall (komponen atau tahap aplikasi yang
dapat mengizinkan di atas aturan tersimpan atau aturan IP, aturan tersimpan
nonaktif sementara pemblokiran sementara aktif, semua tahap nonaktif)
menyatakannya melalui `finding.problem.needs_confirmation()`: halaman admin
buatan Anda sendiri sebaiknya meminta kata sandi lagi sebelum menyimpannya,
seperti yang dilakukan panel PHP.

## Mengubah urutan saat runtime {#changing-the-order-at-run-time}

`ArrangePipeline` menyimpan urutan dan sakelar baru: penilai berjalan lebih
dulu, urutan yang memiliki galat memunculkan `PipelineRefused` (`findings`
miliknya menjelaskan alasannya) dan tidak ada yang disimpan; jika tidak,
hanya bagian yang berbeda dari konfigurasi yang ditulis melalui
[`UpdateSettings`](configuration.md#changing-a-setting), sehingga setiap
server membacanya mulai permintaan berikutnya:

```python
from shieldon.actions.arrange_pipeline import ArrangePipeline
from shieldon.actions.update_settings import UpdateSettings
from shieldon.pipeline.pipeline_refused import PipelineRefused

update = UpdateSettings(store, schema, {})
order = layout.ids()  # every stage id, once, in the new order
# Every stage to switch off: those off now, and the user agent rule.
disabled = [entry.id() for entry in layout.entries if not entry.enabled] + ["user_agent"]

try:
    layout, warnings = ArrangePipeline(update)(layout, order, disabled, temporary_bans=True)
except PipelineRefused as refused:
    print([finding.problem.value for finding in refused.findings])
```

`order` menyebutkan setiap tahap satu kali dan `disabled` menyebutkan
setiap tahap yang nonaktif sesudahnya; tahap yang tidak tercantum di sana
akan dinyalakan.

`layout.reset()` menghasilkan layout tanpa apa pun yang tersimpan, dan
`layout.to_settings()` menghasilkan nilai yang perlu disimpan serta kunci
yang perlu dihapus untuk layout buatan Anda sendiri. Dua orang yang
menyimpan bersamaan masing-masing dapat lolos pengecekan secara terpisah;
pasang kunci (*lock*) Anda sendiri di sekitar perubahan jika halaman admin
Anda memungkinkan hal itu.

## Komponen yang dibangun dari data {#components-built-from-data}

Komponen adalah tahap yang dibangun dari data, bukan dari kode: sebuah
nama, tujuannya, satu hingga 20 kondisi, dan apakah permintaan harus
memenuhi semua atau salah satu kondisi, lalu izinkan, tolak, atau beri
tantangan. `ComponentStage` menjalankannya pada posisinya sendiri di alur
inspeksi, sebagai `component:<id>`. Sebuah kondisi membaca jalur (sama
dengan, diawali dengan, cocok dengan pola), metode, header (dikirim, sama
dengan, mengandung), user agent (mengandung, sama dengan), atau alamat
(dalam rentang IPv4 atau IPv6), dan dapat dinegasikan.

```python
import json

from shieldon.components.component import Component
from shieldon.components.condition import Condition
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.component_match import ComponentMatch
from shieldon.enums.condition_field import ConditionField
from shieldon.enums.condition_operator import ConditionOperator

admin = Component(
    1,
    "Admin area",
    "Challenges the admin area from outside the office.",
    ComponentMatch.ALL,
    ComponentAction.CHALLENGE,
    [
        Condition(ConditionField.PATH, ConditionOperator.PREFIX, "/admin"),
        Condition(ConditionField.IP, ConditionOperator.IN_RANGE, "203.0.113.0/24", negate=True),
    ],
)

# The same component, as stored: to_dict() and from_dict() are JSON-safe.
stored = json.dumps(admin.to_dict())
admin = Component.from_dict(json.loads(stored), id=1)

pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), ComponentStage(admin)]
)
```

`Component.from_dict()` memeriksa semuanya dan memunculkan
`InvalidComponent` (sebuah `ValueError` yang `field`-nya menyebutkan apa
yang salah) untuk data yang tidak sesuai, misalnya baris yang disunting
secara manual. Agar ikut serta dalam layout, berikan setiap komponen
`PipelineEntry(component.describe(), StageSource.PANEL, False,
component=component)`; komponen baru berstatus nonaktif saat pertama
dibuat. Simpan komponen di penyimpanan Anda sendiri yang memenuhi kontrak
`ComponentRepository` (maksimal 100, `Component.MAX_COMPONENTS`).

### Cara jalur dicocokkan {#how-a-path-is-matched}

- Jalur permintaan dibaca dengan dua cara, keduanya didekode satu kali:
  seperti cara router mencocokkannya (`Visitor.router_path`: tanda `/` di
  akhir dipangkas, lalu didekode, sehingga `//` di awal, `.`, `..`, dan `/`
  yang di-encode tetap ada), dan dalam bentuk ter-resolve
  (`Visitor.normalized_path`), dengan segmen-segmen tersebut diringkas.
  Jadi `/%61dmin` dan `/admin/` sama-sama menjadi `/admin` pada kedua
  pembacaan, sedangkan `/x/../admin`, `//admin`, dan `/admin%2F` merupakan
  rute lain bagi router dan menjadi `/admin` saat di-resolve. Karena
  putusan izin memerlukan kedua pembacaan cocok, pendekatan ini memilih
  sisi yang aman. "Diawali dengan" tidak pernah menganggap segmen kosong
  berada di bawah jalur tersebut, sehingga `/webhooks//x` tidak berada di
  bawah `/webhooks`.
- Komponen yang menolak atau memberi tantangan dianggap cocok apabila
  kondisinya terpenuhi pada salah satu dari kedua pembacaan, sehingga
  `/x/../admin` tetap diblokir oleh penolakan terhadap `/admin`; komponen
  yang mengizinkan hanya cocok jika kondisinya terpenuhi pada kedua
  pembacaan, sehingga `/x/../webhooks` atau `/webhooks/../admin` tidak bisa
  meminjam izin yang ditulis untuk `/webhooks`. Kondisi jalur yang
  dinegasikan mengikuti aturan yang sama.
- Jalur pada kondisi ditulis dalam bentuk ter-resolve (sudah didekode,
  tanpa `//`, `.`, `..`, atau `/` di akhir).
- "Sama dengan" membandingkan keseluruhan jalur; "diawali dengan" berhenti pada batas
  segmen, sehingga `/webhooks` cocok dengan `/webhooks` dan
  `/webhooks/github`, tetapi bukan `/webhooksevil`; karakter `*` pada pola
  mewakili deretan karakter apa pun, termasuk `/`.
- Metode `GET` juga cocok dengan `HEAD`, yang dijawab oleh setiap framework
  sebagai `GET`.

Tidak ada regular expression, sehingga kondisi tidak dapat dibuat lambat;
sebuah pola maksimal memuat 8 tanda `*`. Permintaan yang diblokir sebuah
komponen mendapat alasan `custom_rule` dengan nama komponen sebagai
detailnya. Komponen tidak dapat membaca query string maupun body
permintaan (objek `Visitor` tidak menyimpan keduanya). Untuk hal yang
tidak dapat diungkapkan oleh kondisi, tulis
[tahap buatan Anda sendiri](extending.md#your-own-stage).

## Menguji permintaan {#try-a-request}

`PipelineTrial` menjalankan permintaan contoh melalui sebuah layout dan
melaporkan tahap mana yang akan memutuskannya beserta alasannya. Hanya
tahap yang diperiksa di memori yang berjalan (aturan IP, user agent, dan
header, honeypot, probe pemindai, komponen, serta tahap buatan Anda yang
menyatakan demikian): aturan tersimpan, crawler tepercaya, aturan reverse
DNS, dan filter dilewati, sehingga uji coba tidak menghitung, menyimpan,
ataupun melakukan pencarian apa pun.

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## Lihat juga {#see-also}

- [Cara kerja](how-it-works.md): tahap-tahap dan putusannya.
- [Memperluas Shieldon](extending.md): tahap buatan Anda sendiri, yang ikut
  serta dalam layout dan pengecekan.
- [Konfigurasi](configuration.md#run-time-settings): pengaturan yang dibaca
  oleh layout.
