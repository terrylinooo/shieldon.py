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
  'blocklist.keepBanNote': 'Khi đó never_block được lưu trong cơ sở dữ liệu cùng toàn bộ danh sách đang áp dụng, nên thay đổi sau này trong static_settings chỉ có hiệu lực sau khi chọn “Dùng giá trị cấu hình” trên trang Tường lửa biên.',
  'ranges.manualList': '{edge} công bố danh sách ở một địa chỉ mới mỗi tuần: hãy cập nhật bằng EdgeRanges.write(), hoặc sửa bên dưới.',
  'components.how.config': 'static_settings quy định thứ tự và trạng thái bật/tắt; những gì bạn lưu ở đây sẽ ghi đè lên từng giai đoạn, và “Quay về cấu hình” sẽ bỏ chúng đi. Thay đổi có hiệu lực từ yêu cầu tiếp theo; thứ tự có lỗi sẽ bị từ chối.',
  'components.fromConfig': 'Thứ tự lấy theo static_settings cho đến khi bạn lưu một thứ tự ở đây.',
  'components.resetConfirm': 'Bỏ thứ tự và trạng thái bật/tắt đã lưu ở đây? static_settings sẽ quyết định lại kể từ yêu cầu tiếp theo.',
  'components.resetDone': 'Chuỗi kiểm tra lại theo static_settings, kể từ yêu cầu tiếp theo.',
  'probes.intro': 'Các nhóm và mẫu của chúng đi kèm Shieldon; static_settings có thể thay thế (probes.catalogue) hoặc bổ sung (probes.extra). Bạn có thể tắt nhóm, thêm mẫu và ngoại lệ của riêng mình trong phần tùy chọn ở trên; nhóm mới do phiên bản sau thêm vào sẽ được bật. Route của ứng dụng luôn được ưu tiên hơn mẫu, nhưng ứng dụng một trang (SPA) hoặc route bắt mọi đường dẫn sẽ trả lời mọi đường dẫn: hãy liệt kê các đường dẫn nó thực sự phục vụ vào mục ngoại lệ.',
  'help.edge.providers.google.credentials': 'Khóa JSON của một tài khoản dịch vụ chỉ có quyền networksecurity.addressGroups.get, .update và networksecurity.operations.get. Đường dẫn tới tệp khóa chỉ có thể đặt trong static_settings.',
};

export default port;
