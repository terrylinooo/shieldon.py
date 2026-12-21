# Cài đặt

[Tất cả tài liệu](README.md)

Hướng dẫn này giúp bạn cài đặt Shieldon trong một ứng dụng web Python: cài
gói, tạo bảng dữ liệu, xây dựng tường lửa, gắn middleware, lấy địa chỉ client
phía sau proxy và lên lịch dọn dẹp. Cuối bài là những việc cần làm sau khi
cập nhật Shieldon. Về middleware cho framework của bạn, xem
[Middleware và framework](middleware.md).

## Yêu cầu {#requirements}

- Python 3.12 trở lên. Shieldon **không có phụ thuộc nào khi chạy**: chỉ
  dùng thư viện chuẩn (SQLite qua `sqlite3`, HTTP qua `urllib`, CAPTCHA hình
  ảnh và ghép hình trượt qua một bộ mã hóa PNG nhỏ tích hợp sẵn).
- Một cơ sở dữ liệu để lưu quy tắc, nhật ký và cấu hình: SQLite, có sẵn trong
  thư viện chuẩn, hoặc MySQL, MariaDB và PostgreSQL thông qua trình điều khiển
  DB-API 2.0 mà bạn cài đặt (PyMySQL, mysqlclient, MySQL Connector, MariaDB
  Connector, psycopg, psycopg2 hoặc pg8000). Xem [Lưu trữ](storage.md).
- Một kho lưu trữ bộ đếm được dùng chung giữa tất cả các worker: chính cơ sở
  dữ liệu (`SqlCounterStore`), hoặc một cache của riêng bạn như Redis
  (`CacheCounterStore`).
- Bất kỳ framework nào hỗ trợ WSGI (PEP 3333) hoặc ASGI 3, hoặc không dùng
  framework nào.
- Google reCAPTCHA và Cloudflare Turnstile cần khóa tương ứng; ba loại
  CAPTCHA tự lưu trữ chỉ cần một khóa bí mật. Xem
  [Trình điều khiển CAPTCHA](captcha.md).

## Cài đặt gói {#install-the-package}

```bash
pip install shieldon
# or
uv add shieldon
```

## Tạo bảng dữ liệu {#create-the-tables}

`SqlSchema(db).create()` tạo các bảng và chỉ mục chưa tồn tại. Mọi câu lệnh
đều idempotent (chạy nhiều lần cho cùng kết quả), nên có thể an toàn chạy nó
trong mỗi lần triển khai, và chạy lại sau khi nâng cấp sẽ bổ sung những gì
phiên bản mới mang đến:

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

Các bảng có tên `shieldon_rules`, `shieldon_logs`, v.v.; tham số thứ hai của
`Database` thay đổi tiền tố. Đây chính là các bảng của gói PHP, nên một ứng
dụng Python và một ứng dụng PHP có thể dùng chung một cơ sở dữ liệu.

> **Hãy tạo các bảng trước khi đặt middleware trước ứng dụng của bạn.** Các
> quy tắc đã lưu được đọc trên mọi yêu cầu. Khi các bảng chưa tồn tại, hoặc
> bất cứ lúc nào cơ sở dữ liệu bị gián đoạn, các yêu cầu đi qua middleware sẽ
> báo lỗi thay vì lọt qua mà không được kiểm tra: tường lửa hoạt động theo
> nguyên tắc đóng an toàn (fail closed).

## Xây dựng tường lửa {#build-the-firewall}

Hãy xây dựng các kho lưu trữ, các bước và `Firewall` một lần duy nhất, khi
tiến trình khởi động, trong một module của riêng bạn (`myapp/firewall.py` ở
ví dụ dưới đây):

