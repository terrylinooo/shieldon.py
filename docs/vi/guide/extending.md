# Mở rộng

[Tất cả tài liệu](README.md)

Shieldon được xây dựng để mở rộng tại một vài điểm đã xác định rõ. Trang này
trình bày cách viết một tầng của riêng bạn và mô tả nó, yêu cầu chặn từ một
tầng, thêm một trình điều khiển CAPTCHA, thêm cài đặt lúc chạy, và thay thế
các kho lưu trữ.

## Tầng của riêng bạn {#your-own-stage}

Một tầng là bất kỳ đối tượng nào có `inspect(visitor)`, trả về một `Verdict`
hoặc `None` (hợp đồng `shieldon.inspection.stage.Stage`). Đặt nó vào đúng vị
trí trong pipeline. Nếu nó đếm theo từng người truy cập, hãy cho nó thêm
phương thức `reset(visitor)` (`Resettable`), để một CAPTCHA đã giải sẽ đặt
lại bộ đếm của nó từ đầu. Hãy gán cho các phán quyết của nó
`Reason.CUSTOM_RULE` và ghi rõ quy tắc nào đã khớp trong phần chi tiết: log
hiển thị cả hai, và các lý do có sẵn được dành cho các tầng có sẵn.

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

Trả về `None` để tầng tiếp theo quyết định. Khi không tầng nào quyết định,
phán quyết của pipeline là `Verdict.undecided_allow()`, với hành động là
`Action.ALLOW`: hãy kiểm tra một phán quyết bằng `is_allowed()` hoặc
`action` của nó, không bao giờ bằng cách so sánh nó với `Verdict.allow()`.

Một tầng chạy trên mọi yêu cầu, trong thread của yêu cầu: hãy giữ nó nhẹ, và
đặt mọi thứ chậm (cơ sở dữ liệu, DNS) phía sau một cache. Nó không được ném
ngoại lệ với một yêu cầu mà nó không phân loại được; một tầng ném ngoại lệ sẽ
làm yêu cầu thất bại, vì tường lửa thất bại theo hướng đóng (fail closed).

### Mô tả tầng của bạn {#describing-your-stage}

