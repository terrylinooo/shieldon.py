<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Trạng thái build"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="Phiên bản mới nhất"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Phiên bản Python"></a>
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/shieldon.svg" alt="MIT License"></a>
</p>

<p>
  <a href="../README.md">English</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.zh-cn.md">简体中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt.md">Português</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <strong>Tiếng Việt</strong> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ar.md">العربية</a>
</p>

Tường lửa ứng dụng web cho Python, với middleware ASGI và WSGI dùng được
cho mọi framework: bản chuyển (port) của Core trong
[Shieldon](https://github.com/terrylinooo/shieldon) 3.x.

Shieldon kiểm tra mọi yêu cầu trước khi ứng dụng của bạn xử lý. Nó từ chối
các địa chỉ và trình thu thập dữ liệu bạn không mong muốn, xác thực các công cụ
tìm kiếm qua DNS, đếm tốc độ và mức độ bất thường trong hành vi duyệt của từng
máy khách, đồng thời hiển thị CAPTCHA cho những máy khách trông giống kịch bản
tự động. Khách truy cập giải đúng CAPTCHA có thể tiếp tục duyệt web; kịch bản
cứ gửi yêu cầu dồn dập có thể bị cấm vĩnh viễn, và các lệnh cấm vĩnh viễn có
thể được đẩy lên Cloudflare, AWS WAF, Google Cloud Armor hoặc Azure WAF để máy
khách bị loại bỏ trước khi chạm tới máy chủ của bạn.

Gói chỉ cần thư viện chuẩn (SQLite qua `sqlite3`, HTTP qua `urllib`, CAPTCHA
hình ảnh qua một bộ mã hóa PNG nhỏ tích hợp sẵn), có khai báo kiểu (`py.typed`,
được kiểm tra bằng `mypy --strict`) và được kiểm thử với độ phủ dòng 100% trên
Python 3.12, 3.13 và 3.14. Gói giữ nguyên các quy tắc phát hiện, giá trị mặc
định, các bảng lưu trữ và định dạng dữ liệu của gói PHP, nên ứng dụng Python và
ứng dụng PHP có thể dùng chung một cơ sở dữ liệu.

## Cách thức phòng vệ

![Các lớp của Shieldon: yêu cầu đi qua tường lửa biên (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF) để loại bỏ các máy khách bị cấm, sau đó qua tường lửa máy chủ tùy chọn chạy fail2ban, rồi đến middleware ASGI hoặc WSGI trong ứng dụng Python của bạn, nơi quy trình kiểm tra cho phép, từ chối, thử thách bằng CAPTCHA hoặc đưa từng yêu cầu vào hàng đợi. Các lệnh cấm có thời hạn ở lại trong ứng dụng; lệnh cấm vĩnh viễn và lệnh cấm thủ công được đẩy ra lớp biên.](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

Mỗi yêu cầu đi qua một chuỗi các giai đoạn kiểm tra trong ứng dụng của bạn.
Các quy tắc đánh giá dựa trên đặc điểm của yêu cầu, còn các bộ lọc dựa trên
hành vi của máy khách. Giai đoạn đầu tiên đưa ra phán quyết sẽ quyết định:

| Phán quyết | Khách truy cập nhận được gì |
|---|---|
| allow | Ứng dụng của bạn. |
| deny | Một trang 403. |
| challenge | Một trang 403 kèm CAPTCHA. Giải đúng sẽ gỡ lệnh cấm tạm thời và đưa khách truy cập trở lại trang họ đã yêu cầu. |
| queue | Một trang 503 báo rằng trang web đang bận. |

Một máy khách đáng ngờ sẽ nhận CAPTCHA và lệnh cấm tạm thời; máy khách vẫn
tiếp tục có thể bị cấm vĩnh viễn, và các lệnh cấm vĩnh viễn có thể được đẩy ra
tường lửa biên của bạn. Trên một máy chủ đơn lẻ không có lớp biên phía trước,
[fail2ban](https://terrylinooo.github.io/shieldon.py/vi/guide/fail2ban.html) có thể chặn chúng ngay tại tường lửa
của chính máy chủ. Xem [Cách hoạt động](https://terrylinooo.github.io/shieldon.py/vi/guide/how-it-works.html).

## Tính năng

- **[Quy tắc](https://terrylinooo.github.io/shieldon.py/vi/guide/how-it-works.html#rules)**: danh sách IP cho phép và
  từ chối, lệnh cấm đã lưu, User-Agent, tiêu đề HTTP và DNS ngược.
- **[Trình thu thập dữ liệu tin cậy](https://terrylinooo.github.io/shieldon.py/vi/guide/how-it-works.html#rules)**:
  Google, Bing và các bot khác được xác thực qua DNS; kẻ giả mạo sẽ bị từ chối.
- **[Bộ lọc hành vi](https://terrylinooo.github.io/shieldon.py/vi/guide/how-it-works.html#filters)**: tần suất yêu cầu,
  [cookie JavaScript](https://terrylinooo.github.io/shieldon.py/vi/guide/javascript-cookie.html), Referer, số phiên trên
  mỗi máy khách và số khách đang trực tuyến.
- **[CAPTCHA](https://terrylinooo.github.io/shieldon.py/vi/guide/captcha.html)**: hình ảnh, bằng chứng công việc
  (proof of work) hoặc câu đố trượt không cần bên thứ ba, hoặc reCAPTCHA và Turnstile.
- **[Honeypot](https://terrylinooo.github.io/shieldon.py/vi/guide/honeypot.html)**: các URL mồi nhử ẩn trong
  JavaScript của bạn sẽ cấm các trình quét gửi yêu cầu tới chúng.
- **[Thăm dò trình quét](https://terrylinooo.github.io/shieldon.py/vi/guide/scanner-probes.html)**: `/.env`,
  `/wp-login.php` và các đường dẫn khác mà trình quét thường thử sẽ bị từ chối,
  và trình quét cứ tiếp tục thử sẽ bị cấm.
- **[Thành phần quy tắc](https://terrylinooo.github.io/shieldon.py/vi/guide/rule-components.html)**: sắp xếp lại và
  bật/tắt các giai đoạn khi chạy, được kiểm tra bởi một bộ đánh giá thứ tự, và
  xây dựng quy tắc từ dữ liệu.
- **[Tường lửa biên](https://terrylinooo.github.io/shieldon.py/vi/guide/edge-firewalls.html)**: đẩy lệnh cấm vĩnh viễn
  lên Cloudflare, AWS WAF, Google Cloud Armor hoặc Azure WAF, không cần SDK đám mây.
- **[Cảnh báo](https://terrylinooo.github.io/shieldon.py/vi/guide/alerts.html)**: Slack, Discord và Telegram, kèm
  bảo vệ chống ngập thông báo.
- **[Cài đặt và hành động khi chạy](https://terrylinooo.github.io/shieldon.py/vi/guide/actions.html)**: cấm, gỡ cấm,
  cho phép, dọn dẹp và thay đổi giới hạn mà không cần triển khai lại.
- **[Middleware](https://terrylinooo.github.io/shieldon.py/vi/guide/middleware.html)**: một middleware ASGI và một
  middleware WSGI, kèm hướng dẫn cho Django, Flask, FastAPI, Starlette, Litestar,
  Quart, Falcon, Pyramid, Bottle, Sanic và aiohttp.
- **[Nhiều máy chủ](https://terrylinooo.github.io/shieldon.py/vi/guide/several-servers.html)**: SQLite, MySQL, MariaDB
  hoặc PostgreSQL thông qua trình điều khiển DB-API bạn cài đặt, dùng chung cho
  mọi máy chủ và worker.

## Cài đặt

```bash
pip install shieldon
# or
uv add shieldon
```

Python 3.12 trở lên, không có phụ thuộc lúc chạy. Xem
[Cài đặt](https://terrylinooo.github.io/shieldon.py/vi/guide/installation.html).

## Bắt đầu nhanh

Bọc ứng dụng của bạn trong middleware. Với ứng dụng ASGI (FastAPI,
Starlette, Litestar, Quart, trình xử lý ASGI của Django, ...):

```python
import sqlite3

from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema

from myapp import app, settings  # your ASGI application and its settings

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()  # creates what is missing; safe to run on every start

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=["127.0.0.1"]),
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

guard = Guard(
    firewall,
    # A random secret of at least 16 bytes, kept out of your code.
    captcha=ImageCaptcha(settings.CAPTCHA_SECRET, counters, clock),
    resolve=ResolveChallenge(rules, pipeline),
)

app = AsgiMiddleware(app, guard)
```

Quy trình kiểm tra này được cố định trong mã. Để bảng quản trị có thể sắp
xếp lại các giai đoạn, bật tắt chúng và thêm thành phần khi đang chạy, hãy
dựng tường lửa từ một cấu hình thay vào đó (xem "Chọn nơi lưu trữ" bên dưới).

Với ứng dụng WSGI (Flask, trình xử lý WSGI của Django, Pyramid, Bottle, Falcon,
...), hãy bọc nó trong `WsgiMiddleware` thay cho dòng cuối cùng ở trên:

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

Khi đặt sau CDN hoặc bộ cân bằng tải, hãy khai báo trước cho Shieldon, nếu
không mọi khách truy cập đều trông như địa chỉ của proxy và chính proxy đó sẽ
bị cấm:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

Lên lịch dọn dẹp (quy tắc hết hạn, nhật ký cũ, bộ đếm hết hạn) trên một máy
chủ, ví dụ chạy hằng ngày bằng cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

[Cài đặt](https://terrylinooo.github.io/shieldon.py/vi/guide/installation.html) hướng dẫn toàn bộ quá trình thiết lập, và
[Middleware và framework](https://terrylinooo.github.io/shieldon.py/vi/guide/middleware.html) có hướng dẫn cho từng
framework.

## Chọn nơi lưu trữ

Thay vì tự tạo từng kho lưu trữ trong mã, bạn có thể chọn nơi lưu mọi thứ
trong một cấu hình, giống như `config/shieldon.php` của gói PHP, rồi để
`shieldon.config.build()` dựng từ đó các kho lưu trữ, các thành phần của
tường lửa và các tùy chọn của bảng quản trị. Việc tự tạo từng kho lưu trữ
(như trong phần bắt đầu nhanh) vẫn hoạt động, cho những gì cấu hình không
bao quát.

| Khóa | Giá trị | Ý nghĩa |
| --- | --- | --- |
| `database.driver` | `memory`, `sqlite`, `mysql`, `pgsql` | Nơi lưu các quy tắc, nhật ký, thiết lập, trạng thái lớp biên cùng tài khoản, chính sách xác thực hai yếu tố, giới hạn tần suất và (theo mặc định) phiên của bảng quản trị. `memory` giữ mọi thứ trong tiến trình: chỉ dành cho kiểm thử và demo, không có gì còn lại sau khi khởi động lại. Nếu không chỉ định trình điều khiển: `sqlite` khi có `path`, ngược lại là `memory`. |
| `database.path` | một tệp | Tệp SQLite, được mở bằng `sqlite3` của thư viện chuẩn; nếu chưa có sẽ được tạo và chỉ chủ sở hữu mới đọc được. |
| `database.connection` | kết nối của bạn | Một kết nối DB-API 2.0, hoặc một hàm không đối số mở kết nối đó; bắt buộc với `mysql` và `pgsql`. `build()` gọi hàm này một lần và giữ đúng kết nối đó trong suốt vòng đời của `Setup`: nó không bao giờ kết nối lại (chẳng hạn sau `wait_timeout` của MySQL), nên việc kết nối lại và gộp kết nối (pooling) là việc của ứng dụng bạn. Kết nối vẫn thuộc về bạn: Shieldon không bao giờ đóng nó, và kết nối do hàm mở ra là `setup.database.connection`. |
| `database.prefix` | `shieldon_` | Tiền tố của các bảng. |
| `counters.driver` | `database`, `cache`, `memory` | Nơi lưu bộ đếm của các bộ lọc và CAPTCHA; mặc định là `database` (là `memory` khi cơ sở dữ liệu là `memory`). `database` nghĩa là bất cứ nơi nào `database.driver` lưu dữ liệu, tức là trong tiến trình khi dùng `memory`. |
| `counters.cache` | bộ nhớ đệm của bạn | Một `Cache` (`shieldon.contracts.cache`) cho trình điều khiển `cache`, chẳng hạn một bộ chuyển đổi Redis. |
| `panel.sessions.driver`, `panel.sessions.cache` | như `counters` | Nơi lưu phiên của bảng quản trị. |
| `panel.secret_key`, `panel.path`, `panel.session_minutes`, `panel.secure_cookie`, `panel.cookie_name`, `panel.app_name`, `panel.locale`, `panel.logo_url` | | Các tùy chọn của bảng quản trị (`PanelOptions`, xem [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)). Không có khóa bí mật thì bảng quản trị không được phục vụ, còn lệnh `shieldon` vẫn hoạt động. |

`ShieldonConfig.from_mapping()`, `from_json()`, `from_file()` và
`from_env()` đọc cấu hình, còn các biến môi trường `SHIELDON_DB_DRIVER`,
`SHIELDON_DB_PATH`, `SHIELDON_DB_PREFIX`, `SHIELDON_COUNTERS_DRIVER`,
`SHIELDON_PANEL_SESSIONS_DRIVER`, `SHIELDON_PANEL_PATH`,
`SHIELDON_PANEL_SECRET_KEY` và `SHIELDON_PANEL_SESSION_MINUTES` bổ sung
những gì cấu hình bỏ trống: khóa do cấu hình đặt được ưu tiên hơn môi
trường, và môi trường được ưu tiên hơn giá trị mặc định. Tuy vậy, môi trường
không bao giờ mô tả một nửa của một cơ sở dữ liệu khác: khi cấu hình có
`database.path`, `SHIELDON_DB_DRIVER` không được dùng, và khi cấu hình có
`database.connection` hoặc một trình điều khiển khác `sqlite`,
`SHIELDON_DB_PATH` cũng không được dùng. `from_mapping()` và `from_file()`
mặc định đọc môi trường của tiến trình; mã tự dựng toàn bộ cấu hình của mình
(trong đó có các bài kiểm thử) truyền `env={}` để không biến `SHIELDON_*`
lạc nào chen vào. Một lỗi cấu hình là một `ConfigError` nêu tên khóa, và cả
biến mà giá trị đến từ đó, chẳng hạn
`database.connection is required for driver mysql ... (database.driver from SHIELDON_DB_DRIVER)`.
Không có gì là toàn cục: `build()` trả về một `Setup` chứa mọi thứ để ứng
dụng của bạn gắn vào.

Trình điều khiển nào phù hợp tùy thuộc vào số tiến trình và máy chủ dùng
chung tường lửa:

| Nơi chạy | Cơ sở dữ liệu | Bộ đếm | Phiên bảng quản trị |
| --- | --- | --- | --- |
| Một tiến trình (kiểm thử, demo) | `memory` | `memory` | `memory` |
| Nhiều tiến trình trên một máy chủ (`gunicorn -w 4`) | `sqlite`, `mysql`, `pgsql` | `database` | `database` |
| Nhiều máy chủ | `mysql`, `pgsql` | `database`, hoặc `cache` trên một Redis dùng chung | `database`, hoặc `cache` trên một Redis dùng chung |

`memory` là riêng cho từng tiến trình: dưới `gunicorn -w 4`, mỗi worker có
lệnh cấm, bộ đếm và phiên bảng quản trị riêng, nên một khách truy cập bị
worker này cấm vẫn được worker kế tiếp cho vào. `sqlite` là một tệp trên một
máy: các tiến trình trên máy đó dùng chung, các máy chủ khác thì không. Bộ
đếm `database` có tính nguyên tử (mỗi lần đếm là một câu lệnh SQL). Bộ đếm
`cache` đọc và ghi theo hai bước, giống như của gói PHP, nên hai yêu cầu đến
cùng lúc có thể làm mất một lần đếm: khi đó bộ lọc sẽ kích hoạt muộn hơn
một chút. Hãy chọn chúng vì chúng giảm tải cho cơ sở dữ liệu, chứ không phải
vì độ chính xác.

Một tệp SQLite:

```python
from shieldon.config import ShieldonConfig, build
from shieldon.middleware import AsgiMiddleware

from myapp import app, settings  # your ASGI application and its settings

shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "sqlite", "path": "/var/lib/myapp/shieldon.sqlite"},
            "panel": {"secret_key": settings.SHIELDON_PANEL_KEY},
        }
    )
)
shieldon.migrate()  # creates the tables that are missing; safe on every start

app = AsgiMiddleware(app, shieldon.guard(), visitors=shieldon.visitors())
panel = shieldon.asgi_panel()  # Starlette / FastAPI: app.mount("/shieldon", panel)
```

`shieldon.guard()` là `Guard` của middleware chạy trên `shieldon.firewall()`,
đọc ở mỗi yêu cầu những gì trang Thiết lập của bảng quản trị lưu: khách truy
cập bị thử thách bị cấm trong bao lâu (`bans.temporary_seconds`), CAPTCHA
nào (`captcha.driver`, chọn trong số những CAPTCHA bạn truyền vào
`build(captchas={"image": ImageCaptcha(...), "pow": ...})`), và trang chặn
có hiển thị lý do cùng liên kết liên hệ hay không (`pages.*`). Khi đặt sau
Cloudflare, CloudFront, bộ cân bằng tải của Google hoặc Azure Front Door,
hãy truyền `build(trusted_edge=TrustedEdge.CLOUDFLARE)`: khi đó
`shieldon.visitors()` đọc địa chỉ của máy khách từ header của lớp biên, tin
cậy các dải IP của lớp biên theo đúng những gì trang Tường lửa biên của bảng
quản trị lưu giữ (trong cơ sở dữ liệu, nên một chỉnh sửa có hiệu lực trên
mọi máy chủ trong vòng một phút). Hãy lên lịch các tác vụ đọc phần còn lại:

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

(hoặc gọi `shieldon.prune()` và `shieldon.sync_edge()` từ tác vụ của riêng
bạn). Một lệnh cấm vĩnh viễn do tường lửa tạo ra cũng khởi động việc đồng bộ
lên lớp biên ở chế độ nền khi `edge.sync_on_change` được bật, và
`shieldon.ban_alerts(channels)` gửi cảnh báo cho các sự kiện mà
`notifications.events` liệt kê (hãy đăng ký `listeners()` của nó với
`EventDispatcher` mà bạn truyền vào `build(events=...)`).

`shieldon.firewall()` chạy các giai đoạn mặc định của gói PHP (quy tắc IP,
các quy tắc đã lưu, trình thu thập dữ liệu đáng tin cậy, honeypot, thăm dò
trình quét, quy tắc user agent và header, bộ lọc tần suất), mỗi giai đoạn
được dựng từ các thiết lập đang có hiệu lực, theo thứ tự và trạng thái bật
tắt mà trang Thành phần quy tắc của bảng quản trị lưu, bao gồm cả các thành
phần được tạo ở đó. Một thay đổi lưu trong bảng quản trị có hiệu lực ngay ở
yêu cầu kế tiếp, trên mọi tiến trình và máy chủ dùng chung cơ sở dữ liệu, mà
không cần khởi động lại: tường lửa đọc các thiết lập đã lưu ở mỗi yêu cầu
(một truy vấn, không bộ nhớ đệm; thêm một truy vấn nữa, chỉ cho các dòng đó,
khi có thành phần nào được bật) và chỉ dựng lại các giai đoạn khi chúng thay
đổi.

Chọn các giai đoạn, theo thứ tự mặc định của chúng, bằng `stages`: mã định
danh của một giai đoạn có sẵn của Shieldon, được Shieldon dựng từ các thiết
lập (`"ip"`, `"rule_list"`, `"trusted_bots"`, `"honeypot"`, `"probes"`,
`"user_agent"`, `"header"`, `"rdns"`, `"frequency"`, `"cookie"`,
`"referer"`, `"multi_session"`, `"session_limit"`), một lớp giai đoạn của
riêng bạn, hoặc một giai đoạn đã được dựng sẵn. Các giai đoạn của Shieldon
mà bạn bỏ ra vẫn được liệt kê trong bảng quản trị, ở trạng thái tắt.
`factories` dựng một giai đoạn theo mã định danh của nó, chỉ khi giai đoạn
đó được bật, từ một `StageContext` (các thiết lập đang có hiệu lực, bố cục,
các kho lưu trữ), và có thể thay thế cách dựng một giai đoạn có sẵn của
Shieldon:

```python
from shieldon.config import build
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.pipeline.stage_context import StageContext

from myapp.firewall import CountryRule  # a stage of your own (describe() gives "country")


def country(context: StageContext) -> CountryRule:
    return CountryRule(context.settings.strings("rules.ip.deny"))


shieldon = build(
    config,
    stages=["ip", "rule_list", "trusted_bots", "user_agent", CountryRule, "frequency"],
    factories={"country": country},
)
app = AsgiMiddleware(app, Guard(shieldon.firewall()))
```

Một `InspectionPipeline` do bạn tự dựng vẫn hoạt động
(`shieldon.firewall(pipeline)`, hoặc `Firewall(pipeline)` như trong phần bắt
đầu nhanh), cho mục đích nâng cao: nó chạy các giai đoạn đúng như được
truyền vào, nên thứ tự và trạng thái bật tắt lưu trong bảng quản trị không
áp dụng cho nó. Bảng quản trị chỉ nhận ra điều này trong một trường hợp: khi
lần gọi `shieldon.firewall(pipeline)` gần nhất diễn ra trong tiến trình phục
vụ bảng quản trị, trang Hệ thống sẽ hiện cảnh báo (một lần gọi
`shieldon.firewall()` sau đó sẽ xóa cảnh báo). Một `Firewall(...)` bạn tự
dựng, hoặc một lần gọi `shieldon.firewall(pipeline)` trong tiến trình hay
worker khác, thì không thể thấy được: khi đó trang Hệ thống chỉ cho biết các
giai đoạn đã lưu dựng được và `shieldon.firewall()` chạy chúng, chứ không
hiện cảnh báo. `shieldon.resolve_challenge()` đặt lại bộ đếm của quy trình
kiểm tra mà lần gọi `shieldon.firewall()` gần nhất chạy; hãy truyền quy
trình của bạn vào (`resolve_challenge(pipeline)`) khi bạn tự dựng
`Firewall`.

Cũng như vậy, từ một tệp JSON hoặc chỉ từ môi trường:

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

MySQL (hoặc PostgreSQL với `"pgsql"`) trên kết nối của ứng dụng bạn; trình
điều khiển là do bạn chọn (PyMySQL, mysqlclient, MySQL Connector, psycopg,
psycopg2...), vì Shieldon không có phụ thuộc nào. JSON không thể chứa một
kết nối, nên hãy truyền nó dưới dạng đối tượng:

```python
import pymysql

from shieldon.config import ShieldonConfig, build


def connect() -> pymysql.Connection:
    return pymysql.connect(
        host="db.internal",
        user="myapp",
        password=settings.DB_PASSWORD,
        database="myapp",
        charset="utf8mb4",
    )


config = ShieldonConfig.from_file(
    "/etc/myapp/shieldon.json",  # {"database": {"driver": "mysql"}, "panel": {...}}
    objects={"database.connection": connect},
)
shieldon = build(config)
```

Bộ đếm và phiên của bảng quản trị nằm trong Redis, phần còn lại trong cơ sở
dữ liệu: một `Cache` chỉ gồm bốn phương thức, nên một bộ chuyển đổi dựa
trên redis-py chỉ cần vài dòng:

```python
import json

import redis

from shieldon.config import ShieldonConfig, build


class RedisCache:
    def __init__(self, client: redis.Redis) -> None:
        self._client = client

    def get(self, key: str, default: object = None) -> object:
        value = self._client.get(key)
        return default if value is None else json.loads(value)

    def set(self, key: str, value: object, ttl: int | None = None) -> bool:
        return bool(self._client.set(key, json.dumps(value), ex=ttl))

    def delete(self, key: str) -> bool:
        self._client.delete(key)
        return True

    def has(self, key: str) -> bool:
        return bool(self._client.exists(key))


cache = RedisCache(redis.Redis(host="cache.internal"))
shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "mysql", "connection": connect},
            "counters": {"driver": "cache", "cache": cache},
            "panel": {
                "secret_key": settings.SHIELDON_PANEL_KEY,
                "sessions": {"driver": "cache", "cache": cache},
            },
        }
    )
)
```

Lệnh `shieldon` đọc cùng cấu hình đó (`--config FILE`, hoặc các biến môi
trường): `shieldon migrate --config /etc/myapp/shieldon.json` tạo các bảng,
`shieldon admin create ada --config /etc/myapp/shieldon.json` tạo Owner đầu
tiên. Lệnh này không thể mở kết nối MySQL hoặc PostgreSQL của bạn, nên với
các cơ sở dữ liệu đó hãy chạy nó từ một script của riêng bạn, với cấu hình
mà ứng dụng của bạn dựng:

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## Bảng quản trị (bản xem trước)

Bảng quản trị Shieldon (giao diện React của gói PHP, được build và đóng gói
sẵn trong wheel nên không cần Node) chạy như một ứng dụng ASGI hoặc WSGI
riêng dưới `/shieldon`. Bản xem trước này hỗ trợ đăng nhập (mật khẩu, sau đó
là mã TOTP hoặc mã khôi phục khi bật xác thực hai yếu tố), lưu phiên ở phía
máy chủ sau một cookie không lộ nội dung kèm token CSRF, yêu cầu nhập lại
mật khẩu trước các thay đổi nhạy cảm (chế độ sudo), hạn chế việc đoán mật
khẩu và mã, và phục vụ trang Tài khoản: mật khẩu, xác thực hai yếu tố và mã
khôi phục. Nó cũng phục vụ các trang khác: bảng điều khiển, quy tắc, nhật ký
tường lửa, nhật ký kiểm toán (lưu trong bảng `panel_audit` riêng), người
dùng, thiết lập và trang Hệ thống cùng các bước kiểm tra tình trạng, các
trang Tường lửa biên (kiểm tra và danh sách chặn của từng nhà cung cấp, các
dải IP của mạng biên) và trang Thành phần quy tắc (quy trình kiểm tra, các
nhận xét về thứ tự của nó, công cụ thử yêu cầu và công cụ thử thăm dò).
Tường lửa do `shieldon.firewall()` dựng chạy các giai đoạn đúng như trang
Thành phần quy tắc lưu, nên những gì bảng điều khiển và trang đó hiển thị
chính là những gì tường lửa chạy; một bảng quản trị không được truyền quy
trình kiểm tra (`PanelOptions(pipeline=...)`, do `build()` đặt) thì không thể
biết, và trang Hệ thống của nó sẽ nói rõ điều đó. Mọi thay đổi mà các trang
thực hiện (quy tắc, thiết lập, logo, người dùng và chính sách xác thực hai
yếu tố, danh sách chặn, dải IP và đồng bộ của lớp biên, quy trình kiểm tra
và các thành phần) đều đi qua cùng các hành động Core trên các kho lưu trữ
của tường lửa, nên có hiệu lực ở yêu cầu kế tiếp, trên mọi tiến trình dùng
chung kho lưu trữ. REST API và máy chủ MCP chưa có trong bản chuyển này. Các
trang nói về gói này (thiết lập, `ShieldonConfig`, các lớp và lệnh của nó),
chứ không phải gói PHP mà nó được sao chép từ đó. Xem
[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md) để
biết các giai đoạn phát triển.

Tạo Owner đầu tiên từ dòng lệnh (bảng quản trị không có trang đăng ký),
trong tệp SQLite lưu các tài khoản:

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

Sau đó gắn bảng quản trị bên cạnh ứng dụng của bạn; `shieldon.asgi_panel()`
từ cấu hình ("Chọn nơi lưu trữ" ở trên) còn cung cấp cho nó các quy tắc,
nhật ký và thiết lập của tường lửa để hiển thị, và lưu nhật ký kiểm toán
trong cơ sở dữ liệu:

```python
import sqlite3

from shieldon.panel import AsgiPanel, PanelOptions
from shieldon.panel.stores import (
    PanelSchema,
    SqlAccountStore,
    SqlAuditLog,
    SqlLimitStore,
    SqlSessionStore,
    SqlTwoFactorPolicyStore,
)
from shieldon.storage.sql.database import Database

from myapp import settings  # your settings

panel_db = Database(sqlite3.connect("/var/lib/myapp/panel.sqlite", check_same_thread=False))
PanelSchema(panel_db).create()

panel = AsgiPanel(
    PanelOptions(
        secret_key=settings.SHIELDON_PANEL_KEY,  # 32 characters or more, kept secret
        accounts=SqlAccountStore(panel_db),
        sessions=SqlSessionStore(panel_db),
        limits=SqlLimitStore(panel_db),
        two_factor_policy=SqlTwoFactorPolicyStore(panel_db),
        audit=SqlAuditLog(panel_db),
        # The firewall's stores, the pages show: rules=, logs=, settings=, edge_state=,
        # and its pipeline (pipeline=setup.pipeline) so they show the stages it runs
    )
)
# Starlette / FastAPI: app.mount("/shieldon", panel)
```

`WsgiPanel` tương tự cho WSGI. [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)
liệt kê mọi tùy chọn, cách giao diện được sao chép từ kho mã PHP và build, và
những điểm khác biệt.

## Tài liệu

Tài liệu đầy đủ có tại
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/vi/).

- **Bắt đầu:** [Cài đặt](https://terrylinooo.github.io/shieldon.py/vi/guide/installation.html),
  [Cách hoạt động](https://terrylinooo.github.io/shieldon.py/vi/guide/how-it-works.html),
  [Cấu hình](https://terrylinooo.github.io/shieldon.py/vi/guide/configuration.html),
  [Middleware và framework](https://terrylinooo.github.io/shieldon.py/vi/guide/middleware.html).
- **Bảo vệ:** [Thành phần quy tắc](https://terrylinooo.github.io/shieldon.py/vi/guide/rule-components.html),
  [Honeypot](https://terrylinooo.github.io/shieldon.py/vi/guide/honeypot.html),
  [Thăm dò trình quét](https://terrylinooo.github.io/shieldon.py/vi/guide/scanner-probes.html),
  [Cấm yêu cầu gửi tới trang khác](https://terrylinooo.github.io/shieldon.py/vi/guide/cross-site-bans.html),
  [Cookie JavaScript](https://terrylinooo.github.io/shieldon.py/vi/guide/javascript-cookie.html),
  [Trình điều khiển CAPTCHA](https://terrylinooo.github.io/shieldon.py/vi/guide/captcha.html).
- **Vận hành:** [Cấm, cho phép và dọn dẹp](https://terrylinooo.github.io/shieldon.py/vi/guide/actions.html),
  [Lưu trữ](https://terrylinooo.github.io/shieldon.py/vi/guide/storage.html),
  [Cảnh báo](https://terrylinooo.github.io/shieldon.py/vi/guide/alerts.html),
  [Tường lửa biên](https://terrylinooo.github.io/shieldon.py/vi/guide/edge-firewalls.html),
  [Chặn trên máy chủ với fail2ban](https://terrylinooo.github.io/shieldon.py/vi/guide/fail2ban.html),
  [Chạy trên nhiều máy chủ](https://terrylinooo.github.io/shieldon.py/vi/guide/several-servers.html),
  [Giới hạn đã biết](https://terrylinooo.github.io/shieldon.py/vi/guide/known-limitations.html).
- **Mở rộng:** [Mở rộng](https://terrylinooo.github.io/shieldon.py/vi/guide/extending.html).
- **Người đóng góp:** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) giải thích cách bản
  chuyển này bám theo mã nguồn PHP và mọi điểm khác biệt có chủ ý;
  [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) liệt kê các thay đổi theo từng bản phát hành.

## Phát triển

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## Cũng có cho

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), với tích hợp Laravel hạng nhất ([tài liệu](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Tác giả

Phát triển bởi **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Tiếng Việt)](https://terryl.in/vi/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Giấy phép

MIT. Xem [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