```python
from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository

from myapp import config  # your own settings, outside the web root

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),  # e.g. ["127.0.0.1", "203.0.113.7"]
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

# A random secret of at least 16 bytes, kept out of your code.
captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)
resolve = ResolveChallenge(rules, pipeline)
guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Các bước chạy theo đúng thứ tự bạn liệt kê, và bước đầu tiên đưa ra phán
quyết sẽ định đoạt kết quả; [Cách hoạt động](how-it-works.md#the-inspection-pipeline)
trình bày thứ tự đầy đủ, còn [Cấu hình](configuration.md#the-stages) trình
bày tùy chọn của từng bước. Khác với gói PHP, không có gì được bật sẵn theo
mặc định: một `FrequencyFilter` không có giới hạn sẽ không đếm gì cả, vì vậy
hãy đặt cho nó các giới hạn bạn muốn (5, 60, 1.000 và 5.000 là giá trị mặc
định của gói PHP).

`secrets.token_urlsafe(32)` tạo ra một khóa bí mật cho CAPTCHA. Hãy lưu nó
trong cấu hình hoặc biến môi trường, giống nhau trên mọi máy chủ.

## Bọc ứng dụng của bạn {#wrap-your-application}

Đặt middleware ở phía trước ứng dụng của bạn, ở lớp ngoài cùng, để nó chạy
trước mọi thành phần thực hiện công việc thật (session, xác thực, cơ sở dữ
liệu):

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

[Middleware và framework](middleware.md) có công thức cho từng framework,
cùng những gì middleware trả về cho khách truy cập bị chặn hoặc bị thử thách.

## Phía sau CDN hoặc bộ cân bằng tải {#behind-a-cdn-or-a-load-balancer}

Phía sau một CDN hoặc bộ cân bằng tải, kết nối đến từ proxy chứ không phải từ
khách truy cập. Cho đến khi bạn cấu hình cho Shieldon biết điều này, mọi
khách truy cập đều mang địa chỉ của proxy: tất cả dùng chung một bộ đếm, chỉ
vài phút bận rộn cũng có thể khiến mọi người bị thử thách, và một lệnh cấm sẽ
giáng xuống proxy, kéo theo toàn bộ khách truy cập. Hãy thiết lập phần này
trước khi đặt middleware trước ứng dụng của bạn, thông qua `VisitorFactory`
mà bạn truyền cho nó:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **Phía sau một edge**, `VisitorFactory.for_edge()` đọc địa chỉ của client
  từ header của edge, và chỉ đọc khi kết nối đến từ các dải IP đã công bố của
  edge đó. Nếu có một bộ cân bằng tải của riêng bạn nằm giữa edge và ứng
  dụng, hãy liệt kê cả nó (`proxies=[...]`). Xem
  [Địa chỉ IP thực của client phía sau edge](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- **Phía sau một bộ cân bằng tải hoặc reverse proxy của riêng bạn**, hãy
  liệt kê các địa chỉ của nó trong `trusted_proxies`; Shieldon duyệt
  `X-Forwarded-For` từ phải sang trái, bỏ qua các địa chỉ đó.
- **Phía sau nginx qua Unix socket** (`gunicorn --bind unix:...`,
  `uvicorn --uds ...`), máy chủ hoàn toàn không nhìn thấy địa chỉ client và
  mọi yêu cầu đều phát sinh `ValueError`. Hãy cho nginx gửi kèm địa chỉ
  client (`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`) và
  dùng `VisitorFactory(trust_unix_socket=True)`, chỉ khi ngoài proxy của bạn
  ra không có gì khác truy cập được socket đó.

## Lên lịch dọn dẹp định kỳ {#schedule-the-clean-up}

Các quy tắc hết hạn, nhật ký cũ và các bộ đếm hết hạn được xóa bởi một tác
vụ định kỳ, không bao giờ trong lúc xử lý yêu cầu. Hãy chạy nó trên một máy
chủ, chẳng hạn hằng ngày bằng cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

Xem [Lệnh cấm, lệnh cho phép và dọn dẹp](actions.md#the-clean-up).

## Sau khi cập nhật Shieldon {#after-updating-shieldon}

Sau khi chạy `pip install --upgrade shieldon`, hãy chạy lại
`SqlSchema(db).create()` một lần nữa (hoặc để quy trình triển khai chạy nó)
để tạo các bảng và chỉ mục mới, rồi khởi động lại các worker.
[CHANGELOG.md](../../../CHANGELOG.md) liệt kê các thay đổi theo từng phiên bản
phát hành.

## Xem thêm {#see-also}

- [Cách hoạt động](how-it-works.md): middleware xử lý từng yêu cầu như thế
  nào.
- [Cấu hình](configuration.md): tùy chọn của từng bước.
- [Lưu trữ](storage.md): MySQL, MariaDB và PostgreSQL.
