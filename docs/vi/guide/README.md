# Tài liệu Shieldon for Python

Hướng dẫn cài đặt, cấu hình và vận hành Shieldon for Python, một tường lửa
ứng dụng web (WAF) cho mọi ứng dụng web Python, kèm middleware ASGI và
WSGI. Hãy bắt đầu với [Cài đặt](installation.md) và
[Cách hoạt động](how-it-works.md); các tài liệu còn lại có thể đọc theo bất
kỳ thứ tự nào. Trang chủ của dự án là [README](../../../README.md).

Gói này là bản port của [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core, gói PHP, với cùng các quy tắc phát hiện, giá trị mặc định, bảng
dữ liệu lưu trữ và định dạng dữ liệu. Các trang dành cho Laravel của gói PHP
(bảng quản trị, REST API, máy chủ MCP, các lệnh Artisan) không có phiên bản
tương ứng trong Python: ở đây bạn gắn tường lửa bằng mã nguồn, và thay đổi nó
khi đang chạy bằng các [action](actions.md) và
[cấu hình khi chạy](configuration.md#run-time-settings).

## Bắt đầu {#getting-started}

| Tài liệu | Nội dung bao gồm |
|---|---|
| [Cài đặt](installation.md) | Yêu cầu hệ thống, cài đặt gói, tạo bảng dữ liệu, xây dựng tường lửa, địa chỉ của client phía sau CDN hoặc bộ cân bằng tải, tác vụ dọn dẹp định kỳ, cập nhật Shieldon. |
| [Cách hoạt động](how-it-works.md) | Thuật ngữ, các lớp phòng thủ, quy trình kiểm tra, phán quyết, quy tắc, bộ lọc và lệnh cấm. |
| [Cấu hình](configuration.md) | Các tùy chọn của từng bước, cấu hình khi chạy, và các trang hiển thị cho khách truy cập. |
| [Middleware và framework](middleware.md) | Những gì middleware ASGI và WSGI trả về, cùng công thức tích hợp cho Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon, Pyramid, Bottle, Sanic và aiohttp. |

## Bảo vệ {#protection}

| Tài liệu | Nội dung bao gồm |
|---|---|
| [Thành phần quy tắc](rule-components.md) | Sắp xếp và bật/tắt các bước, kiểm tra thứ tự, các thành phần được xây dựng từ dữ liệu, thử nghiệm một yêu cầu. |
| [Honeypot](honeypot.md) | Các URL mồi nhử ẩn trong JavaScript của bạn để cấm bất kỳ ai gửi yêu cầu tới chúng. |
| [Probe quét lỗ hổng](scanner-probes.md) | Từ chối các đường dẫn mà trình quét lỗ hổng thường thử và cấm những đối tượng tiếp tục thử. |
| [Cấm yêu cầu gửi từ trang khác](cross-site-bans.md) | Lý do mặc định không cấm yêu cầu do trình duyệt tạo cho một trang web khác, và tùy chọn bật lệnh cấm đó. |
| [Cookie JavaScript](javascript-cookie.md) | Thử thách các client không chạy JavaScript, đồng thời giữ cho các client AJAX và API hoạt động bình thường. |
| [Trình điều khiển CAPTCHA](captcha.md) | Hình ảnh, bằng chứng công việc (proof of work), ghép hình trượt, reCAPTCHA và Turnstile: những gì mỗi loại xác minh và chi phí đi kèm. |

## Vận hành {#operations}

| Tài liệu | Nội dung bao gồm |
|---|---|
| [Lệnh cấm, lệnh cho phép và dọn dẹp](actions.md) | Cấm và cho phép địa chỉ từ mã nguồn của bạn, và xóa bớt những gì đã hết hạn. |
| [Lưu trữ](storage.md) | Các kho lưu trữ SQL trên SQLite, MySQL, MariaDB hoặc PostgreSQL, các kho lưu trữ bộ đếm và các bảng dữ liệu. |
| [Cảnh báo](alerts.md) | Cảnh báo lệnh cấm qua Slack, Discord và Telegram, cùng cơ chế chống tràn cảnh báo. |
| [Tường lửa biên](edge-firewalls.md) | Đẩy các lệnh cấm vĩnh viễn lên Cloudflare, AWS WAF, Google Cloud Armor hoặc Azure WAF, và đọc địa chỉ client phía sau tường lửa biên. |
| [Chặn trên máy chủ với fail2ban](fail2ban.md) | Chặn các địa chỉ bị cấm trên một máy chủ đơn lẻ được truy cập trực tiếp. |
| [Chạy trên nhiều máy chủ](several-servers.md) | Trạng thái nào nằm ở đâu và những gì mọi máy chủ cần dùng chung. |
| [Giới hạn đã biết](known-limitations.md) | Những đánh đổi cần lưu ý. |

## Mở rộng {#extending}

| Tài liệu | Nội dung bao gồm |
|---|---|
| [Mở rộng](extending.md) | Tự xây dựng các bước kiểm tra, trình điều khiển CAPTCHA, kho lưu trữ và cấu hình riêng. |

## Dành cho cộng tác viên {#for-contributors}

[PORTING.md](../../../PORTING.md) giải thích cách bản port này bám theo mã nguồn
PHP, và liệt kê mọi điểm khác biệt có chủ đích.
[CHANGELOG.md](../../../CHANGELOG.md) liệt kê các thay đổi theo từng phiên bản
phát hành.
