import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
 */
const port: Partial<Messages> = {
  'edge.unreadable': 'Không đọc được trạng thái đồng bộ. Hãy chạy "shieldon migrate".',
  'secret.hintConfig': 'Lấy từ phần cài đặt được truyền vào trong mã (static_settings), không lưu ở đây. Giá trị nhập ở đây sẽ được mã hóa khi lưu và không bao giờ hiển thị lại.',
  'logo.configured': 'Đặt trong panel.logo_url',
  'system.intro': 'Bản cài đặt này được thiết lập ra sao và có hoạt động ổn không, mà không cần mở cấu hình hay chạy lệnh. Chỉ xem: không có gì trên trang này thay đổi cài đặt.',
  'system.healthIntro': 'Các kiểm tra tình trạng, chạy mỗi lần trang này được tải, không gọi mạng.',
  'system.healthNetworkIntro': 'Các kiểm tra tình trạng có dùng mạng: đã hỏi từng tường lửa biên về danh sách của nó.',
  'system.envVar': 'Môi trường:',
  'system.storageIntro': 'Các bộ đếm ngắn hạn được lưu trong kho bộ đếm (counters.driver); quy tắc, nhật ký tường lửa và cài đặt được lưu trong cơ sở dữ liệu (database.driver). Đặt lại bộ đếm không gỡ bất kỳ lệnh chặn nào.',
  'system.storage.settings.what': 'Những gì đã thay đổi trên trang Cài đặt, ghi đè phần cài đặt được truyền vào trong mã (static_settings).',
  'system.storage.status.per_request': 'Chỉ tiến trình này',
  'system.storage.hint.per_request': 'Lưu trong bộ nhớ của tiến trình này ({driver}): mất khi tiến trình kết thúc, và mỗi tiến trình worker giữ bản riêng. Đặt database.driver là sqlite nếu chỉ có một máy chủ, hoặc mysql hay pgsql nếu có nhiều máy chủ.',
  'system.row.php': 'Python',
  'system.row.laravel': 'Giao diện máy chủ',
  'system.row.app_key': 'Khóa bí mật của bảng quản trị',
};

export default port;
