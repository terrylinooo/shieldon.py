# Probe quét lỗ hổng

[Tất cả tài liệu](README.md)

Các trình quét lỗ hổng luôn thử cùng một loạt đường dẫn trên mọi trang web:
`/.env`, `/.git/config`, `/wp-login.php`, `/phpmyadmin/`, `/backup.sql`,
`/vendor/phpunit/.../eval-stdin.php`, hay tên một web shell. Bước
`ProbeRule` từ chối các yêu cầu này và cấm client nào cứ tiếp tục thử. Trang
này trình bày cơ chế cấm, danh mục đường dẫn, cách chọn nhóm và viết mẫu
khớp, và lý do route của chính bạn luôn được ưu tiên.

## Cách hoạt động {#what-it-does}

`ProbeRule` từ chối yêu cầu tới một đường dẫn probe, với mọi phương thức,
với lý do `scan_probe`, và cấm client ngay khi nó đã gửi `ban_after` yêu cầu
như vậy trong vòng `ban_window` giây (mặc định 3 lần trong 10 phút) với thời
hạn `ban_seconds` (một ngày; `None` để cấm vĩnh viễn, đồng thời đẩy lệnh cấm
lên [tường lửa biên](edge-firewalls.md)). Dù thế nào thì mỗi probe đều bị từ
chối: bộ đếm chỉ nhằm tránh cấm nhầm một người lỡ bấm vào một liên kết cũ,
trong khi trình quét thường thử hàng chục đường dẫn.

- Bộ đếm được lưu trong kho lưu trữ bộ đếm mà bạn truyền cho
  `RequestedBans`, nên được dùng chung giữa các máy chủ khi kho đó được dùng
  chung. Nếu không có kho lưu trữ bộ đếm, `RequestedBans` cấm ngay từ probe
  đầu tiên.
- Cơ chế đếm cộng gộp cửa sổ hiện tại và cửa sổ ngay trước đó, nên trình
  quét cố tình giãn nhịp probe theo ranh giới cửa sổ vẫn bị tính đủ.
- Client IPv6 được đếm theo dải mạng của nó (`ipv6_prefix`, mặc định /64),
  giống bộ lọc tần suất; mỗi địa chỉ bị bộ đếm bắt được đều bị cấm.
- Lệnh cấm được phát [cảnh báo](alerts.md) với sự kiện `probe_ban`; trên một
  trang web công khai, hãy bỏ nó ra khỏi `kinds` của cảnh báo, vì hoạt động
  dò quét là nhiễu nền của mọi trang web công khai.

Middleware nhìn thấy mọi yêu cầu, nên mọi probe đều tới được bước này, bất
kể các route của bạn là gì.

![Cách một probe quét lỗ hổng gặp tường lửa: middleware nhìn thấy mọi yêu cầu trước router của bạn; bước probe quét lỗ hổng so sánh đường dẫn với danh mục, cho đi qua đường dẫn mà ứng dụng của bạn phục vụ (AppRoutes), và từ chối các đường dẫn khác bằng mã 403 được ghi nhật ký là scan_probe, cấm địa chỉ trong một ngày ở probe thứ ba trong vòng 10 phút.](../../images/probes.svg)

## Danh mục đường dẫn {#the-catalogue}

Các đường dẫn được chia theo nhóm, lưu trong
`shieldon.probes.default_catalogue.DefaultCatalogue` và được cập nhật cùng
gói:

| Nhóm | Ví dụ |
|---|---|
| `dotfiles` | `.env`, `.env.*`, `.git/`, `.svn/`, `.aws/`, `.ssh/`, `.htpasswd`, `.DS_Store`, `.idea/`, ở mọi độ sâu |
| `wordpress` | `wp-login.php`, `xmlrpc.php`, `wp-config*`, `wp-admin/`, `wp-includes/`, `wp-content/plugins/` (không gồm `wp-content/uploads`) |
| `db_admin` | `phpmyadmin*/`, `adminer*.php` ở mọi độ sâu; `/pma/`, `/adminer/` từ thư mục gốc |
| `server_info` | `phpinfo.php`, `info.php`, `server-status` |
| `cms` | Các đường dẫn của Drupal, Joomla, Magento, TYPO3 và các CMS khác |
| `frameworks` | `_ignition/`, `telescope/`, `horizon/`, `_debugbar/`, `vendor/phpunit/`; `/actuator/` từ thư mục gốc |
| `config_files` | `config.json`, `config.php.bak`, `web.config`, `docker-compose.yml`, `appsettings.json` |
| `backups` | `*.sql` và các tệp nén của nó, `backup.zip`, `site.tar.gz` và các bản sao từ trình soạn thảo; `/backup/`, `/backups/` từ thư mục gốc |
| `webshells` | `shell*.php`, `c99.php`, `wso*.php`, `alfa*.php` |
| `devices` | Các đường dẫn của router, cổng VPN, Exchange, Tomcat, WebLogic và Solr |
| `php_files` | Bất kỳ URL `.php`, `.asp`, `.aspx` hoặc `.jsp` nào; mặc định tắt |

