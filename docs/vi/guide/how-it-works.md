# Cách hoạt động

[Tất cả tài liệu](README.md)

Trang này giải thích những gì Shieldon thực hiện với một yêu cầu: các thuật
ngữ sử dụng, các lớp phòng thủ, quy trình kiểm tra mà mọi yêu cầu đi qua, các
phán quyết có thể đưa ra, các quy tắc và bộ lọc giúp đưa ra phán quyết đó,
cùng các lệnh cấm tiếp theo. Những trang được liên kết từ đây trình bày chi
tiết từng phần.

## Thuật ngữ {#terms}

| Thuật ngữ | Ý nghĩa |
|---|---|
| Bước (Stage) | Một bước trong quy trình kiểm tra: là một quy tắc hoặc một bộ lọc. |
| Quy tắc (Rule) | Một bước ra quyết định dựa trên đặc điểm của yêu cầu (địa chỉ, user agent, header, đường dẫn). |
| Bộ lọc (Filter) | Một bước ra quyết định dựa trên hành vi của client theo thời gian (số lượt đếm của nó). |
| Thành phần (Component) | Một bước được xây dựng từ dữ liệu thay vì mã nguồn (các điều kiện và một hành động); xem [Thành phần quy tắc](rule-components.md). |
| Phán quyết (Verdict) | Kết quả một bước đưa ra: allow, deny, challenge hoặc queue. |
| Bị chặn (Blocked) | Một yêu cầu nhận được bất kỳ phán quyết nào khác allow. |
| Trình thu thập dữ liệu đáng tin cậy (Trusted crawler) | Trình thu thập dữ liệu của công cụ tìm kiếm (Google, Bing và các công cụ khác) được xác minh qua DNS. |
| Lệnh cấm tạm thời (Temporary ban) | Lệnh cấm bắt đầu khi một bước (thường là bộ lọc) thử thách khách truy cập; lệnh cấm kết thúc sau một khoảng thời gian, hoặc khi khách truy cập giải thành công CAPTCHA. |
| Lệnh cấm vĩnh viễn (Permanent ban) | Lệnh cấm không bao giờ tự kết thúc và CAPTCHA không thể gỡ bỏ: gồm lệnh cấm leo thang, lệnh cấm thủ công không có thời hạn, hoặc lệnh cấm do một bước yêu cầu mà không có thời hạn. Các lệnh này, cùng lệnh cấm thủ công có thời hạn, có thể được đẩy lên [tường lửa biên](edge-firewalls.md). |
| Lệnh cấm thủ công (Manual ban) | Lệnh cấm do mã nguồn của bạn tạo bằng `BanIp`, có hoặc không có thời hạn. CAPTCHA không thể gỡ bỏ lệnh cấm này. |
| Lệnh cấm do bước yêu cầu (Stage-requested ban) | Lệnh cấm mà một bước yêu cầu khi từ chối, chẳng hạn như của honeypot: mặc định trong một ngày, hoặc không có thời hạn. |

## Các lớp phòng thủ {#layers}

![Các lớp phòng thủ của Shieldon: yêu cầu đi qua danh sách chặn ở tầng biên (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF) nơi loại bỏ các client bị cấm, sau đó qua lớp máy chủ tùy chọn chạy fail2ban, rồi đến middleware ASGI hoặc WSGI và quy trình kiểm tra của ứng dụng Python trả về allow, deny 403, challenge CAPTCHA hoặc queue 503; các lệnh cấm có thời hạn lưu lại trong ứng dụng, còn lệnh cấm vĩnh viễn (do leo thang, tắt theo mặc định) và lệnh cấm thủ công được đẩy lên tầng biên và có thể được ghi ra tệp nhật ký cho fail2ban.](../../images/layers.svg)

Shieldon phòng thủ theo từng lớp. Từ ngoài vào trong, một yêu cầu sẽ lần lượt
đi qua:

- **Tầng biên (Edge).** Cloudflare, AWS WAF, Google Cloud Armor hoặc Azure
  WAF, đứng trước máy chủ. Các lệnh cấm vĩnh viễn có thể được đẩy lên đây để
  client bị cấm bị loại bỏ trước khi tiêu tốn bất kỳ tài nguyên nào của máy
  chủ. Phía sau tầng biên, Shieldon đọc địa chỉ thực của client từ header của
  edge. Xem [Tường lửa biên](edge-firewalls.md).
