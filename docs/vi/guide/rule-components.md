# Thành phần quy tắc

[Tất cả tài liệu](README.md)

Trong gói PHP, trang Thành phần quy tắc (Rule components) của bảng quản trị
sắp xếp thứ tự các bước kiểm tra, bật và tắt chúng, và tạo thành phần mới
mà không cần viết mã. Bản port Python không có bảng quản trị, nhưng cung cấp
mọi thành phần mà trang đó dựa vào, nên bạn có thể mang lại điều tương tự
cho các quản trị viên của mình hoặc giữ mọi thứ trong mã. Trang này trình
bày nguồn gốc của thứ tự thực thi, bộ kiểm tra thứ tự dùng để đánh giá một
thứ tự, việc thay đổi thứ tự lúc chạy, các thành phần được tạo từ dữ liệu,
và tính năng chạy thử một yêu cầu qua quy trình kiểm tra. Để tìm hiểu bản
thân các bước, xem [Cách hoạt động](how-it-works.md).

## Nguồn gốc của thứ tự thực thi {#where-the-order-comes-from}

Quy trình kiểm tra đơn giản nhất là danh sách bạn truyền cho
`InspectionPipeline`: các bước chạy theo đúng thứ tự đó, và bước nào bạn bỏ
ra thì không tốn chi phí gì. Để thứ tự có thể thay đổi mà không cần triển
khai lại, hãy mô tả quy trình kiểm tra bằng một `PipelineLayout`: các bước
bạn cấu hình, các bước sẵn có của Shieldon (`BuiltinStages.CLASSES`), và các
thành phần của bạn, cùng những gì đã được lưu đè lên chúng trong ba cài đặt
lúc chạy:

- `pipeline.order`: thứ tự các bước, chỉ được lưu khi khác với thứ tự mặc
  định.
- `pipeline.enabled` và `pipeline.disabled`: các bước được bật hoặc tắt so
  với trạng thái mặc định của chúng. Bước nào chưa từng được bật/tắt vẫn
  tiếp tục tuân theo cấu hình.

Các cài đặt này được hợp nhất với cấu hình mỗi khi bạn sắp xếp layout:

- Khi chưa lưu gì, các bước được cấu hình chạy đúng theo thứ tự của chúng.
  Các bước sẵn có của Shieldon bị cấu hình bỏ ra cũng được liệt kê, ở trạng
  thái tắt, nằm sau bước tích hợp đứng trước nó trong thứ tự mặc định; các
  thành phần được đặt trước bộ lọc đầu tiên, ở trạng thái tắt.
- Thứ tự đã lưu được giữ nguyên. Một bước được thêm sau đó (một lớp thêm
  vào cấu hình, một thành phần mới) được đặt sau bước đứng trước nó trong
  thứ tự mặc định; một bước không còn tồn tại sẽ bị bỏ qua và được liệt kê
  trong `layout.unknown`.
- Một bước nằm trong `pipeline.disabled` sẽ tắt, nằm trong
  `pipeline.enabled` sẽ bật, và mọi bước khác sẽ bật khi cấu hình có liệt kê
  nó.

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

Chỉ các bước đang bật mới được khởi tạo, nên một bước đang tắt sẽ không bao
giờ chạy hàm tạo của nó, và các tùy chọn bị cấu hình sai của nó không thể
làm lỗi yêu cầu. `layout.entries` liệt kê mọi bước, dù bật hay tắt, kèm mô
tả của bước (tên, căn cứ ra quyết định, chi phí trên mỗi yêu cầu), đó cũng
chính là những gì một trang quản trị của riêng bạn sẽ hiển thị. Hãy gán cho
`PipelineEntry` của một bước do bạn tự viết nguồn `StageSource.APP`.

## Kiểm tra thứ tự {#the-order-check}

