# Chặn các yêu cầu được tạo cho trang web khác

[Tất cả tài liệu](README.md)

[Honeypot](honeypot.md) và [thăm dò của trình quét](scanner-probes.md)
chặn một client khi nó yêu cầu một URL mà không người truy cập nào của trang
web bạn hỏi tới. Trang này giải thích lý do một yêu cầu do trình duyệt tạo ra
cho một trang web khác bị từ chối nhưng mặc định không bị chặn, công tắc bật
chặn luôn các yêu cầu đó bắt được những gì, và cái giá phải trả.

## Rủi ro {#the-risk}

Cả hai loại URL đều công khai, nên bất kỳ ai cũng có thể đặt một URL vào
trang web: thẻ `<img src="https://your-site/.env">` trên một diễn đàn sẽ
khiến trình duyệt của mỗi người đọc gửi yêu cầu tới đó, từ chính địa chỉ của
người đọc. Nếu chặn các yêu cầu này, bất kỳ trang web nào cũng có thể khiến
người truy cập của bạn bị chặn.

## Những gì trình duyệt gửi đi {#what-browsers-send}

Trình duyệt cho biết yêu cầu xuất phát từ đâu trong header `Sec-Fetch-Site`:

| Giá trị | Yêu cầu |
|---|---|
| `same-origin` | Từ chính các trang của bạn. |
| `none` | Nhập trực tiếp địa chỉ, hoặc từ dấu trang (bookmark). |
| `same-site` | Từ một origin khác thuộc cùng trang web (một tên miền phụ anh em). |
| `cross-site` | Từ bất kỳ trang web nào khác. |

Mặc định, một yêu cầu được tạo cho trang web hoặc origin khác (`cross-site`
hoặc `same-site`) sẽ bị từ chối, nhưng không chặn ai cả. Mỗi tầng đều có công
tắc riêng để chặn luôn những yêu cầu này, cả hai đều tắt theo mặc định:

```python
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue

honeypot = HoneypotRule(TrapFile("/srv/myapp/shieldon-honeypot.json"), ban_cross_site=True)
probes = ProbeRule(ProbeCatalogue(DefaultCatalogue.groups()), ban_cross_site=False)
```

Các thiết lập lúc chạy `honeypot.ban_cross_site` và `probes.ban_cross_site`
giữ chính hai công tắc này; xem
[Cấu hình](configuration.md#run-time-settings).

## Công tắc {#the-switch}

- **Tắt** (mặc định): không ai có thể khiến người truy cập của bạn bị chặn
  bằng cách nhúng URL. Tuy nhiên, header này do phía client tự khai, nên một
  trình quét gửi `Sec-Fetch-Site: cross-site` trong mỗi yêu cầu sẽ bị từ chối
  mỗi lần nhưng không bao giờ bị chặn.
- **Bật**: các trình quét đó sẽ bị chặn, đồng thời bất kỳ người truy cập nào
  có trình duyệt bị một trang web khác khiến gửi yêu cầu tới URL đó (qua hình
  ảnh, ping liên kết, prefetch, hoặc bấm theo liên kết), trên bất kỳ trang web
  nào, cũng bị chặn, miễn là trang kia còn tồn tại.

Công tắc này chỉ bắt được một trình quét ngây thơ tự giả mạo `cross-site`.
Một trình quét gửi đúng những gì địa chỉ nhập tay gửi đi
(`Sec-Fetch-Site: none` kèm `Sec-Fetch-Dest: document`) sẽ bị từ chối mỗi lần
nhưng không bao giờ bị chặn, dù công tắc bật hay tắt: một người dán URL vào
trình duyệt cũng gửi các header y hệt.

## Vì sao có hai công tắc {#why-there-are-two-switches}

Hai công tắc được tách riêng vì mức độ rủi ro khác nhau. Đường dẫn thăm dò
thì ai cũng biết, nên trang web nào cũng có thể nhúng một đường dẫn như vậy.
Ngược lại, bẫy honeypot được giấu trong các đoạn script của bạn, và một trang
web phải đọc bundle của bạn trước mới tìm ra được; bật công tắc của honeypot
ít tốn kém hơn. Hãy giữ công tắc của trình thăm dò tắt, trừ khi các trình quét
như vậy gây phiền toái cho bạn nhiều hơn rủi ro đó.

Một trình duyệt quá cũ không gửi `Sec-Fetch-*` (Safari trước năm 2023) sẽ bị
chặn trong cả hai trường hợp, giống như một trình quét.

## Xem thêm {#see-also}

- [Honeypot](honeypot.md#hits-that-do-not-ban): các lượt truy cập khác mà
  honeypot từ chối nhưng không chặn.
- [Thăm dò của trình quét](scanner-probes.md#hits-that-do-not-ban).
