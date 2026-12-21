# Trình điều khiển CAPTCHA

[Tất cả tài liệu](README.md)

Người truy cập bị thử thách sẽ nhìn thấy một trang có CAPTCHA. Việc giải đúng
sẽ gỡ bỏ lệnh chặn tạm thời và đặt lại bộ đếm của các bộ lọc, để yêu cầu tiếp
theo đi qua. Trang này so sánh các trình điều khiển, giải thích cách các trình
điều khiển tự lưu trữ (self-hosted) quản lý token, đồng thời trình bày chi
tiết về proof of work và câu đố thanh trượt (slider puzzle): mỗi loại chứng
minh được gì, không ngăn được gì, và tiêu tốn bao nhiêu.

## Chọn trình điều khiển {#choosing-a-driver}

Truyền cho `Guard` trình điều khiển mà người truy cập bị thử thách phải giải,
cùng với `ResolveChallenge` dùng để kiểm tra câu trả lời:

| Trình điều khiển | Người truy cập làm gì | Bên thứ ba |
|---|---|---|
| `ImageCaptcha` | Nhập các ký tự trong một hình ảnh. | Không. |
| `ProofOfWorkCaptcha` | Không làm gì: trình duyệt tính toán trong giây lát rồi tự gửi biểu mẫu. | Không. |
| `SliderCaptcha` | Kéo mảnh ghép vào ô trống của bức ảnh (hoặc dùng các phím mũi tên). | Không. |
| `ReCaptcha`, `ReCaptchaV3` | Đánh dấu vào hộp kiểm của Google, hoặc không làm gì (v3 chấm điểm ở chế độ nền). | Google. |
| `Turnstile` | Thường không cần làm gì; Cloudflare tự quyết định. | Cloudflare. |

```python
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.captcha.proof_of_work_captcha import ProofOfWorkCaptcha
from shieldon.captcha.re_captcha import ReCaptcha
from shieldon.captcha.re_captcha_v3 import ReCaptchaV3
from shieldon.captcha.slider_captcha import SliderCaptcha
from shieldon.captcha.turnstile import Turnstile
from shieldon.captcha.urllib_form_poster import UrllibFormPoster
from shieldon.http_client.urllib_client import UrllibClient

secret = config.CAPTCHA_SECRET  # at least 16 bytes: secrets.token_urlsafe(32)

captcha = ImageCaptcha(secret, counters, clock)
captcha = ProofOfWorkCaptcha(secret, counters, clock, max_number=250_000)
captcha = SliderCaptcha(secret, counters, clock, cache_directory="/var/cache/myapp/shieldon")

# reCAPTCHA and Turnstile verify the answer with the provider, here within 5 seconds.
poster = UrllibFormPoster(UrllibClient(timeout=5))
captcha = ReCaptcha(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY)
captcha = ReCaptchaV3(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY, min_score=0.5)
captcha = Turnstile(poster, config.TURNSTILE_SITE_KEY, config.TURNSTILE_SECRET_KEY)

guard = Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))
```

- Các trình điều khiển hình ảnh và thanh trượt vẽ ảnh bằng một bộ mã hóa PNG
  nhỏ viết bằng thư viện chuẩn; không cần cài đặt thêm gì.
- Với `ReCaptchaV3`, một người truy cập có điểm dưới `min_score` (0.5) sẽ
  không có câu đố dự phòng và liên tục thấy thông báo "kiểm tra thất bại" cho
  đến khi hết thời gian chặn, nên đừng chỉ dựa vào nó cho những trang mà người
  dùng bắt buộc phải truy cập được.
