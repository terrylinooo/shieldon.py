<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Trạng thái build"></a>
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
```

## Cũng có cho

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), với tích hợp Laravel hạng nhất ([tài liệu](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Tác giả

Phát triển bởi **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Tiếng Việt)](https://terryl.in/vi/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Giấy phép

MIT. Xem [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
