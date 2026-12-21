# Chạy trên nhiều máy chủ

[Tất cả tài liệu](README.md)

Shieldon chạy giống nhau trên một máy chủ hay trên nhiều máy chủ ứng dụng,
VM hoặc container phía sau một bộ cân bằng tải, và trong mỗi máy chủ đó với
bao nhiêu worker process và thread tùy theo máy chủ của bạn chạy, miễn là
chúng dùng chung các trạng thái bên dưới. Trang này liệt kê trạng thái nào
nằm ở đâu, những gì phải dùng chung, điều gì hỏng khi không dùng chung, và
cách chạy các tác vụ định kỳ cũng như cấu hình proxy tin cậy trên nhiều máy
chủ.

## Tóm tắt {#in-short}

Phía sau một bộ cân bằng tải, mọi máy chủ (và mọi worker process trên một
máy chủ) phải dùng chung một cơ sở dữ liệu cho quy tắc, log và cài đặt, một
kho bộ đếm, và cùng một secret của CAPTCHA. Nếu không, mỗi nơi tự đếm riêng
và một client rải yêu cầu qua các nơi đó sẽ lọt dưới các giới hạn. Hãy chạy
các tác vụ định kỳ (việc dọn dẹp, đồng bộ biên) trên một máy chủ.

## Trạng thái nằm ở đâu {#what-state-lives-where}

| Trạng thái | Nằm ở đâu | Dùng chung qua |
|---|---|---|
| Quy tắc (lệnh chặn, lệnh cho phép, lệnh chặn tạm thời và số lần thử nâng cấp của chúng) | cơ sở dữ liệu, `shieldon_rules` (`SqlRuleRepository`) | cơ sở dữ liệu |
| Log, nếu bạn ghi chúng | cơ sở dữ liệu, `shieldon_logs` (`SqlLogRepository`) | cơ sở dữ liệu |
| Cài đặt lúc chạy, thứ tự và các công tắc của pipeline | cơ sở dữ liệu, `shieldon_settings` (`SqlSettingsRepository`) | cơ sở dữ liệu; mỗi process đọc chúng khi khởi tạo các tầng của mình |
| Trạng thái đồng bộ biên (lần chạy cuối, các mục đang giữ) | cơ sở dữ liệu, `shieldon_edge_syncs`, `shieldon_edge_entries` | cơ sở dữ liệu |
| Bộ đếm của các bộ lọc (tần suất, cookie, referer, đa phiên), số lần thăm dò được đếm trước khi chặn, các pool giới hạn phiên, token CAPTCHA đã dùng, giới hạn số lần trượt của thanh trượt, ngân sách tra cứu và kết quả đã ghi nhớ của trình thu thập dữ liệu tin cậy, cơ chế chống tràn cảnh báo | kho bộ đếm (`SqlCounterStore` hoặc `CacheCounterStore`) | kho bộ đếm |
| Câu trả lời DNS cho quy tắc rDNS | cache mà bạn truyền cho `CachedResolver` | không cần gì: cache riêng mỗi máy chủ chỉ khiến tra cứu lại |
| Session id (các bộ lọc đa phiên và giới hạn phiên đếm theo nó) | cookie phiên của người truy cập, được đọc bởi hàm `session_id` của bạn | khóa ký phiên của framework, giống nhau trên mọi máy chủ |
| Token CAPTCHA | biểu mẫu của người truy cập, được ký bằng `secret` của trình điều khiển | cùng một secret trên mọi máy chủ |
| Bản thu nhỏ của các ảnh nền thanh trượt | `cache_directory`, trên ổ đĩa riêng của mỗi máy chủ | không cần gì: mỗi máy chủ giải mã một ảnh một lần |
| Tệp bẫy honeypot | tệp mà bạn truyền cho `TrapFile`, được commit cùng ứng dụng | quá trình deploy: mọi máy chủ nhận cùng một tệp |
| Dải địa chỉ biên, nếu được làm mới | thư mục mà bạn truyền cho `EdgeRanges.load()` | làm mới chúng trên mọi máy chủ, hoặc đặt thư mục trên bộ lưu trữ dùng chung |

CAPTCHA hình ảnh, proof-of-work và thanh trượt không lưu gì trong phiên:
token của chúng được ký theo IP của người truy cập và được đánh dấu đã dùng
trong kho bộ đếm, nên một token do một máy chủ cấp chỉ được máy chủ khác chấp
nhận khi mọi máy chủ có cùng `secret` và cùng kho bộ đếm. reCAPTCHA và
Turnstile được xác minh với nhà cung cấp.

Vẽ một CAPTCHA tốn CPU trên mỗi trang thử thách: CAPTCHA hình ảnh và thanh
trượt vẽ ảnh PNG bằng Python thuần, mỗi ảnh vài mili giây; proof of work
không tốn gì trên máy chủ, chi phí của nó nằm ở trình duyệt.

## Những gì phải dùng chung {#what-must-be-shared}

- **Một cơ sở dữ liệu** cho mọi máy chủ. Chạy `SqlSchema(db).create()` một
  lần mỗi lần deploy.