Một mẫu khớp là một từ thông thường (`backups`, `adminer`, `actuator`) chỉ
khớp tính từ thư mục gốc, nên `/settings/backups` vẫn thuộc về bạn. Một
trang web Python không phục vụ tệp `.php` nào, nên bật `php_files` ở đó
thường là an toàn, và sẽ bắt được mọi probe PHP mà các nhóm khác không nêu
tên.

## Chọn nhóm và mẫu khớp {#choosing-groups-and-patterns}

`DefaultCatalogue.groups()` trả về các nhóm đi kèm gói, trừ những nhóm mặc
định tắt (`DefaultCatalogue.OFF`, tức `php_files`); thay vào đó, hãy truyền
tên các nhóm cần bỏ ra. `ProbeCatalogue` nhận các nhóm theo thứ tự chúng
được thử, cùng các ngoại lệ: những đường dẫn không bao giờ là probe, chẳng
hạn các đường dẫn mà máy chủ web phục vụ không qua ứng dụng, hoặc từng phục
vụ trước đây (một trang web đã chuyển khỏi WordPress vẫn giữ các liên kết cũ
tới `/wp-content/...`).

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

probes = ProbeCatalogue(
    {
        "custom": ["/old-admin/"],  # your own patterns, tried first
        **DefaultCatalogue.groups(off=["devices"]),  # every group but devices, php_files on
    },
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes.
        ProbeRule(probes, ban_seconds=86400, ban_after=3, ban_window=600),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)

print(probes.find("/api/.env"))  # which group and pattern take a path, or None
```

Hãy khởi tạo danh mục một lần, lúc khởi động: các mẫu khớp được biên dịch
ngay khi đó. `probes.find(path)` cho biết mẫu nào bắt một đường dẫn, tương
đương công cụ kiểm tra mà bảng quản trị PHP cung cấp. Nó nhận đường dẫn theo
cách bước kiểm tra nhìn thấy, tức đã giải mã và phân giải (`/.env`, không
phải `/%2eenv`); với đường dẫn thô của yêu cầu, hãy truyền
`visitor.normalized_path` của khách truy cập. Các cài đặt lúc chạy
`probes.disabled_groups`, `probes.enabled_groups`, `probes.patterns`,
`probes.exceptions` và các khóa của lệnh cấm lưu cùng những lựa chọn này,
phòng khi bạn muốn cho quản trị viên thay đổi chúng; xem
[Cấu hình](configuration.md#run-time-settings).

## Viết mẫu khớp {#writing-a-pattern}

Mẫu khớp được viết theo đúng quy ước của danh mục, không dùng biểu thức
chính quy:

| Mẫu | Khớp với |
|---|---|
| `/wp-login.php` | Đúng đường dẫn đó, tính từ thư mục gốc. |
| `/wp-admin/` | Có `/` ở cuối: đường dẫn đó và mọi thứ bên dưới nó. |
| `/*.sql` | `*` đại diện cho chuỗi ký tự bất kỳ trong phạm vi một phân đoạn. |
| `**/.env` | Phân đoạn đầu tiên là `**` sẽ khớp ở mọi độ sâu: `/.env`, `/api/.env` và `/django/core/.env` đều khớp. |

Không phân biệt chữ hoa chữ thường. Một mẫu cần ít nhất 3 ký tự ngoài `*` và
`/`, và tối đa 8 dấu sao, để không mẫu nào có thể bắt mọi đường dẫn; mẫu
không hợp lệ sẽ phát sinh `InvalidProbePattern`. Một mẫu không thể kết thúc
một phân đoạn bằng dấu chấm, vì không đường dẫn nào được so sánh giữ lại ký
tự đó.

Các đường dẫn được so sánh sau khi giải mã và phân giải, đọc `\` thành `/`,
cắt từng phân đoạn tại byte NUL và bỏ dấu chấm cùng khoảng trắng ở cuối, nhờ
vậy `/%2eenv`, `//.env`, `/x/../.env`, `/.ENV` và `/.env.` đều là `/.env`.

