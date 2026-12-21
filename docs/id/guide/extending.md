# Memperluas Shieldon

[Semua dokumentasi](README.md)

Shieldon dirancang agar dapat diperluas pada beberapa titik yang jelas.
Halaman ini membahas cara menulis tahap pemeriksaan Anda sendiri dan
mendeskripsikannya, meminta pemblokiran dari suatu tahap, menambahkan driver
CAPTCHA, menambahkan pengaturan runtime, serta mengganti store.

## Tahap pemeriksaan Anda sendiri {#your-own-stage}

Tahap adalah objek apa pun yang memiliki `inspect(visitor)`, yang mengembalikan
`Verdict` atau `None` (kontrak `shieldon.inspection.stage.Stage`). Tempatkan di
posisi yang semestinya di dalam alur inspeksi. Berikan juga metode `reset(visitor)`
(`Resettable`) jika tahap tersebut menghitung per pengunjung, agar CAPTCHA
yang berhasil diselesaikan memulai ulang hitungannya. Berikan putusannya
`Reason.CUSTOM_RULE` dan jelaskan aturan mana yang cocok pada detailnya: log
akan menampilkan keduanya, sementara alasan bawaan tetap dikhususkan untuk
tahap bawaan.

```python
from shieldon.enums.reason import Reason
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


class BlockWpLoginProbes:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.path.startswith("/wp-login.php"):
            return Verdict.deny(Reason.CUSTOM_RULE, "probe for WordPress")
        return None


pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BlockWpLoginProbes()]
)
```

Kembalikan `None` untuk membiarkan tahap berikutnya yang memutuskan. Jika
tidak ada tahap yang memutuskan, putusan alur inspeksi adalah
`Verdict.undecided_allow()`, yang tindakannya adalah `Action.ALLOW`: uji suatu
putusan dengan `is_allowed()` atau `action`-nya, jangan pernah dengan
membandingkannya dengan `Verdict.allow()`.

Sebuah tahap berjalan pada setiap permintaan, di thread milik permintaan
tersebut: jaga agar tetap ringan, dan taruh apa pun yang lambat (basis data,
DNS) di balik cache. Tahap tidak boleh melempar exception untuk permintaan
yang tidak dapat ia putuskan; tahap yang melempar exception akan menggagalkan
permintaan, karena firewall menerapkan fail-closed.

### Mendeskripsikan tahap Anda {#describing-your-stage}