- **Máy chủ (Server)** (tùy chọn). fail2ban, nằm giữa tầng biên và ứng dụng.
  Shieldon không bao giờ tự ý sửa tường lửa riêng của máy chủ, nhưng vài
  dòng mã của chính bạn có thể ghi mỗi lệnh cấm vĩnh viễn vào một tệp nhật ký
  để fail2ban đọc, giúp tường lửa của máy chủ chặn client trước khi Python
  kịp chạy. Cách này phù hợp với một máy chủ đơn lẻ mà khách truy cập kết nối
  trực tiếp; phía sau tầng biên, máy chủ chỉ nhìn thấy địa chỉ của tầng biên.
  Xem [fail2ban](fail2ban.md).
- **Ứng dụng (Application).** Middleware chạy phía trước mã nguồn của bạn.
  Các quy tắc của nó quyết định dựa trên đặc điểm của yêu cầu, còn các bộ lọc
  quyết định dựa trên hành vi của client; một client đáng ngờ sẽ nhận CAPTCHA
  và một lệnh cấm tạm thời, và nếu tiếp tục vi phạm có thể bị cấm vĩnh viễn.

## Quy trình kiểm tra {#the-inspection-pipeline}

![Cách một yêu cầu đi qua quy trình kiểm tra: các bước chạy theo thứ tự, quy tắc IP và các quy tắc đã lưu trước, tiếp đến là trình thu thập dữ liệu đáng tin cậy, honeypot, probe quét lỗ hổng và các quy tắc khác, rồi đến các bộ lọc; bước đầu tiên trả về phán quyết sẽ quyết định kết quả; allow cho yêu cầu đi tiếp vào ứng dụng, deny trả về 403, challenge hiển thị CAPTCHA và bắt đầu lệnh cấm tạm thời, queue trả về 503; một yêu cầu không có bước nào ra quyết định sẽ được cho phép.](../../images/pipeline.svg)

Mỗi yêu cầu được chuyển thành một đối tượng `Visitor` (IP, user agent,
header, session, phương thức, đường dẫn), do `VisitorFactory` xây dựng từ
WSGI environ hoặc ASGI scope. `Firewall` đưa nó qua `InspectionPipeline`:
các bước bạn liệt kê, chạy theo thứ tự. Bước đầu tiên trả về phán quyết sẽ
định đoạt kết quả; khách truy cập vượt qua tất cả các bước sẽ được cho phép.

Thứ tự hợp lý cho các bước có sẵn của Shieldon (`BuiltinStages.CLASSES`),
cũng là thứ tự mặc định của gói PHP:

| Bước | Bật trong mặc định của gói PHP | Căn cứ ra quyết định |
|---|---|---|
| `IpRule` | Có | Danh sách cho phép và từ chối theo IP. |
| `RuleListRule` | Có | Các lệnh cho phép và lệnh cấm lưu trong cơ sở dữ liệu. |
| `TrustedBotRule` | Có | Các trình thu thập dữ liệu đáng tin cậy: công cụ tìm kiếm được xác minh qua DNS. |
| `HoneypotRule` | Có (không làm gì cho đến khi tệp bẫy tồn tại) | Yêu cầu gửi tới một [URL mồi nhử](honeypot.md). |
| `ProbeRule` | Có | Đường dẫn mà các [trình quét lỗ hổng](scanner-probes.md) thường thử. |
| `UserAgentRule` | Có | Chuỗi user agent. |
| `HeaderRule` | Có (các danh sách ban đầu trống) | Các header của yêu cầu. |
| `RdnsRule` | Không | Tên DNS ngược (reverse DNS) của client. |
| `FrequencyFilter` | Có | Số lượng yêu cầu mà client đã gửi. |
| `CookieFilter` | Không | Client có chạy đoạn mã [cookie JavaScript](javascript-cookie.md) hay không. |
| `RefererFilter` | Không | Các yêu cầu không có `Referer`. |
| `MultiSessionFilter` | Không | Số phiên làm việc (session) trên mỗi client. |
| `SessionLimitFilter` | Không | Số lượng khách truy cập trực tuyến cùng một lúc. |