## Route của ứng dụng luôn được ưu tiên {#a-route-of-your-app-always-wins}

Một đường dẫn mà ứng dụng của bạn phục vụ không bao giờ bị coi là probe,
bất kể các mẫu nói gì: ứng dụng có phục vụ `/info.php` vẫn giữ được trang
đó. Hãy truyền cho `ProbeRule` các route của bạn dưới dạng một `AppRoutes`,
một đối tượng có một phương thức duy nhất, `answering(visitor)`, trả về
route phục vụ đường dẫn của khách truy cập hoặc `None`. `StaticAppRoutes`
nhận một danh sách đường dẫn, viết dưới dạng mẫu khớp:

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

Hoặc hỏi router của framework. Một `AppRoutes` không được phát sinh ngoại
lệ, và không được tính một route trả lời mọi thứ (route catch-all như
`/<path:anything>`, route fallback): những route đó sẽ khiến mọi đường dẫn
đều thành của bạn.

```python
from shieldon.inspection.visitor import Visitor
from werkzeug.exceptions import HTTPException

from myproject.app import app  # a Flask app


class FlaskRoutes:
    """The Flask route that serves a visitor's path, catch-alls left out."""

    def answering(self, visitor: Visitor) -> str | None:
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, _ = adapter.match(visitor.normalized_path, method=visitor.method)
        except HTTPException:
            return None
        return None if endpoint == "catch_all" else endpoint


stage = ProbeRule(probes, routes=FlaskRoutes())
```

Bước này chỉ hỏi router về đường dẫn đã khớp một mẫu, nên router không bị
tra cứu với các yêu cầu thông thường. Khi không có `routes`, chỉ các ngoại
lệ mới cho biết đường dẫn nào là của bạn.

### Ứng dụng một trang (SPA) và route catch-all {#single-page-apps-and-catch-all-routes}

Một ứng dụng một trang (SPA), hoặc một route catch-all, đưa mọi đường dẫn về
một handler duy nhất, nên không đường dẫn probe nào được coi là "của bạn",
và bước này sẽ từ chối từng đường dẫn đó trước khi handler chạy. Nếu front
end của bạn định tuyến một đường dẫn có trong danh sách mẫu (trang
`/backups`, màn hình `/adminer`), hãy thêm nó vào các ngoại lệ, hoặc tắt
nhóm tương ứng; `probes.find()` cho bạn biết mẫu nào đang bắt một đường dẫn.

## Các lượt truy cập không bị cấm {#hits-that-do-not-ban}

Các trường hợp còn lại hoạt động giống như ở
[honeypot](honeypot.md#hits-that-do-not-ban):

- Địa chỉ nội bộ bị từ chối nhưng không bao giờ bị cấm.
- Lệnh cấm thủ công vẫn giữ nguyên như cũ.
- Client tự xưng user agent của một trình thu thập dữ liệu đáng tin cậy
  (một trong các `crawlers` bạn truyền vào) mà không được xác minh sẽ bị cấm
  tối đa 10 phút.
- Yêu cầu từ trình duyệt được gửi cho một trang web khác (thẻ `<img>` trên
  trang của ai đó trỏ tới `/.env`) bị từ chối nhưng không bị cấm, trừ khi
  bạn truyền `ban_cross_site=True`; xem
  [Cấm yêu cầu gửi từ trang khác](cross-site-bans.md) để biết công tắc này
  bắt được gì và không bắt được gì.

Hãy giữ bước này bên dưới quy tắc IP, quy tắc lưu trữ và trình thu thập dữ
liệu đáng tin cậy; hãy cho phép các trình quét bảo mật của chính bạn trước
khi trỏ chúng vào trang web. Một trang được cache phía trước ứng dụng (CDN,
tệp tĩnh do máy chủ web phục vụ) sẽ không bao giờ tới được Python; probe do
chính máy chủ web trả lời cũng vậy, chẳng hạn `/.git/config` khi có quy tắc
từ chối dotfile.

## Xem thêm {#see-also}

- [Honeypot](honeypot.md).
- [Cấm yêu cầu gửi từ trang khác](cross-site-bans.md).
- [Thành phần quy tắc](rule-components.md#try-a-request): chạy thử một
  đường dẫn qua quy trình kiểm tra.
