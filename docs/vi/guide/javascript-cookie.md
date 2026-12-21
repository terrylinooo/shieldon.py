# Cookie JavaScript

[Tất cả tài liệu](README.md)

`CookieFilter` thử thách các client không chạy JavaScript. Trang này trình bày
cách bật bộ lọc, đoạn script thiết lập cookie, những yêu cầu nào mang theo
cookie (AJAX, ứng dụng trang đơn, host khác, API client) và những gì bộ lọc
không ngăn chặn được.

## Bật bộ lọc {#turning-it-on}

1. Thêm `CookieFilter` vào pipeline, sau bộ lọc tần suất:

   ```python
   from shieldon.inspection.filters.cookie_filter import CookieFilter

   cookie_filter = CookieFilter(counters, clock, limit=5, window=3600)

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           FrequencyFilter(counters, clock, per_second=5, per_minute=60),
           cookie_filter,
       ]
   )
   ```

2. In script của bộ lọc trong thẻ `<head>` của mọi trang mà tường lửa bảo vệ,
   trước các script của riêng bạn. `cookie_filter.script(nonce)` trả về script
   này, kèm nonce Content-Security-Policy của bạn nếu bạn truyền vào:

   ```python
   head = cookie_filter.script()  # or cookie_filter.script(csp_nonce)
   ```

   Đó là một script nội tuyến, thiết lập cookie trong 30 ngày:

   ```html
   <script>document.cookie="ssjd=1; path=/; max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");</script>
   ```

   Trong template, hãy kết xuất chuỗi này mà không escape
   (`{{ cookie_script|safe }}` trong Jinja và Django, `Markup(...)` trong
   Flask).

Sau đó, trình duyệt sẽ gửi cookie này cùng với mọi yêu cầu tới cùng host, bao
gồm cả các lời gọi `fetch` và XHR từ trang, nên chúng sẽ đi qua bình thường.
Một yêu cầu không có cookie được đếm theo từng client: tối đa `limit` lần (5)
trong vòng `window` giây (một giờ) sẽ được cho qua, vì lượt truy cập đầu tiên
chưa có cookie; lần tiếp theo sẽ bị thử thách, và client bị chặn giống như mọi
người truy cập bị thử thách khác.

## AJAX và API {#ajax-and-apis}

Điều quyết định là client có chạy script hay không, chứ không phải yêu cầu có
phải là AJAX hay không:

| Yêu cầu | Có cookie không? |
|---|---|
| `fetch` / XHR / htmx từ một trang đã in script | Có, trên cùng host. |
| Ứng dụng trang đơn (SPA) có HTML không do ứng dụng Python của bạn kết xuất, trên cùng host | Chỉ khi ứng dụng tự thiết lập cookie (bên dưới). |
| Giao diện front-end trên một host khác (`app.example.com` gọi `api.example.com`) | Không: cookie chỉ được thiết lập cho host của trang. |
| curl, ứng dụng di động, webhook, máy chủ khác, API client | Không. |

Các client không có cookie sẽ bị thử thách sau `limit` yêu cầu, điều mà một
API client không thể giải quyết. Vì vậy, hãy đặt các route dành cho những
client như vậy ra ngoài middleware của tường lửa: chỉ bọc phần trang web phục
vụ các trang, và gắn API bên cạnh (xem
[Điểm gắn kết](middleware.md#mount-points)). Các tầng được áp dụng cho mọi yêu
cầu mà middleware nhìn thấy, nên không thể chỉ tắt bộ lọc cho một số route
nhất định.

## Giao diện front-end không do ứng dụng của bạn kết xuất {#a-front-end-not-rendered-by-your-app}

Một giao diện front-end không được ứng dụng Python của bạn kết xuất cần tự
thiết lập cùng cookie đó trước yêu cầu đầu tiên, với `name` và `value` mà bạn
đã truyền cho bộ lọc:

```js
document.cookie = 'ssjd=1; path=/; max-age=2592000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
```

## Những gì bộ lọc không ngăn được {#what-it-does-not-stop}

Cookie không mang bí mật nào và không thể đặt `HttpOnly`, vì JavaScript là
bên ghi nó. Một con bot tự thiết lập cookie thủ công vẫn sẽ vượt qua: bộ lọc
này chỉ loại bỏ các client hoàn toàn không chạy script, và bộ lọc tần suất vẫn
tiếp tục đếm tất cả mọi người.

## Xem thêm {#see-also}

- [Cách hoạt động](how-it-works.md#filters): các bộ lọc khác.
- [Trình điều khiển CAPTCHA](captcha.md): những gì một client bị thử thách
  nhìn thấy.
