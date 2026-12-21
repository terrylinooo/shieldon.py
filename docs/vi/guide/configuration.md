# Cấu hình

[Tất cả tài liệu](README.md)

Shieldon for Python được cấu hình bằng mã nguồn: bạn xây dựng các bước cùng
tùy chọn của chúng rồi giao cho `Firewall`. Một số tùy chọn cũng có thể được
thay đổi khi đang chạy, được lưu trong cơ sở dữ liệu và chồng lên cấu hình
tĩnh của bạn. Trang này liệt kê tùy chọn và giá trị mặc định của từng bước,
cấu hình khi chạy và cách áp dụng chúng mà không cần khởi động lại, cùng các
trang hiển thị cho khách truy cập.

## Các bước {#the-stages}

Mỗi tùy chọn là một tham số của hàm khởi tạo. Bảng dưới đây liệt kê những gì
mỗi bước cần và các tùy chọn của nó kèm giá trị mặc định:

| Bước | Cần | Tùy chọn (mặc định) |
|---|---|---|
| `IpRule` | | `allow=()`, `deny=()`, `deny_all=False`. Địa chỉ và dải CIDR, IPv4 và IPv6. |
| `RuleListRule` | kho quy tắc (rule repository), đồng hồ (clock) | `escalation=None`: một `Escalation(attempts=10, within=5, reset_after=1800)` biến các lệnh cấm tạm thời lặp lại thành lệnh cấm vĩnh viễn. |
| `TrustedBotRule` | resolver, kho lưu trữ bộ đếm, đồng hồ | `bots=None` (`TrustedBot.defaults()`: Google, Bing, Yahoo, Yandex, Facebook, Twitter), `deny_impostors=True`, `lookups_per_client=10` và `lookups_total=100` (mỗi phút; `None` để không giới hạn toàn cục), `remember_verified=3600`, `remember_impostors=300`, `ipv6_prefix=64`. |
| `HoneypotRule` | tệp bẫy hoặc tập bẫy | `ban_seconds=86400` (`None` để cấm vĩnh viễn), `crawlers=()`, `ban_cross_site=False`. Xem [Honeypot](honeypot.md). |
| `ProbeRule` | danh mục probe | `ban_seconds=86400`, `ban_after=3`, `ban_window=600`, `crawlers=()`, `ban_cross_site=False`, `routes=None`. Xem [Probe quét lỗ hổng](scanner-probes.md). |
| `UserAgentRule` | | `deny=()` (các đoạn văn bản thuần, không phân biệt hoa thường), `deny_empty=False`. |
| `HeaderRule` | | `deny=None` (tên header ánh xạ tới các đoạn chuỗi), `require=()` (các header bắt buộc phải được gửi, chẳng hạn `Accept-Language`). |
| `RdnsRule` | resolver | `deny=()` (tên miền), `require_hostname=False`, `require_forward_match=False`. Khi không đặt tùy chọn nào, nó không tra cứu gì cả. |
| `FrequencyFilter` | kho lưu trữ bộ đếm, đồng hồ | `per_second`, `per_minute`, `per_hour`, `per_day`, mặc định đều là `None` (tắt); `ipv6_prefix=64`. |
| `CookieFilter` | kho lưu trữ bộ đếm, đồng hồ | `name="ssjd"`, `value="1"`, `limit=5`, `window=3600`, `ipv6_prefix=64`. Xem [Cookie JavaScript](javascript-cookie.md). |
| `RefererFilter` | kho lưu trữ bộ đếm, đồng hồ | `limit=10`, `window=3600`, `ipv6_prefix=64`. |
| `MultiSessionFilter` | kho lưu trữ bộ đếm | `limit=5`, `window=3600`, `ipv6_prefix=64`. |
| `SessionLimitFilter` | kho lưu trữ bộ đếm | `limit=1000` khách truy cập trực tuyến, `period=300` giây tính từ yêu cầu cuối cùng của họ, `ipv6_prefix=64`. |

Và những gì `Firewall` nhận ngoài quy trình kiểm tra:

