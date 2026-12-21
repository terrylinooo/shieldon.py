# Honeypot

[Tất cả tài liệu](README.md)

Các trình quét thường trích xuất các endpoint API từ script của một trang
web rồi gửi yêu cầu thử chúng. Honeypot tạo sẵn một vài endpoint cho chúng
tìm thấy: các URL mồi nhử trông giống endpoint thanh toán, đơn hàng và tài
khoản, được giấu trong JavaScript đã build của bạn, mà không một người thật
nào từng gọi tới. Trang này trình bày điều gì xảy ra khi một URL như vậy bị
gọi, các yêu cầu bị từ chối nhưng không bị cấm, cách thiết lập bẫy, và cách
duy trì hoạt động của chúng.

![Honeypot: TrapGenerator ghi các đường dẫn mồi nhử vào shieldon-honeypot.json; bước build front-end của bạn ghi chúng vào JavaScript đã build; trình quét gọi tới một URL mồi nhử sẽ đến middleware và bị từ chối và cấm, còn yêu cầu cross-site từ trình duyệt bị từ chối nhưng mặc định không bị cấm.](../../images/honeypot.svg)

## Tác dụng của một bẫy {#what-a-trap-does}

Mọi yêu cầu tới một bẫy, với bất kỳ phương thức nào, đều bị từ chối và địa
chỉ đó bị cấm trong `ban_seconds` (một ngày; `None` để cấm vĩnh viễn, đồng
thời đẩy lệnh cấm lên [tường lửa biên](edge-firewalls.md); lệnh cấm có thời
hạn chỉ nằm trong ứng dụng). Yêu cầu nhận lý do `honeypot` và phát
[cảnh báo](alerts.md) với sự kiện `honeypot_ban`. Bước này chỉ yêu cầu lệnh
cấm: hãy truyền cho `Firewall` một `RequestedBans` để lưu nó.

## Các lượt truy cập không bị cấm {#hits-that-do-not-ban}

Một số lượt truy cập bị từ chối nhưng không bị cấm, để không ai có thể lợi
dụng honeypot chống lại chính khách truy cập của bạn:

- Yêu cầu từ trình duyệt không phải do script của chính trang web gọi qua
  fetch: chỉ những yêu cầu có `Sec-Fetch-Site` là `same-origin` (hoặc
  `none`), `Sec-Fetch-Dest` là `empty`, `Sec-Fetch-Mode` là `cors` (hoặc
  `same-origin`) và không có `Sec-Purpose` mới bị cấm. Thẻ `<img>` trên một
  trang web khác trỏ vào bẫy, một liên kết dẫn tới bẫy, hay `<a ping>` hoặc
  `<link rel=prefetch>` trong HTML do người dùng của bạn đăng lên sẽ không
  làm ai bị cấm. Yêu cầu không gửi kèm bất kỳ header nào trong số này (trình
  quét, script, client dòng lệnh) sẽ bị cấm, trừ khi nó gửi `Sec-Purpose`
  (prefetch hoặc prerender).

  Các header này chỉ là lời khai của client: một trình quét gửi
  `Sec-Fetch-Site: cross-site` trong mọi yêu cầu sẽ thoát khỏi lệnh cấm.
  Từng yêu cầu của nó tới bẫy vẫn bị từ chối, nhưng địa chỉ của nó không bị
  cấm trên phần còn lại của trang web. Để vẫn cấm nó, hãy truyền
  `ban_cross_site=True`: khi đó yêu cầu khai `Sec-Fetch-Site: cross-site`
  hoặc `same-site` sẽ bị cấm bất kể các header khác nói gì. Cái giá phải
  trả chính là kiểu tấn công mà chế độ mặc định ngăn chặn: bất kỳ trang nào
  khách truy cập của bạn mở đều có thể đặt một bẫy vào thẻ `<img>` để khiến
  họ bị cấm. Vì bẫy được giấu trong script của bạn, một trang bên ngoài phải
  đọc bundle của bạn mới tìm thấy nó; xem
  [Cấm yêu cầu gửi từ trang khác](cross-site-bans.md).
