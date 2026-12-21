# Các hạn chế đã biết

[Tất cả tài liệu](README.md)

Những điều Shieldon for Python không làm, hoặc làm kèm một sự đánh đổi mà
bạn nên biết trước khi dựa vào nó.

- **Lệnh chặn theo từng địa chỉ, bộ đếm theo mạng.** Lệnh chặn tạm thời và
  việc nâng cấp lệnh chặn áp dụng theo từng địa chỉ IP, trong khi các bộ lọc
  đếm client IPv6 theo `/64` (`ipv6_prefix`). Một client xoay vòng địa chỉ
  trong `/64` của nó sẽ kích hoạt các bộ lọc lại ngay lập tức, vì bộ đếm được
  dùng chung, nhưng mỗi địa chỉ mới nhận một lệnh chặn riêng. Chặn theo mạng
  cũng sẽ chặn luôn mọi người dùng chung mạng đó, và một lệnh chặn vĩnh viễn
  trên cả một `/64` quá thô bạo để làm mặc định.
- **Tường lửa thất bại theo hướng đóng (fail closed).** Nếu cơ sở dữ liệu
  ngừng hoạt động, các yêu cầu đi qua middleware sẽ thất bại thay vì được
  cho qua mà không kiểm tra (xem [Cài đặt](installation.md#create-the-tables)).
- **Phần lõi là đồng bộ (synchronous).** Các kho lưu trữ và việc tra cứu DNS
  đều chặn luồng. Middleware ASGI chạy tường lửa trong một worker thread
  (`asyncio.to_thread`), nên event loop không bao giờ phải chờ, nhưng mỗi
  yêu cầu chiếm một thread của executor mặc định trong lúc được kiểm tra.
- **Tra cứu DNS chặn một worker.** Các quy tắc trình thu thập dữ liệu tin
  cậy và rDNS chặn một thread cho tới khi resolver trả lời. Các trình thu
  thập dữ liệu tin cậy giới hạn số lần tra cứu; hãy đặt timeout của resolver
  ngắn (ví dụ `options timeout:1 attempts:1` trong `/etc/resolv.conf`, hoặc
  một resolver có cache cục bộ), và truyền cho `RdnsRule` một
  `CachedResolver`.
- **Upsert của MySQL dùng `VALUES(column)`**, đã bị đánh dấu lỗi thời từ
  MySQL 8.0.20 nhưng vẫn được hỗ trợ, nhờ vậy MariaDB và MySQL 5.7 vẫn hoạt
  động.
- **Không có bảng quản trị, REST API hay máy chủ MCP.** Đó là phần tích hợp
  Laravel của gói PHP. Bản port Python cung cấp các action, truy vấn và phép
  kiểm tra làm nền cho chúng (`BanIp`, `UpdateSettings`, `ArrangePipeline`,
  `OrderJudge`, `PipelineTrial`, `Dashboard`), để bạn tự xây trang quản trị
  của riêng mình.
- **Không giới hạn tần suất trên biểu mẫu thử thách.** Middleware không thể
  thêm cơ chế giới hạn tần suất trước `/shieldon/challenge` như route của gói
  PHP làm; hãy đặt nó trong proxy của bạn (xem
  [Trình điều khiển CAPTCHA](captcha.md#the-challenge-form)).
- **Các thành phần** không thể đọc query string hay body (một `Visitor`
  không chứa thứ nào trong hai thứ đó).
- **Shieldon không bao giờ thay đổi tường lửa của chính máy chủ.** Ứng dụng
  web của bạn không được chạy với quyền root, nên nftables và iptables được
  cố ý để nguyên. Để loại bỏ các client bị chặn trước khi Python chạy, hãy
  dùng [tường lửa biên](edge-firewalls.md), hoặc [fail2ban](fail2ban.md)
  trên một máy chủ đơn lẻ được truy cập trực tiếp.

## Xem thêm {#see-also}

- [PORTING.md](../../../PORTING.md): mọi khác biệt có chủ đích so với gói PHP.
- [CHANGELOG.md](../../../CHANGELOG.md).