| Tham số | Chức năng |
|---|---|
| `events` | Một bộ điều phối sự kiện (event dispatcher), dùng cho nhật ký và [cảnh báo](alerts.md). `EventDispatcher` là một bộ điều phối tối giản. |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)`: cấm khách truy cập bị thử thách cho đến khi họ giải xong CAPTCHA. Xem [Lệnh cấm](how-it-works.md#bans). |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)`: lưu các lệnh cấm mà honeypot, probe quét lỗ hổng và các bước của riêng bạn yêu cầu. Nếu không có `counters`, nó cấm ngay từ yêu cầu đầu tiên thay vì chờ đến `ban_after`. |
| `clock` | Đồng hồ dùng cho thời gian của các sự kiện; mặc định là `SystemClock`. |

Toàn bộ quy trình kiểm tra, theo thứ tự hợp lý cho các bước của Shieldon, với
các giới hạn mặc định của gói PHP:

```python
from shieldon.dns.system_resolver import SystemResolver
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.filters.cookie_filter import CookieFilter
from shieldon.inspection.filters.multi_session_filter import MultiSessionFilter
from shieldon.inspection.filters.referer_filter import RefererFilter
from shieldon.inspection.filters.session_limit_filter import SessionLimitFilter
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        TrustedBotRule(SystemResolver(), counters, clock),
        HoneypotRule(TrapFile("/var/lib/myapp/shieldon-honeypot.json")),
        ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
        UserAgentRule(deny=["Ahrefs", "MJ12bot", "SemrushBot", "DotBot"]),
        HeaderRule(require=["Accept"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
        CookieFilter(counters, clock),
        RefererFilter(counters, clock),
        MultiSessionFilter(counters),
        SessionLimitFilter(counters, limit=1000),
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

Hãy bỏ đi những bước bạn không cần: một bước không có trong danh sách sẽ không
tốn chi phí nào. Mỗi hàm khởi tạo đều kiểm tra tùy chọn của nó và phát sinh
`ValueError` (hoặc `TypeError`) cho tùy chọn không hợp lệ, vì vậy một lỗi đánh
máy sẽ dừng tiến trình ngay lúc khởi động thay vì âm thầm làm suy yếu tường
lửa.

## Cấu hình khi chạy {#run-time-settings}

`SettingsSchema.defaults()` liệt kê các cấu hình có thể thay đổi khi đang
chạy, cùng giá trị mà mỗi cấu hình chấp nhận. Các khóa của chúng tuân theo
cấu hình của gói PHP:

| Khóa | Nội dung |
|---|---|
| `rules.ip.allow`, `rules.ip.deny`, `rules.ip.deny_all` | Các danh sách của quy tắc IP. |
| `rules.user_agent.*`, `rules.header.require`, `rules.rdns.*`, `rules.trusted_bots.deny_impostors` | Tùy chọn của các quy tắc khác. |
| `filters.frequency.per_second` ... `per_day`, `filters.cookie.*`, `filters.referer.*`, `filters.multi_session.*`, `filters.session_limit.*` | Giới hạn và cửa sổ thời gian của các bộ lọc. |
| `bans.temporary_seconds`, `bans.escalation.*` | Độ dài lệnh cấm tạm thời và cơ chế leo thang. |
| `honeypot.*`, `probes.*` | Lệnh cấm, nhóm, mẫu và ngoại lệ của honeypot và probe quét lỗ hổng. |
| `captcha.driver`, `pages.show_reason`, `pages.contact_url`, `logs.retention_days`, `notifications.events` | Tên trình điều khiển CAPTCHA, tùy chọn của các trang, thời gian lưu giữ nhật ký và các sự kiện của cảnh báo. |
| `pipeline.order`, `pipeline.enabled`, `pipeline.disabled` | Thứ tự của các bước và công tắc bật/tắt của chúng; xem [Thành phần quy tắc](rule-components.md). |
| `edge.*` | Các [tường lửa biên](edge-firewalls.md), bao gồm cả thông tin xác thực của chúng. |

Shieldon lưu trữ và kiểm tra các giá trị này; mã nguồn của bạn đọc chúng khi
xây dựng các bước (xem bên dưới), vì vậy một khóa bạn không bao giờ đọc sẽ
không thay đổi gì cả. Bất cứ thứ gì chỉ định tên một lớp, một kết nối hoặc
một tệp đều được giữ tĩnh một cách có chủ đích: một cấu hình không bao giờ
được phép nạp mã. Các giá trị đã lưu nằm trong một `SettingsRepository`, chẳng
hạn `SqlSettingsRepository`.

`Settings.resolve()` trả về cấu hình đang có hiệu lực: cấu hình tĩnh của bạn
(các dict lồng nhau) với các giá trị đã lưu chồng lên trên, mỗi giá trị đều
được định kiểu và kiểm tra. Chuỗi lấy từ biến môi trường được đọc theo kiểu
của nó ("60" thành 60, "false" thành False); một giá trị không hợp lệ sẽ phát
sinh `InvalidSetting` (một `ValueError` có `key` chỉ ra tên cấu hình) thay vì
bị bỏ qua, nên một lỗi đánh máy không bao giờ âm thầm làm suy yếu tường lửa.

```python
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
static = {"filters": {"frequency": {"per_second": 5, "per_minute": 60}}}