Untuk memberinya nama, deskripsi, opsi, dan jenis putusannya, buat subkelas
`DescribedStage` sebagai gantinya: metode kelas `describe()` miliknya dibaca
tanpa membangun tahapnya, sehingga tahap yang nonaktif tidak memakan biaya apa
pun. ID-nya adalah pengenal yang disebut dalam urutan tersimpan (huruf kecil di
awal, diikuti huruf kecil, angka, `_`, `.`, dan `-`, maksimal 64 karakter),
jadi pertahankan ID tersebut setelah dirilis;
[pengecekan urutan](rule-components.md#the-order-check) menilai tahap
berdasarkan jenis, putusan, dan biayanya.

```python
from shieldon.enums.action import Action
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.stage_description import StageDescription


class BlockCountries(DescribedStage):
    def __init__(self, country_of, blocked: set[str]) -> None:
        self._country_of = country_of  # your GeoIP lookup: an address to a country code
        self._blocked = blocked

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="app.countries",
            name="Countries",
            description="Denies requests from the blocked countries. One GeoIP lookup in memory.",
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.MEMORY,
            settings=["app.countries."],
            translations={"zh_TW": {"name": "國家"}},
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        country = self._country_of(visitor.ip)
        if country in self._blocked:
            return Verdict.deny(Reason.CUSTOM_RULE, f"country {country}")
        return None


stage = BlockCountries(lambda ip: "XX", {"XX"})
```

`settings` mencantumkan awalan kunci dari pengaturan runtime yang menjadi
opsinya ([pengaturan Anda sendiri](#your-own-settings)), agar halaman admin
buatan Anda dapat menampilkannya di samping tahap tersebut. `StageCost.MEMORY`
memberi tahu `PipelineTrial` bahwa tahap tersebut boleh dijalankan pada
permintaan contoh; nyatakan hanya jika tahap itu semata-mata membaca
permintaan dan tidak menyimpan apa pun.

### Meminta pemblokiran {#asking-for-a-ban}

Sebuah tahap dapat meminta firewall untuk memblokir pengunjung, seperti yang
dilakukan honeypot dan probe pemindai: kembalikan
`Verdict.deny(reason, ban=BanRequest.for_seconds(3600))` (atau
`BanRequest.for_good()`), dan deskripsikan tahap dengan `bans=True` agar
pengecekan urutan memberi peringatan apabila tahap itu dijalankan di atas
tahap yang meloloskan pengunjung.
`BanRequest.for_seconds(3600).waiting_for(3, 600)` menunggu permintaan ketiga
semacam itu dari alamat tersebut dalam 600 detik, yang dihitung di penyimpanan
penghitung yang Anda berikan ke `RequestedBans`. Alamat internal tidak pernah
diblokir, dan pemblokiran manual tidak pernah digantikan. Pemblokiran ini
memicu [peringatan](alerts.md) sebagai `stage_ban`; pemblokiran permanen
dikirim ke [firewall edge](edge-firewalls.md).

```python
from shieldon.inspection.ban_request import BanRequest
from shieldon.rules.requested_bans import RequestedBans


class BanXmlRpc:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.normalized_path == "/xmlrpc.php" and visitor.method == "POST":
            ban = BanRequest.for_seconds(3600).waiting_for(3, 600)
            return Verdict.deny(Reason.CUSTOM_RULE, "xmlrpc", ban=ban)
        return None


firewall = Firewall(
    InspectionPipeline([IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BanXmlRpc()]),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

## CAPTCHA Anda sendiri {#your-own-captcha}

Driver adalah objek apa pun yang memiliki `form(visitor, options)`, yang
mengembalikan HTML kolom-kolom untuk ditaruh di formulir tantangan, serta
`verify(visitor, input)`, yang menyatakan apakah kolom yang dikirim berhasil
menyelesaikannya (kontrak `CaptchaInterface`). Buat subkelas `HasStyles` (satu
metode, `styles()`) bila formulirnya memerlukan stylesheet; middleware akan
menaruhnya di `<head>` halaman tantangan. Berikan ke `Guard` seperti driver
lainnya:

```python
from collections.abc import Mapping

from shieldon.captcha.form_options import FormOptions


class QuestionCaptcha:
    """A question only a person who read the page could answer."""

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        label = options.text("question.label", "What is the name of this site?")
        return f'<label>{label} <input name="answer" required></label>'

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        return str(input.get("answer", "")).strip().lower() == "example"


guard = Guard(firewall, captcha=QuestionCaptcha(), resolve=ResolveChallenge(rules, pipeline))
```

Driver sungguhan mengikat jawabannya pada pengunjung dan memakainya hanya
sekali, seperti yang dilakukan driver self-hosted dengan token bertanda tangan
dan penyimpanan penghitung; escape apa pun yang ditaruhnya di formulir.

## Pengaturan Anda sendiri {#your-own-settings}

Tambahkan pengaturan ke skema agar opsi Anda sendiri dapat diubah saat
runtime, dan diperiksa sama seperti milik Shieldon:

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

Berikan skema tersebut ke `Settings.resolve()` dan `UpdateSettings`; lihat
[Pengaturan runtime](configuration.md#run-time-settings).

## Store lainnya {#other-stores}

Setiap store adalah sebuah kontrak (`typing.Protocol` di `shieldon.contracts`),
sehingga store buatan Anda sendiri tidak memerlukan kelas dasar:

| Kontrak | Bawaan Shieldon | Yang disimpannya |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`, `InMemoryRuleRepository` | Pemblokiran dan izin. |
| `LogRepository` | `SqlLogRepository`, `InMemoryLogRepository` | Permintaan yang diblokir. |
| `SettingsRepository` | `SqlSettingsRepository`, `InMemorySettingsRepository` | Pengaturan runtime. |
| `EdgeStateRepository` | `SqlEdgeStateRepository`, `InMemoryEdgeStateRepository` | Proses sinkronisasi edge. |
| `CounterStore` | `SqlCounterStore`, `CacheCounterStore`, `InMemoryCounterStore` | Penghitung dan pool. |
| `Cache` | tidak ada: tulis sendiri di atas cache Anda, lihat [Penyimpanan](storage.md#a-cache-of-your-own) | Yang disimpan oleh `CacheCounterStore` dan `CachedResolver`. |
| `ComponentRepository` | tidak ada | [Komponen](rule-components.md#components-built-from-data). |
| `HostnameResolver` | `SystemResolver`, `CachedResolver` | Pencarian DNS. |
| `EventDispatcherInterface` | `EventDispatcher` | Event: objek apa pun yang memiliki `dispatch(event)`. |

Rangkaian pengujian menjalankan pengujian kontrak yang sama pada setiap store
yang disertakan Shieldon; jalankan juga pada store Anda, dari repositori paket
ini.

## Lihat juga {#see-also}

- [Cara kerja](how-it-works.md): alur inspeksi yang diikuti tahap Anda.
- [Komponen aturan](rule-components.md): pengecekan urutan dan dry run.
- [PORTING.md](../../../PORTING.md): cara port ini mengikuti kode sumber PHP.