`OrderJudge().judge(layout, temporary_bans)` đánh giá các bước đang bật, theo
thứ tự, và trả về các phát hiện; `finding.is_error()` cho biết phát hiện nào
buộc phải từ chối. Chỉ các bước tự mô tả được mình là gì
([`DescribedStage`](extending.md#describing-your-stage)) mới được đưa vào
đánh giá.

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

Một số quy tắc áp dụng cho mọi bước, dựa trên những gì bước đó khai báo:

| Phát hiện | Mức độ | Lý do |
|---|---|---|
| Một bước có thể cho phép chạy bên dưới một bộ lọc | lỗi đối với các bước của Shieldon, cảnh báo đối với thành phần hoặc bước của ứng dụng | Khách truy cập được bước đó cho qua vẫn bị đếm trước, và có thể bị thử thách trước. Một thành phần có thể cố tình làm vậy (đếm tất cả mọi người, rồi cho API bỏ qua kiểm tra cookie). |
| Một bước từ chối hoặc thử thách (không phải bộ lọc, và không thể cho phép) chạy bên dưới một bộ lọc | cảnh báo | Yêu cầu bị đếm trước, và bộ lọc có thể thử thách hoặc cấm nó thay vào đó. |
| Một bước tra cứu DNS không thể cho phép chạy trước một bước từ chối ít tốn kém hơn | cảnh báo | Yêu cầu mà bước rẻ hơn lẽ ra đã từ chối lại phải tốn một lần tra cứu. |
| Tất cả các bước đều tắt | cảnh báo | Mọi yêu cầu đều được cho đi qua. |

Các quy tắc khác bảo vệ những gì quản trị viên kỳ vọng ở các bước sẵn có
của Shieldon, dựa theo mã định danh của chúng:

| Phát hiện | Mức độ | Lý do |
|---|---|---|
| Quy tắc lưu trữ (`rule_list`) chạy bên dưới một bước chặn (không phải bộ lọc), ngoại trừ quy tắc IP và bước có thể cho phép (hàng tiếp theo) | lỗi | Một địa chỉ được cho phép bằng `AllowIp` vẫn có thể bị chặn. |
| Một bước có thể cho phép, ngoài quy tắc IP, chạy phía trên quy tắc lưu trữ | lỗi đối với trình thu thập dữ liệu đáng tin cậy, cảnh báo đối với thành phần hoặc bước của ứng dụng | Đối tượng được nó cho qua sẽ bỏ qua các lệnh cấm thủ công và tạm thời. |
| Quy tắc IP (`ip`) chạy bên dưới một bước chặn, ngoại trừ quy tắc lưu trữ | lỗi | Danh sách cho phép của nó không còn được ưu tiên nữa. |
| Quy tắc lưu trữ chạy phía trên quy tắc IP | cảnh báo | Một lệnh cấm sẽ thắng danh sách cho phép IP. |
| Một thành phần hoặc bước của ứng dụng có thể cho phép chạy phía trên quy tắc IP | cảnh báo | Đối tượng được nó cho qua sẽ bỏ qua danh sách từ chối IP. |
| Một bước chặn (không phải bộ lọc) và không thể cho phép, ngoài quy tắc IP, quy tắc lưu trữ và bước yêu cầu lệnh cấm, chạy phía trên trình thu thập dữ liệu đáng tin cậy | cảnh báo | Một công cụ tìm kiếm thật khớp với bước đó sẽ bị chặn trước khi kịp được xác minh. |
| Một bước yêu cầu lệnh cấm (honeypot, probe quét lỗ hổng) chạy phía trên một bước có thể cho phép, ngoài quy tắc IP và quy tắc lưu trữ | cảnh báo | Bất kỳ ai lẽ ra được bước kia cho vào, như trình thu thập dữ liệu đáng tin cậy, sẽ bị cấm thay vào đó. |
| Giới hạn trực tuyến chạy mà không có bộ lọc tần suất ở phía trên | cảnh báo | Một bot bỏ cookie sẽ chiếm một suất mới trên mỗi yêu cầu. |
| Quy tắc lưu trữ đang tắt trong khi lệnh cấm tạm thời đang bật | cảnh báo | Các lệnh cấm vẫn được lưu nhưng không có gì thực thi chúng. |

Vì vậy, hãy giữ [honeypot](honeypot.md#where-it-sits-in-the-order) và
[probe quét lỗ hổng](scanner-probes.md#hits-that-do-not-ban) bên dưới quy tắc
IP, quy tắc lưu trữ và trình thu thập dữ liệu đáng tin cậy.

Các cảnh báo làm nới lỏng tường lửa (một thành phần hoặc bước của ứng dụng
có thể cho phép nằm phía trên quy tắc lưu trữ hoặc quy tắc IP, quy tắc lưu
trữ tắt trong khi lệnh cấm tạm thời đang bật, tất cả các bước đều tắt) báo
điều đó qua `finding.problem.needs_confirmation()`: một trang quản trị của
riêng bạn nên yêu cầu nhập lại mật khẩu trước khi lưu chúng, như bảng quản
trị PHP vẫn làm.

## Thay đổi thứ tự lúc chạy {#changing-the-order-at-run-time}

`ArrangePipeline` lưu một thứ tự và trạng thái bật/tắt mới: bộ đánh giá chạy
trước, thứ tự có lỗi sẽ phát sinh `PipelineRefused` (thuộc tính `findings`
của nó cho biết lý do) và không có gì được lưu; ngược lại, chỉ những gì khác
với cấu hình mới được ghi qua
[`UpdateSettings`](configuration.md#changing-a-setting), nên mọi máy chủ đều
đọc được nó từ yêu cầu tiếp theo:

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

`order` nêu tên mỗi bước đúng một lần, còn `disabled` nêu mọi bước sẽ tắt
sau đó; bước nào không có trong danh sách này sẽ được bật.

`layout.reset()` trả về layout khi chưa lưu gì, còn `layout.to_settings()`
trả về các giá trị cần lưu và các khóa cần xóa cho một layout của riêng
bạn. Hai người cùng lưu một lúc có thể mỗi người đều qua được bước kiểm tra
khi xét riêng lẻ; hãy tự giữ một khóa quanh thao tác thay đổi nếu trang quản
trị của bạn cho phép điều đó.

## Thành phần tạo từ dữ liệu {#components-built-from-data}

Thành phần là một bước được tạo từ dữ liệu thay vì mã: một cái tên, mục
đích sử dụng, từ 1 đến 20 điều kiện, yêu cầu phải thỏa mãn tất cả hay bất kỳ
điều kiện nào, rồi cho phép, từ chối hoặc thử thách yêu cầu đó.
`ComponentStage` chạy thành phần tại vị trí riêng của nó trong quy trình
kiểm tra, dưới tên `component:<id>`. Một điều kiện có thể đọc đường dẫn
(bằng, bắt đầu bằng, khớp một mẫu), phương thức, một header (có được gửi,
bằng, chứa), user agent (chứa, bằng) hoặc địa chỉ (thuộc một dải IPv4 hoặc
IPv6), và có thể phủ định điều kiện đó.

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

`Component.from_dict()` kiểm tra mọi thứ và phát sinh `InvalidComponent`
(một `ValueError` có thuộc tính `field` nêu tên phần bị sai) với dữ liệu
không hợp lệ, chẳng hạn một hàng bị sửa tay. Để tham gia vào một layout, hãy
cấp cho mỗi thành phần một `PipelineEntry(component.describe(),
StageSource.PANEL, False, component=component)`; một thành phần mới bắt đầu
ở trạng thái tắt. Hãy lưu chúng trong một kho lưu trữ của riêng bạn theo
hợp đồng `ComponentRepository` (tối đa 100 thành phần,
`Component.MAX_COMPONENTS`).

### Cách khớp đường dẫn {#how-a-path-is-matched}

- Đường dẫn của một yêu cầu được đọc theo hai cách, cả hai đều được giải mã
  một lần: theo cách router khớp nó (`Visitor.router_path`: cắt bỏ dấu `/`
  ở cuối, rồi giải mã, nên `//` ở đầu, `.`, `..` và `/` đã mã hóa vẫn được
  giữ nguyên), và ở dạng đã phân giải (`Visitor.normalized_path`), trong đó
  những thành phần này được rút gọn. Vì vậy `/%61dmin` và `/admin/` đều là
  `/admin` theo cả hai cách, còn `/x/../admin`, `//admin` và `/admin%2F` là
  các route khác đối với router nhưng là `/admin` khi đã phân giải. Vì một
  lệnh cho phép cần khớp cả hai cách đọc, điều này nghiêng về phía an toàn.
  "Bắt đầu bằng" không bao giờ coi một đoạn rỗng là nằm dưới đường dẫn, nên
  `/webhooks//x` không nằm dưới `/webhooks`.
- Một thành phần từ chối hoặc thử thách sẽ khớp khi các điều kiện của nó
  đúng với bất kỳ cách đọc nào, nên `/x/../admin` vẫn bị một lệnh từ chối
  trên `/admin` chặn lại; một thành phần cho phép chỉ khớp khi các điều kiện
  đúng với cả hai cách đọc, nên `/x/../webhooks` hay `/webhooks/../admin`
  không thể mượn một lệnh cho phép viết cho `/webhooks`. Điều kiện đường dẫn
  bị phủ định cũng tuân theo cùng quy tắc.
- Đường dẫn trong một điều kiện được viết ở dạng đã phân giải (đã giải mã,
  không có `//`, `.`, `..` hay dấu `/` ở cuối).
- "Bằng" so sánh toàn bộ đường dẫn; "bắt đầu bằng" dừng tại ranh giới một
  đoạn, nên `/webhooks` khớp `/webhooks` và `/webhooks/github` nhưng không
  khớp `/webhooksevil`; dấu `*` trong một mẫu đại diện cho một chuỗi ký tự
  bất kỳ, kể cả `/`.
- Phương thức `GET` cũng khớp `HEAD`, vốn được mọi framework trả lời như một
  `GET`.

Không có biểu thức chính quy, nên không điều kiện nào có thể bị làm cho chạy
chậm; một mẫu chứa tối đa 8 dấu `*`. Yêu cầu bị một thành phần chặn nhận lý
do `custom_rule` với chi tiết là tên của thành phần. Thành phần không thể
đọc chuỗi truy vấn hay phần thân (một `Visitor` không chứa cả hai). Với bất
cứ điều gì mà điều kiện không diễn đạt được, hãy viết một
[bước của riêng bạn](extending.md#your-own-stage).

## Chạy thử một yêu cầu {#try-a-request}

`PipelineTrial` chạy một yêu cầu mẫu qua một layout và cho biết bước nào sẽ
quyết định nó và vì sao. Chỉ các bước được kiểm tra trong bộ nhớ mới chạy
(quy tắc IP, user agent và header, honeypot, probe quét lỗ hổng, các thành
phần, và bước của bạn nếu nó khai báo như vậy): quy tắc lưu trữ, trình thu
thập dữ liệu đáng tin cậy, quy tắc DNS ngược và các bộ lọc bị bỏ qua, nên
một lần chạy thử không đếm, không lưu và không tra cứu gì.

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## Xem thêm {#see-also}

- [Cách hoạt động](how-it-works.md): các bước và phán quyết của chúng.
- [Mở rộng](extending.md): các bước của riêng bạn, vốn cũng tham gia vào
  layout và việc kiểm tra thứ tự.
- [Cấu hình](configuration.md#run-time-settings): các cài đặt mà layout
  đọc.