- Các script của nhà cung cấp phải được cho phép trong
  Content-Security-Policy của bạn; hãy truyền nonce của bạn trong
  `FormOptions` mà `Guard(form_options=...)` trả về (xem
  [Cấu hình](configuration.md#the-pages-visitors-see)).
- Để thêm trình điều khiển của riêng bạn, hãy xem
  [Mở rộng](extending.md#your-own-captcha).

## Biểu mẫu thử thách {#the-challenge-form}

Biểu mẫu của middleware gửi tới `/shieldon/challenge` (nằm dưới điểm gắn kết
của ứng dụng; `Guard(challenge_path=...)` thay đổi đường dẫn này) kèm trang
cần quay lại trong trường `return`, và chuyển hướng về đó khi đã giải xong.
Middleware tự trả lời yêu cầu POST đó mà không kiểm tra nó, giống như route
thử thách của gói PHP, nên một câu trả lời không bao giờ bị tính vào người
truy cập (bởi các bộ lọc hay cơ chế nâng cấp mức chặn) và không bao giờ được
ghi nhật ký như một lượt truy cập bị chặn. Nó không cần session hay CSRF
token: nó chỉ tác động lên IP đang gửi yêu cầu, và chỉ sau khi CAPTCHA đã
được giải.

Mỗi câu trả lời tốn của máy chủ một lần kiểm tra; token của các trình điều
khiển tự lưu trữ chỉ có giá trị cho một lần thử, và giới hạn số lần trượt của
thanh trượt (bên dưới) giữ chân một client sau vài câu trả lời sai. Gói PHP
giới hạn route thử thách của nó ở 10 câu trả lời mỗi phút; middleware không
làm được điều đó, nên để giới hạn tần suất một client được phép trả lời, hãy
đặt giới hạn tốc độ cho các yêu cầu POST tới đường dẫn thử thách trong proxy
của bạn (ví dụ `limit_req` của nginx).

## Token tự lưu trữ {#self-hosted-tokens}

Ba trình điều khiển tự lưu trữ không lưu session: biểu mẫu mang theo một
token gắn với IP của người truy cập, chỉ có giá trị cho một lần thử và được
tiêu thụ trong kho đếm. Nó được ký bằng `secret` mà bạn truyền cho trình điều
khiển, dài ít nhất 16 byte, giữ trên máy chủ. Khi chạy trên nhiều máy chủ, mỗi
máy chủ cần có cùng khóa bí mật và cùng kho đếm; xem
[Chạy trên nhiều máy chủ](several-servers.md).

## Proof of work {#proof-of-work}

Proof of work (`ProofOfWorkCaptcha`) hoạt động theo tinh thần của
[ALTCHA](https://altcha.org/): trang công bố mã băm SHA-256 của một salt ngẫu
nhiên và một con số bí mật, rồi một đoạn script trong trình duyệt thử các số
cho đến khi tìm ra nó, sau đó gửi biểu mẫu; máy chủ kiểm tra đáp án bằng một
phép băm. Đoạn script được nhúng trực tiếp trong trang, kể cả trên các trang
HTTP; không có tệp bên ngoài, cookie hay theo dõi nào.

- Điều nó chứng minh là client có chạy JavaScript; việc đốt CPU không phải
  mục đích chính. Một trình giải bằng script (chạy cùng phép tìm kiếm bằng mã
  máy) chỉ tốn vài mili-giây cho mỗi token, và khi giải xong nó gỡ thử thách
  rồi đặt lại bộ đếm của các bộ lọc, nên một client như vậy chỉ bị kìm lại
  bởi giới hạn tốc độ đối với các câu trả lời; cơ chế nâng cấp mức chặn cũng
  không bắt được nó. Để ngăn scraper, hãy dùng `ImageCaptcha`, `Turnstile`
  hoặc `ReCaptcha`.
- `max_number` thiết lập độ khó, tức số lượng con số tối đa mà trình duyệt sẽ
  thử (từ 1,000 đến 10,000,000). Trường hợp xấu nhất ở mức mặc định 250,000:
  khoảng 0.3 giây trên Chrome máy tính để bàn, 1 đến 1.5 giây trên điện thoại
  tầm trung và khoảng 3 giây trên điện thoại cấu hình thấp đời cũ; trung bình
  bằng một nửa thời gian đó. Tăng gấp đôi `max_number` sẽ làm mọi thời gian
  tăng gấp đôi.
- Khi có Content-Security-Policy, hãy truyền nonce của nó trong `FormOptions`,
  nếu không script sẽ bị chặn. CAPTCHA hình ảnh không cần script.
- Sau một lần thử thất bại, nó sẽ đợi người truy cập nhấn nút thay vì tự gửi
  biểu mẫu.

## Câu đố thanh trượt {#slider-puzzle}

Câu đố thanh trượt (`SliderCaptcha`) theo cơ chế tương tác của
[rc-slider-captcha](https://github.com/caijf/rc-slider-captcha): một ô trống
hình mảnh ghép được cắt ra khỏi bức ảnh, và người truy cập kéo mảnh ghép vào
đó bằng chuột, ngón tay hoặc bút, hoặc di chuyển bằng các phím mũi tên rồi
nhấn Enter hoặc bấm nút. Khi thả tay, tay kéo bị khóa lại và biểu mẫu được
gửi ngay sau đó; không có dấu hiệu nào cho thấy đã qua trước khi máy chủ kiểm
tra xong.

### Những gì nó không ngăn được {#what-it-does-not-stop}

Ưu điểm của nó so với CAPTCHA hình ảnh chỉ là trải nghiệm trên màn hình cảm
ứng, không hơn:

- **Đoán mù.** Một script không hề nhìn vào bức ảnh, cứ gửi đại một tọa độ x
  trong phạm vi hợp lệ, sẽ vượt qua với tỷ lệ (2 x tolerance + 1) / số vị trí
  trên tổng số lần thử: khoảng 5% ở mức mặc định. Trình điều khiển từ chối các
  cài đặt trên 6% (`MAX_BLIND_RATE`). Mỗi lần qua sẽ gỡ thử thách và đặt lại
  bộ đếm.
- **Tìm ô trống.** Ô trống hiện rõ mồn một trên bức ảnh. Độ đổ bóng của ô
  trống thay đổi theo mỗi lần vẽ, giúp chống lại phép so sánh hệ số cố định;
  tuy nhiên khớp mẫu (template matching), phát hiện cạnh hoặc mô hình thị giác
  vẫn tìm ra nó. Một ô mồi nhạt hơn có hình dạng khác có thể được cắt ở bên
  phải nó: điều này buộc con người nhìn vào hình dạng và không thêm tác dụng
  gì trước máy móc.
- **Giả mạo thao tác kéo.** Các kiểm tra thao tác kéo (tối thiểu
  `min_duration` ms, mặc định 300; vệt con trỏ không phải đường thẳng tắp với
  tốc độ đều) đều do trình duyệt của người truy cập thực hiện, và câu trả lời
  bằng bàn phím thậm chí không có vệt nào, nên bot có thể gửi bất cứ dữ liệu
  nào đạt yêu cầu. Chúng chỉ làm tăng chi phí viết script, không hơn.

### Giới hạn số lần trượt {#the-miss-limit}

Thứ giữ chân một script lại là **giới hạn số lần trượt** (miss limit): sau
`max_misses` lần trả lời sai (3), một client, được đếm theo cách các bộ lọc
đếm (một địa chỉ IPv4, hoặc một mạng IPv6 gồm `ipv6_prefix` bit), phải chờ tối
đa `miss_window` giây (600) và biểu mẫu sẽ hiển thị số phút phải đợi. Mỗi câu
trả lời tiêu tốn một lượt ngay khi đến nơi, trước khi được kiểm tra, nên các
câu trả lời gửi đồng loạt cũng bị tính. Chỉ những câu trả lời có token xác
thực mới bị tính, nên không ai có thể khóa địa chỉ của người khác. Đối với
scraper, hãy dùng `Turnstile` hoặc `ReCaptcha`.

Cái giá của giới hạn số lần trượt: **mọi người phía sau cùng một địa chỉ đều
được tính là một client.** Người truy cập dùng chung NAT của nhà mạng, trong
một văn phòng hoặc trên một dải /64 của trường học sẽ dùng chung giới hạn đó;
khi một người trượt ba lần, mọi người truy cập bị thử thách tại đó đều phải
đợi tối đa mười phút. Hãy tăng `max_misses`, rút ngắn `miss_window` (60 đến
86,400), đặt `max_misses=0` để tắt giới hạn này, hoặc chọn trình điều khiển
khác nếu trang web có nhiều người truy cập sau các địa chỉ dùng chung.

### Kiểm tra câu trả lời {#checking-an-answer}

Chỉ có x là bí mật, và nó không bao giờ rời khỏi máy chủ: token mang theo một
HMAC của nó, và máy chủ kiểm tra giá trị x được gửi lên cùng các pixel trong
phạm vi `tolerance` (4, từ 1 đến 10) quanh nó. Mỗi token chỉ dùng cho một câu
trả lời, dù đúng hay sai.

### Kích thước, hình ảnh và chi phí {#size-pictures-and-cost}

Bức ảnh có kích thước `width` nhân `height` (320 nhân 160; 200 đến 640 nhân
100 đến 400 pixel) và mảnh ghép có kích thước `piece_size` (50; 30 đến 80).
Mỗi lần gọi `form()` vẽ hai hình ảnh PNG bằng Python thuần, được nhúng nội
tuyến dưới dạng URI `data:`: bức ảnh (256 màu) và mảnh ghép.

`backgrounds` nhận các ảnh PNG của riêng bạn (tối đa 12 megapixel; kích thước
khoảng gấp đôi câu đố là quá đủ), được cắt cho vừa khung. Lần đầu sử dụng một
ảnh lớn sẽ giải mã nó; một bản sao thu phóng bằng hai lần câu đố được giữ
trong tiến trình và, khi có `cache_directory`, trên đĩa, chỉ chủ sở hữu đọc
được, để một worker mới không phải giải mã lại. Thư mục được tạo nếu chưa có
và người dùng của trang web phải có quyền ghi vào đó.

### Giao diện và khả năng tiếp cận {#styles-and-accessibility}

- Bức ảnh tự thu nhỏ theo trang. Các style của nó lấy từ `styles()` (trình
  điều khiển triển khai `HasStyles`), được middleware đặt vào thẻ `<head>` của
  trang thử thách; nếu dùng trang của riêng bạn, cần đưa chúng vào thẻ
  `<style>`. Cũng như proof of work, một CSP cần có nonce.
- Tay kéo mang thuộc tính `role="slider"` kèm giá trị của nó, hướng dẫn bàn
  phím được đọc lên khi nó nhận tiêu điểm, và mỗi lần di chuyển bằng bàn phím
  đều bật nút gửi của biểu mẫu. Người truy cập không thể nhìn thấy bức ảnh sẽ
  không thể giải câu đố: hãy cung cấp cách liên hệ với bạn trên trang thử
  thách, hoặc chọn trình điều khiển khác.

## Xem thêm {#see-also}

- [Cách hoạt động](how-it-works.md#bans): lệnh chặn tạm thời mà CAPTCHA gỡ bỏ.
- [Middleware và framework](middleware.md#what-the-middleware-answers):
  trang thử thách.
- [Mở rộng](extending.md#your-own-captcha): trình điều khiển của riêng bạn.