- Địa chỉ nội bộ (loopback, mạng riêng, CGNAT). Đứng sau một proxy mà
  `VisitorFactory` không tin cậy, mọi client đều trông giống proxy; cấm nó
  sẽ cấm tất cả mọi người. Hãy cấu hình tin cậy proxy trước; xem
  [Cài đặt](installation.md#behind-a-cdn-or-a-load-balancer).

## Thiết lập {#setting-it-up}

1. Tạo tệp bẫy một lần và commit nó cùng ứng dụng:

   ```python
   from shieldon.honeypot.trap_file import TrapFile
   from shieldon.honeypot.trap_generator import TrapGenerator

   traps = TrapFile("/srv/myapp/shieldon-honeypot.json")
   # 12 traps around the default keywords (payment, order, paypal, invoice, ...),
   # leaving out any path your app already serves.
   traps.write(TrapGenerator().generate(12, allowed=lambda path: not path.startswith("/api/")))
   # Or your own keywords:
   traps.write(TrapGenerator().generate(20, ["paypal", "invoice"]))
   ```

   Thao tác này ghi các đường dẫn như `/api/v2/payments/paypal/capture/8f3a1c`
   hoặc `/billing/invoices/2210984/pdf`, mỗi đường dẫn kèm một tên
   (`paymentsPaypalCapture`). `allowed` cho biết một đường dẫn có được dùng
   hay không: hãy từ chối các đường dẫn mà ứng dụng của bạn đang phục vụ, và
   bộ sinh sẽ tạo một đường dẫn khác.

2. Đưa các đường dẫn vào JavaScript đã build của bạn, nơi trình quét tìm
   kiếm và không trang nào gọi tới chúng. Tệp là JSON thuần; hãy đọc nó
   trong bước build và ghi ra một module mà bundle của bạn import, chẳng hạn
   một bảng endpoint:

   ```python
   import json
   from pathlib import Path

   trap_set = traps.load()  # None when the file is missing or unusable
   endpoints = {trap.name: trap.path for trap in trap_set.traps}
   Path("/srv/myapp/assets/endpoints.js").write_text(
       "export const endpoints = " + json.dumps(endpoints, indent=2) + ";\n"
   )
   ```

   Hãy import nó từ một script mà các trang của bạn tải (và tham chiếu tới
   nó, để bundler giữ lại), dưới dạng các chuỗi mà bất kỳ trình quét nào đọc
   script cũng sẽ tưởng là endpoint. Đoạn mã này không bao giờ được gọi: nó
   không gửi yêu cầu nào.

3. Đặt `HoneypotRule` vào quy trình kiểm tra, bên dưới quy tắc IP và quy tắc
   lưu trữ, rồi truyền cho `Firewall` một `RequestedBans`:

   ```python
   from shieldon.inspection.rules.honeypot_rule import HoneypotRule
   from shieldon.rules.requested_bans import RequestedBans

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           # None bans for good. No crawler is spared: pass crawlers
           # (TrustedBot.defaults()) only with a TrustedBotRule above that denies impostors.
           HoneypotRule(traps, ban_seconds=86400),
           # ...
       ]
   )

   firewall = Firewall(
       pipeline,
       temporary_bans=TemporaryBans(rules, clock, seconds=3600),
       requested_bans=RequestedBans(rules, clock),
   )
   ```

4. Triển khai, kèm theo tệp bẫy. Middleware nhìn thấy mọi yêu cầu, nên một
   bẫy luôn tới được bước này bất kể các route của bạn là gì; không cần thêm
   route nào. Trên [nhiều máy chủ](several-servers.md), tệp được phát hành
   cùng mỗi lần triển khai, giống như mã nguồn.

## Quản lý bẫy {#managing-the-traps}

Hãy giữ một `TrapFile` cho cả tiến trình: nó đọc tệp một lần và giữ lại nội
dung đã đọc chừng nào tệp còn không đổi, nên mỗi yêu cầu chỉ tốn một lần
`stat()`. `traps.problem()` cho biết vì sao một tệp không dùng được (không
tồn tại, không đọc được, không phải tập bẫy hợp lệ); `traps.load()` không
bao giờ phát sinh ngoại lệ, và khi không có bẫy nào, bước này cho tất cả mọi
người đi qua.

Để thay bộ bẫy mới, hãy ghi một tệp mới, build lại front end và triển khai
cả hai cùng lúc. Bước này đọc tệp mới ở yêu cầu tiếp theo. Một yêu cầu khớp
với bẫy bất kể chữ hoa chữ thường và phương thức, sau khi bỏ chuỗi truy vấn
và dấu `/` ở cuối.

## Vị trí trong thứ tự thực thi {#where-it-sits-in-the-order}

Hãy giữ `HoneypotRule` bên dưới quy tắc IP, quy tắc lưu trữ và trình thu
thập dữ liệu đáng tin cậy ([kiểm tra thứ tự](rule-components.md#the-order-check)
sẽ cảnh báo nếu không như vậy): địa chỉ được cho phép và trình thu thập dữ
liệu đáng tin cậy, vốn render script và có thể đi theo một URL mà nó tìm
thấy, sẽ bỏ qua bước này.

Client tự xưng user agent của một trình thu thập dữ liệu (một trong các
`crawlers` bạn truyền vào) mà bước trình thu thập dữ liệu đáng tin cậy không
xác minh được (đã hết hạn mức tra cứu, hoặc DNS bị lỗi) sẽ bị cấm tối đa 10
phút; nếu không có bước đó ở phía trên, không có gì kiểm tra lời khai này,
nên hãy để trống `crawlers` và nó sẽ bị cấm như bất kỳ ai. Khách truy cập
đang bị cấm tạm thời sẽ nhận trang thử thách khi chạm vào bẫy, như trên bất
kỳ trang nào: lệnh cấm đến sau lệnh cấm tạm thời. Hãy cho phép các công cụ
giám sát và trình quét bảo mật của chính bạn trước khi trỏ chúng vào trang
web.

## Xem thêm {#see-also}

- [Probe quét lỗ hổng](scanner-probes.md): bước còn lại cấm vì một URL mà
  không khách truy cập nào yêu cầu.
- [Cấm yêu cầu gửi từ trang khác](cross-site-bans.md).