- **Một kho bộ đếm**: `SqlCounterStore` trên cùng cơ sở dữ liệu (nguyên tử),
  hoặc `CacheCounterStore` trên một cache mà mọi máy chủ đều truy cập được,
  chẳng hạn Redis (đọc rồi ghi, nên các yêu cầu tranh chấp có thể làm mất một
  lượt đếm). Một kho trong process (`InMemoryCounterStore`) chỉ đếm trong
  một worker process: với bốn worker, một client nhận được gấp bốn lần giới
  hạn.
- **Cùng một secret của CAPTCHA** trên mọi máy chủ, và cùng một khóa ký phiên
  cho các bộ lọc phiên. Các bộ lọc phiên đếm theo session id trong cookie
  của người truy cập, không bao giờ theo nội dung phiên, nên chúng cần kho bộ
  đếm dùng chung và một khóa ký, không cần backend phiên dùng chung hay
  sticky session.

## Điều gì hỏng khi không dùng chung {#what-breaks-when-it-is-not}

- **Mỗi process hoặc mỗi máy chủ một kho bộ đếm.** Mỗi nơi tự đếm riêng. Kẻ
  tấn công rải yêu cầu qua N worker sẽ gửi được gấp N lần giới hạn trước khi
  một bộ lọc kích hoạt; một token CAPTCHA đã dùng ở nơi này lại được chấp
  nhận ở nơi khác, và mỗi nơi tiêu ngân sách tra cứu trình thu thập dữ liệu
  tin cậy của riêng mình.
- **Cài đặt chỉ đọc một lần khi khởi động.** Một thay đổi được lưu bằng
  `UpdateSettings` tới ngay process đã thực hiện nó (qua
  `SettingsUpdated`), còn các process khác thì khi chúng khởi tạo lại các
  tầng; xem
  [Áp dụng thay đổi mà không cần khởi động lại](configuration.md#applying-changes-without-a-restart).
- **Hai lượt đồng bộ biên cùng lúc.** Kết quả đồng bộ cuối cùng vẫn hội tụ,
  nhưng một số nhà cung cấp từ chối các thay đổi đồng thời (Cloudflare cho
  phép một thao tác hàng loạt mỗi lần; AWS WAF và Azure kiểm tra lock
  token). Hãy chạy nó trên một máy chủ, hoặc tự giữ một khóa bao quanh nó.
- **Mỗi máy chủ một secret CAPTCHA khác nhau.** Một token được ký trên máy
  chủ này sẽ bị từ chối trên máy chủ khác, và người truy cập thấy thông báo
  "the check failed".

## Lập lịch {#scheduling}

Chạy các tác vụ định kỳ từ cron, systemd timer hoặc bộ lập lịch của hàng đợi
tác vụ, trên một máy chủ:

| Tác vụ | Tần suất |
|---|---|
| `PruneExpired(...)(log_days=30)` và `counters.prune()` | Hằng ngày. Xem [Việc dọn dẹp](actions.md#the-clean-up). |
| Đồng bộ biên (`EdgeSync.run()` hoặc `SyncEdge`) | Vài phút một lần. Xem [Tường lửa biên](edge-firewalls.md#setting-it-up). |
| `alerts.flush()`, khi có cơ chế chống tràn | Ít nhất một lần mỗi khung thời gian chống tràn. Xem [Cảnh báo](alerts.md#how-alerts-are-sent). |
| Làm mới dải địa chỉ biên (`EdgeRanges.write()`) | Hằng tuần, trên mọi máy chủ hoặc vào bộ lưu trữ dùng chung. |

## Proxy tin cậy phía sau bộ cân bằng tải và biên {#trusted-proxies-behind-a-load-balancer-and-an-edge}

Địa chỉ của client phải được giữ nguyên qua mọi chặng:

- **Chỉ có bộ cân bằng tải.** Liệt kê các địa chỉ hoặc subnet của nó trong
  `VisitorFactory(trusted_proxies=[...])`.
- **Một biên (Cloudflare, CloudFront, Google, Azure Front Door) đứng trước
  bộ cân bằng tải.** Dùng `VisitorFactory.for_edge(edge, proxies=[...])`
  với subnet của bộ cân bằng tải trong `proxies`: khi đó Shieldon tin cậy
  các dải của biên và bộ cân bằng tải của bạn, rồi duyệt `X-Forwarded-For`
  từ phải sang, vượt qua cả hai. Xem
  [Tường lửa biên](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- Hãy cấu hình cả cơ chế xử lý proxy của framework cho phần còn lại của ứng
  dụng, và chỉ cho phép truy cập các máy chủ qua bộ cân bằng tải, nếu không
  một client có thể kết nối trực tiếp và khai bất kỳ địa chỉ nào nó muốn
  trong header.
- Liệt kê địa chỉ của các máy chủ, bộ cân bằng tải và NAT gateway trong danh
  sách IP cho phép và trong `never_block` của đồng bộ biên, để chúng không
  bao giờ bị chặn hay bị đẩy lên biên.

## Xem thêm {#see-also}

- [Cài đặt](installation.md).
- [Lưu trữ](storage.md).