Để cho nó một tên, một mô tả, các tùy chọn và những gì nó quyết định, hãy kế
thừa `DescribedStage`: phương thức lớp `describe()` của nó được đọc mà không
cần khởi tạo tầng, nên một tầng đang tắt không tốn gì. Id là thứ mà một thứ
tự đã lưu dùng để gọi tên (một chữ cái thường, tiếp theo là chữ cái thường,
chữ số, `_`, `.` và `-`, tối đa 64 ký tự), nên hãy giữ nguyên nó sau khi đã
phát hành; [phép kiểm tra thứ tự](rule-components.md#the-order-check) đánh
giá tầng theo loại, các phán quyết và chi phí của nó.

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

`settings` liệt kê các tiền tố khóa của những cài đặt lúc chạy đóng vai trò
tùy chọn của nó ([cài đặt của riêng bạn](#your-own-settings)), để một trang
quản trị do bạn tự xây hiển thị cạnh tầng đó. `StageCost.MEMORY` cho
`PipelineTrial` biết nó có thể chạy tầng trên một yêu cầu mẫu; chỉ khai báo
như vậy khi tầng chỉ đọc yêu cầu và không lưu giữ gì.

### Yêu cầu chặn {#asking-for-a-ban}

Một tầng có thể yêu cầu tường lửa chặn người truy cập, như honeypot và thăm
dò của trình quét vẫn làm: trả về
`Verdict.deny(reason, ban=BanRequest.for_seconds(3600))` (hoặc
`BanRequest.for_good()`), và mô tả nó với `bans=True` để phép kiểm tra thứ tự
cảnh báo khi nó chạy phía trên một tầng cho người truy cập đi qua.
`BanRequest.for_seconds(3600).waiting_for(3, 600)` chờ tới yêu cầu thứ ba
như vậy từ cùng địa chỉ trong vòng 600 giây, được đếm trong kho bộ đếm mà bạn
truyền cho `RequestedBans`. Một địa chỉ nội bộ không bao giờ bị chặn, và một
lệnh chặn thủ công cũng không bao giờ bị thay thế. Lệnh chặn được
[cảnh báo](alerts.md) dưới dạng `stage_ban`; một lệnh chặn vĩnh viễn được đẩy
lên [tường lửa biên](edge-firewalls.md).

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

## CAPTCHA của riêng bạn {#your-own-captcha}

Một trình điều khiển là bất kỳ đối tượng nào có `form(visitor, options)`,
trả về HTML của các trường cần đặt vào biểu mẫu thử thách, và
`verify(visitor, input)`, cho biết các trường được gửi lên có giải được nó
hay không (hợp đồng `CaptchaInterface`). Hãy kế thừa `HasStyles` (một phương
thức, `styles()`) khi biểu mẫu của nó cần stylesheet; middleware sẽ đặt
stylesheet đó vào `<head>` của trang thử thách. Truyền nó cho `Guard` như
mọi trình điều khiển khác:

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

Một trình điều khiển thực tế sẽ gắn câu trả lời với người truy cập và chỉ
cho dùng một lần, như các trình điều khiển tự lưu trữ (self-hosted) làm với
token đã ký và kho bộ đếm; hãy escape mọi thứ nó đưa vào biểu mẫu.

## Cài đặt của riêng bạn {#your-own-settings}

Thêm cài đặt vào schema để các tùy chọn của riêng bạn có thể chỉnh sửa lúc
chạy, được kiểm tra giống như cài đặt của Shieldon:

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

Truyền schema cho `Settings.resolve()` và `UpdateSettings`; xem
[Cài đặt lúc chạy](configuration.md#run-time-settings).

## Các kho lưu trữ khác {#other-stores}

Mỗi kho lưu trữ là một hợp đồng (một `typing.Protocol` trong
`shieldon.contracts`), nên kho lưu trữ của riêng bạn không cần lớp cơ sở nào:

| Hợp đồng | Của Shieldon | Lưu giữ gì |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`, `InMemoryRuleRepository` | Lệnh chặn và lệnh cho phép. |
| `LogRepository` | `SqlLogRepository`, `InMemoryLogRepository` | Các yêu cầu bị chặn. |
| `SettingsRepository` | `SqlSettingsRepository`, `InMemorySettingsRepository` | Cài đặt lúc chạy. |
| `EdgeStateRepository` | `SqlEdgeStateRepository`, `InMemoryEdgeStateRepository` | Các lần chạy đồng bộ biên. |
| `CounterStore` | `SqlCounterStore`, `CacheCounterStore`, `InMemoryCounterStore` | Bộ đếm và pool. |
| `Cache` | không có: hãy tự viết một lớp bọc cache của bạn, xem [Lưu trữ](storage.md#a-cache-of-your-own) | Những gì `CacheCounterStore` và `CachedResolver` lưu giữ. |
| `ComponentRepository` | không có | [Các thành phần](rule-components.md#components-built-from-data). |
| `HostnameResolver` | `SystemResolver`, `CachedResolver` | Tra cứu DNS. |
| `EventDispatcherInterface` | `EventDispatcher` | Sự kiện: bất kỳ đối tượng nào có `dispatch(event)`. |

Bộ kiểm thử chạy cùng các bài kiểm thử hợp đồng trên mọi kho lưu trữ mà
Shieldon cung cấp; hãy chạy chúng trên kho của bạn nữa, từ repository của
gói.

## Xem thêm {#see-also}

- [Cách hoạt động](how-it-works.md): pipeline mà tầng của bạn tham gia.
- [Thành phần quy tắc](rule-components.md): phép kiểm tra thứ tự và chạy thử.
- [PORTING.md](../../../PORTING.md): cách bản port bám theo mã nguồn PHP.