settings = Settings.resolve(static, store.all(), schema)
per_minute = settings.nullable_integer("filters.frequency.per_minute")
```

Hãy xây dựng các bước từ cấu hình đang có hiệu lực, để một thay đổi thực hiện
khi đang chạy được áp dụng từ yêu cầu tiếp theo trở đi, như bên dưới.

### Thay đổi một cấu hình {#changing-a-setting}

`UpdateSettings` thay đổi chúng. Chỉ các khóa có trong schema mới được chấp
nhận, mỗi khóa đều được định kiểu, và kết quả được giải quyết trên nền cấu
hình tĩnh trước khi ghi bất cứ thứ gì, vì vậy một giá trị có thể làm hỏng yêu
cầu tiếp theo sẽ bị từ chối ngay tại đây:

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=` được gọi với cấu hình sẽ có hiệu lực và các khóa bị thay đổi,
  trước khi ghi bất cứ thứ gì; hãy phát sinh `ValueError` để từ chối chúng
  (chẳng hạn một trình điều khiển CAPTCHA mà bạn không có khóa).
- Truyền cho nó một bộ điều phối sự kiện (`events=`), khi đó nó sẽ phát
  `SettingsUpdated` sau mỗi lần thay đổi.
- Thêm cấu hình của riêng bạn bằng `schema.with_settings(...)`; xem
  [Mở rộng](extending.md#your-own-settings).

### Áp dụng thay đổi mà không cần khởi động lại {#applying-changes-without-a-restart}

Middleware nhận một hàm thay cho `Guard`, và gọi hàm đó một lần cho mỗi yêu
cầu (với middleware ASGI thì trong một worker thread). Hãy xây dựng Guard từ
cấu hình đang có hiệu lực tại đó, giữ lại, và bỏ nó đi khi cấu hình thay đổi.
`SettingsUpdated` chỉ được phát trong tiến trình đã thực hiện thay đổi, vì
vậy một giới hạn thời gian sẽ giúp các worker khác theo kịp:

```python
import threading
import time

from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.middleware import AsgiMiddleware, Guard


def build_guard(settings: Settings) -> Guard:
    """Your stages and Guard, from the settings in force."""
    pipeline = InspectionPipeline(
        [
            IpRule(allow=settings.strings("rules.ip.allow"), deny=settings.strings("rules.ip.deny")),
            RuleListRule(rules, clock),
            FrequencyFilter(
                counters,
                clock,
                per_second=settings.nullable_integer("filters.frequency.per_second"),
                per_minute=settings.nullable_integer("filters.frequency.per_minute"),
            ),
        ]
    )
    firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock))
    captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)

    return Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))


class CurrentGuard:
    """The Guard built from the settings in force, built again when they change."""

    def __init__(self, seconds: float = 30.0) -> None:
        self._seconds = seconds
        self._lock = threading.Lock()
        self._guard: Guard | None = None
        self._built = 0.0

    def __call__(self) -> Guard:
        with self._lock:
            if self._guard is None or time.monotonic() - self._built > self._seconds:
                self._guard = build_guard(Settings.resolve(static, store.all(), schema))
                self._built = time.monotonic()

            return self._guard

    def forget(self, event: SettingsUpdated) -> None:
        with self._lock:
            self._guard = None


current_guard = CurrentGuard()
events = EventDispatcher({SettingsUpdated: [current_guard.forget]})
update = UpdateSettings(store, schema, static, events)

app = AsgiMiddleware(app, current_guard)  # or WsgiMiddleware
```

Hãy giữ các kho lưu trữ (kết nối cơ sở dữ liệu, kho lưu trữ bộ đếm) bên ngoài
`build_guard()` và dùng chung chúng: chỉ các bước và giới hạn của chúng mới
cần được xây dựng lại.

### Thông tin xác thực {#credentials}

Thông tin xác thực của các nhà cung cấp edge (`edge.providers.cloudflare.api_token`,
...) cũng có thể được lưu trữ, để có thể thiết lập một edge mà không cần
triển khai lại. Chúng được lưu ở dạng niêm phong, không bao giờ ở dạng văn bản
rõ: hãy truyền cho `UpdateSettings` một `SecretBox` (`secrets=`), một đối
tượng có `seal(secret) -> str` và `open(sealed) -> str` dựa trên cơ chế mã
hóa có xác thực của riêng bạn, nếu không nó sẽ từ chối chúng. Thư viện chuẩn
không có mã hóa có xác thực, nên Shieldon không cung cấp sẵn `SecretBox`: hãy
tự viết một cái trong ứng dụng của bạn dựa trên một thư viện bạn tin tưởng,
chẳng hạn `Fernet` hoặc `AESGCM` của [cryptography](https://cryptography.io/),
với khóa được giữ bên ngoài cơ sở dữ liệu. `settings.secret(key, box)` mở lại
một giá trị và trả về một `Secret`, mà `repr()` của nó không bao giờ hiển thị
giá trị; một bí mật đã lưu không thể mở được (khóa đã thay đổi, hoặc nó đã bị
sửa đổi) sẽ phát sinh `UnreadableSecret`, chỉ nêu tên cấu hình và không bao
giờ nêu giá trị.

## Các trang hiển thị cho khách truy cập {#the-pages-visitors-see}

`Guard` vẽ trang chặn (403 hoặc 503) và trang thử thách (403, hoặc 422 sau
một câu trả lời sai) bằng `DefaultPages`: các trang tiếng Anh đơn giản, không
dùng tài nguyên bên ngoài. Có hai tham số để thay đổi chúng:

- `pages`: một đối tượng có `blocked(verdict)` và
  `challenge(form, styles, options)`, mỗi phương thức trả về một tài liệu HTML
  hoàn chỉnh, để vẽ các trang theo phong cách và ngôn ngữ của trang web bạn.
  `styles` là stylesheet của CAPTCHA (thanh trượt có một stylesheet) dành cho
  thẻ `<style>` trong `<head>`, kèm `options.nonce`.
  `DefaultPages(show_reason=True)` thêm mã lý do, chẳng hạn `minutely_limit`,
  vào trang chặn.
- `form_options`: một hàm nhận khách truy cập và việc câu trả lời gần nhất của
  họ có sai hay không, trả về `FormOptions` của CAPTCHA: ngôn ngữ
  (`FormOptions("zh-TW")`), các đoạn văn bản theo từng trình điều khiển
  (`"image.label"`, `"pow.working"`, `"noscript"`, ...) và nonce
  Content-Security-Policy của bạn, mà các trình điều khiển gắn vào thẻ
  `<script>` và `<style>` của chúng.

```python
from shieldon.captcha.form_options import FormOptions
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.middleware.pages import DefaultPages


class SitePages:
    def blocked(self, verdict: Verdict) -> str:
        return "<!doctype html><title>Blocked</title><p>Your request was blocked.</p>"

    def challenge(self, form: str, styles: str | None, options: FormOptions) -> str:
        nonce = f' nonce="{options.nonce}"' if options.nonce else ""
        style = f"<style{nonce}>{styles}</style>" if styles else ""
        return f"<!doctype html><title>Check</title>{style}<h1>One moment</h1>{form}"


def form_options(visitor: Visitor, retry: bool) -> FormOptions:
    language = "zh-TW" if (visitor.header("Accept-Language") or "").startswith("zh") else "en"
    return FormOptions(language, nonce=None, retry=retry)


guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=SitePages(), form_options=form_options)
debug_guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=DefaultPages(show_reason=True))
```

## Xem thêm {#see-also}

- [Cài đặt](installation.md).
- [Lệnh cấm, lệnh cho phép và dọn dẹp](actions.md): các action thay đổi quy
  tắc và cấu hình.
- [Mở rộng](extending.md#your-own-settings): cấu hình của riêng bạn.