Trong Python, quy trình kiểm tra chứa đúng những bước bạn liệt kê. Hãy giữ
các quy tắc ở trước các bộ lọc: một IP được phép hoặc một trình thu thập dữ
liệu đáng tin cậy sẽ bỏ qua mọi bước đứng sau quy tắc đó. `OrderJudge` kiểm
tra một thứ tự và chỉ ra những lỗi nó tìm thấy; xem
[Thành phần quy tắc](rule-components.md#the-order-check). Một yêu cầu không
được bước nào quyết định sẽ nhận `Verdict.undecided_allow()`, tức là một
phán quyết allow: hãy kiểm tra phán quyết bằng `verdict.is_allowed()`, đừng
bao giờ so sánh nó với `Verdict.allow()`.

## Phán quyết {#verdicts}

| Phán quyết | Khách truy cập nhận được gì từ middleware |
|---|---|
| allow | Ứng dụng của bạn. |
| deny | Trang 403. |
| challenge | Trang 403 kèm [CAPTCHA](captcha.md). Giải xong sẽ gỡ lệnh cấm tạm thời của khách truy cập, đặt lại bộ đếm của họ và đưa họ quay lại trang đã yêu cầu. |
| queue | Trang 503 thông báo trang web đang bận (đạt giới hạn trực tuyến). |

Header `Retry-After` cũng được gửi kèm các trang 403 khi lệnh chặn có thời
hạn kết thúc, một cách có chủ đích: lệnh cấm tạm thời sẽ hết hạn, và đó là
header mà các client vốn quen đọc cho thông điệp "hãy quay lại sau". Với
khách truy cập vừa chạm ngưỡng một bộ lọc, giá trị đó là độ dài của lệnh cấm
tạm thời, không phải cửa sổ thời gian của bộ lọc.

Các mã lý do nội bộ (như `minutely_limit`) không bao giờ được hiển thị trừ
khi bạn truyền `DefaultPages(show_reason=True)`: tính năng này hữu ích cho
việc hỗ trợ người dùng, nhưng lại tiết lộ cho bot thu thập dữ liệu biết nó đã
chạm giới hạn nào. Xem [Cấu hình](configuration.md#the-pages-visitors-see).

## Quy tắc {#rules}

**Quy tắc** quyết định dựa trên đặc điểm của yêu cầu:

- `IpRule`: địa chỉ IPv4, IPv6 và các dải CIDR. Danh sách cho phép được ưu
  tiên; `deny_all=True` từ chối mọi địa chỉ không nằm trong danh sách cho
  phép.
- `RuleListRule`: các lệnh cho phép và lệnh cấm lưu trong cơ sở dữ liệu (cho
  phép và cấm thủ công, lệnh cấm tạm thời, các lệnh cấm do bước kiểm tra yêu
  cầu). Truyền cho nó một `Escalation` để biến lệnh cấm tạm thời thành lệnh
  cấm vĩnh viễn (xem bên dưới).
- `TrustedBotRule`: Google, Bing, Yahoo, Yandex, Facebook và Twitter, cùng
  bất kỳ trình thu thập dữ liệu nào bạn thêm vào, được xác minh bằng DNS
  ngược và DNS xuôi. Trình thu thập dữ liệu đáng tin cậy được cho phép; kẻ
  giả mạo dùng user agent của chúng sẽ bị từ chối. Kết quả cho mỗi địa chỉ
  được ghi nhớ lại, và các địa chỉ mới được xác minh trong phạm vi ngân sách
  tra cứu trên mỗi client và trên toàn hệ thống, để một đợt tràn ngập trình
  thu thập giả mạo không thể làm nghẽn toàn bộ worker vào việc tra cứu DNS.
- `HoneypotRule`: cấm client yêu cầu một URL mồi nhử; xem
  [Honeypot](honeypot.md).
- `ProbeRule`: từ chối các đường dẫn mà trình quét lỗ hổng thường thử, chẳng
  hạn như `/.env` hoặc `/wp-login.php`, và cấm client nếu tiếp tục thử; xem
  [Probe quét lỗ hổng](scanner-probes.md).
- `UserAgentRule`: các đoạn chuỗi trong user agent bị từ chối, và tùy chọn
  từ chối user agent rỗng.
- `HeaderRule`: các giá trị header bị từ chối, và các header mà mọi trình
  duyệt đều gửi mà một yêu cầu bắt buộc phải có.
- `RdnsRule`: từ chối các tên máy chủ thuộc những tên miền bạn liệt kê, và
  tùy chọn từ chối các client không có tên máy chủ hoặc có tên máy chủ không
  phân giải ngược lại đúng IP. Quy tắc này tra cứu DNS trên mọi yêu cầu (được
  cache theo từng địa chỉ khi bạn truyền cho nó một `CachedResolver`) mà không
  có ngân sách tra cứu, vì vậy chỉ dùng nó phía sau một lớp có cơ chế giới hạn
  điều đó, như CDN hoặc giới hạn tần suất của proxy.

[Cấu hình](configuration.md#the-stages) liệt kê các tùy chọn của từng quy
tắc.

## Bộ lọc {#filters}

**Bộ lọc** đếm hành vi của từng client và thử thách client nào vượt ngưỡng
giới hạn:

- `FrequencyFilter`: số yêu cầu mỗi giây, mỗi phút, mỗi giờ và mỗi ngày
  (`None`, giá trị mặc định, tắt một giới hạn).
- `CookieFilter`: một cookie được thiết lập bởi JavaScript; xem
  [Cookie JavaScript](javascript-cookie.md).
- `RefererFilter`: các yêu cầu không có `Referer`.
- `MultiSessionFilter`: số phiên riêng biệt trên mỗi client. Hãy truyền cho
  middleware một hàm `session_id`; xem
  [Middleware và framework](middleware.md#sessions).
- `SessionLimitFilter`: số khách truy cập trực tuyến cùng lúc. Thay vì thử
  thách, khách truy cập vượt ngưỡng sẽ được xếp hàng (mã 503). Khách truy cập
  được đếm theo session, vì vậy một bot bỏ qua session cookie sẽ chiếm một chỗ
  mới trên mỗi yêu cầu: hãy giữ bộ lọc tần suất ở phía trước.

Một client được xác định là một địa chỉ IPv4 hoặc một mạng IPv6 (mặc định là
`/64`, `ipv6_prefix`). Số lượt đếm được lưu trong kho lưu trữ bộ đếm, nơi mọi
worker phải dùng chung: `SqlCounterStore`, hoặc `CacheCounterStore` trên một
cache của riêng bạn. Xem [Lưu trữ](storage.md#counter-stores).

## Lệnh cấm {#bans}

- **Lệnh cấm tạm thời.** Truyền cho `Firewall` một `TemporaryBans`, khi đó
  khách truy cập bị một bước (thường là bộ lọc) thử thách sẽ bị cấm trong
  `seconds` của nó (một giờ) và nhìn thấy trang CAPTCHA trên mọi yêu cầu cho
  đến khi giải xong hoặc lệnh cấm kết thúc. Nếu không có nó, thử thách chỉ
  kéo dài đúng bằng cửa sổ thời gian đã bị kích hoạt.
- **Leo thang** (tắt trừ khi bạn truyền cho `RuleListRule` một
  `Escalation`). Khách truy cập đang bị cấm mà vẫn liên tục gửi yêu cầu dồn
  dập sẽ bị cấm vĩnh viễn: `attempts` (10) yêu cầu, mỗi yêu cầu cách lần
  trước tối đa `within` (5) giây; khoảng nghỉ dài hơn `reset_after` (1.800)
  giây sẽ đếm lại từ đầu. Tính năng này tốn một lần ghi cơ sở dữ liệu cho mỗi
  yêu cầu từ khách truy cập đang bị cấm. Hãy thận trọng khi dùng: lệnh cấm
  vĩnh viễn không bao giờ hết hạn, và người dùng thật cũng có thể vô tình
  chạm ngưỡng (ai đó tải lại trang thử thách, ứng dụng một trang (SPA) gửi
  nhiều yêu cầu trên mỗi màn hình, nhiều người dùng dùng chung một địa chỉ
  IP, trình thu thập của mạng xã hội tải một liên kết nhiều lần). Các câu trả
  lời CAPTCHA không được tính: middleware tiếp nhận biểu mẫu thử thách mà
  không kiểm tra nó.
- **Lệnh cấm thủ công** được tạo bằng `BanIp` và gỡ bỏ bằng `UnbanIp`; xem
  [Lệnh cấm, lệnh cho phép và dọn dẹp](actions.md). CAPTCHA không thể gỡ bỏ
  chúng.
- **Lệnh cấm do bước kiểm tra yêu cầu.** [Honeypot](honeypot.md) và
  [probe quét lỗ hổng](scanner-probes.md) tự cấm client, mặc định trong một
  ngày, thông qua `RequestedBans` mà bạn truyền cho `Firewall`; một
  [bước của riêng bạn](extending.md#asking-for-a-ban) cũng có thể làm vậy.

```python
from shieldon.rules.escalation import Escalation
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock, Escalation(attempts=10, within=5, reset_after=1800)),
        # ...
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

Các lệnh cấm được đọc bởi `RuleListRule`. Nếu quy trình kiểm tra không có
bước này, lệnh cấm tạm thời vẫn được lưu trữ nhưng không có gì thực thi
chúng, vì vậy hãy bỏ luôn cả `TemporaryBans`. Các lệnh cấm vĩnh viễn có thể
được đẩy lên [tường lửa biên](edge-firewalls.md) và tới
[fail2ban](fail2ban.md).

## Xem thêm {#see-also}

- [Thành phần quy tắc](rule-components.md): sắp xếp thứ tự, bật/tắt các
  bước, và tự xây dựng bước từ dữ liệu.
- [Cấu hình](configuration.md): từng tùy chọn của các quy tắc, bộ lọc và
  lệnh cấm.
- [Giới hạn đã biết](known-limitations.md).
