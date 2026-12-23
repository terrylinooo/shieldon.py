import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, for the keys
 * the contract README's "The frontend's own words" lists, where the PHP
 * package names its commands, its configuration and Laravel (PANEL.md,
 * "What differs from PHP").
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
  'ranges.manualList': '{edge} công bố danh sách ở một địa chỉ mới mỗi tuần: hãy tải danh sách mới nhất và thêm các dải của nó bên dưới.',
  'components.how.config': 'Các giai đoạn truyền vào build(stages=...) quy định thứ tự mặc định và chạy ở trạng thái bật (pipeline.enabled và pipeline.disabled trong static_settings có thể bật hoặc tắt giai đoạn); những gì bạn lưu ở đây sẽ ghi đè lên từng giai đoạn, và “Quay về cấu hình” sẽ bỏ chúng đi. Thay đổi có hiệu lực từ yêu cầu tiếp theo; thứ tự có lỗi sẽ bị từ chối.',
  'components.fromConfig': 'Thứ tự lấy theo các giai đoạn truyền vào build(stages=...) cho đến khi bạn lưu một thứ tự ở đây.',
  'components.resetConfirm': 'Bỏ thứ tự và trạng thái bật/tắt đã lưu ở đây? Kể từ yêu cầu tiếp theo, thứ tự truyền vào build(stages=...) sẽ áp dụng lại, còn trạng thái bật/tắt lấy theo danh sách đó và static_settings.',
  'components.resetDone': 'Chuỗi kiểm tra lại theo thứ tự truyền vào build(stages=...), kể từ yêu cầu tiếp theo.',
  'probes.intro': 'Các nhóm và mẫu của chúng đi kèm Shieldon; static_settings có thể thay thế (probes.catalogue) hoặc bổ sung (probes.extra). Bạn có thể tắt nhóm, thêm mẫu và ngoại lệ của riêng mình trong phần tùy chọn ở trên; nhóm mới do phiên bản sau thêm vào sẽ được bật. Route của ứng dụng luôn được ưu tiên hơn mẫu, nhưng ứng dụng một trang (SPA) hoặc route bắt mọi đường dẫn sẽ trả lời mọi đường dẫn: hãy liệt kê các đường dẫn nó thực sự phục vụ vào mục ngoại lệ.',
  'help.edge.providers.google.credentials': 'Khóa JSON của một tài khoản dịch vụ chỉ có quyền networksecurity.addressGroups.get, .update và networksecurity.operations.get. Đường dẫn tới tệp khóa chỉ có thể đặt trong static_settings.',
  // The contract's 1.3.0 list (README, "The frontend's own words").
  'edgePage.intro': 'Đẩy các lệnh chặn vĩnh viễn lên Cloudflare, AWS WAF, Google Cloud Armor hoặc Azure WAF. Giá trị lưu ở đây sẽ thay cho giá trị trong static_settings kể từ lần đồng bộ tiếp theo; “Dùng giá trị cấu hình” sẽ khôi phục giá trị đó.',
  'edgePage.proxyNone': 'Không có: VisitorFactory truyền vào middleware quyết định IP của máy khách.',
  'edgePage.proxyHint': 'Đặt trong mã (build(trusted_edge=...), có Setup.visitors() được truyền vào middleware), không phải ở đây: đặt sai thì mọi khách truy cập sẽ mang địa chỉ của mạng biên.',
  'settings.intro': 'Thay đổi có hiệu lực từ yêu cầu tiếp theo. Giá trị thay đổi ở đây sẽ thay cho giá trị trong static_settings; “Dùng giá trị cấu hình” sẽ khôi phục giá trị đó.',
  'components.stored': 'Đã lưu ở đây, ghi đè giá trị mặc định trong mã: thứ tự (nếu khác với thứ tự truyền vào build(stages=...)) và các trạng thái bật/tắt có ghi “Đặt tại đây”. Mọi thứ khác vẫn theo cấu hình.',
  'stage.rule_list.description': 'Áp dụng các quy tắc cho phép và chặn từ trang Quy tắc và từ BanIp, AllowIp trong mã, cùng các lệnh chặn tạm thời của khách truy cập phải xác minh. Địa chỉ được cho phép sẽ bỏ qua mọi thành phần phía sau; địa chỉ bị chặn tạm thời phải xác minh cho đến khi hết hạn chặn hoặc vượt qua CAPTCHA. Một lần truy vấn cơ sở dữ liệu cho mỗi yêu cầu.',
  'stage.honeypot.description': 'Chặn máy khách truy cập một trong các URL mồi mà bản build front-end của bạn giấu trong các script (do TrapGenerator tạo ra và TrapFile ghi ra tệp), với bất kỳ phương thức nào. Không người thật nào đi theo các URL này: chỉ công cụ quét và bot trích URL từ script mới truy cập chúng. Yêu cầu bị từ chối và địa chỉ bị chặn, mặc định trong một ngày. Yêu cầu của trình duyệt được tạo từ một trang web khác, chẳng hạn một hình ảnh trên trang của người khác, sẽ bị từ chối nhưng không bị chặn, trừ khi bạn bật tùy chọn đó, nên mặc định không ai có thể khiến khách truy cập của bạn bị chặn bằng cách nhúng bẫy. Hãy đặt nó dưới danh sách cho phép IP, quy tắc đã lưu và trình thu thập dữ liệu tin cậy, vì khách truy cập được các thành phần đó cho qua sẽ bỏ qua nó; máy khách tự nhận là trình thu thập dữ liệu nhưng không xác minh được sẽ bị chặn tối đa 10 phút. Không làm gì cho đến khi tệp bẫy tồn tại. Kiểm tra trong bộ nhớ.',
  'stage.header.description': 'Từ chối yêu cầu trong hai trường hợp: một header có tên trong rules.header.deny (static_settings) chứa một trong các chuỗi đã khai báo, hoặc một header trong danh sách Header bắt buộc bị thiếu hoặc để trống. Tên header và chuỗi được so sánh không phân biệt chữ hoa chữ thường, và chuỗi được khớp ở bất kỳ vị trí nào trong giá trị, dưới dạng văn bản thường, không phải biểu thức chính quy. Mặc định cả hai danh sách đều trống, nên nó không từ chối gì cho đến khi bạn điền vào một danh sách. Kiểm tra trong bộ nhớ.',
  'stage.cookie.description': 'Yêu cầu xác minh với máy khách liên tục tải trang mà không có cookie do script đặt trong trình duyệt. Cần có CookieFilter.script() trong layout, nếu không mọi khách truy cập sẽ phải xác minh sau vài yêu cầu.',
  'stage.multi_session.description': 'Yêu cầu xác minh với máy khách mở nhiều phiên hơn mức cho phép, như các bot bỏ cookie. Cần truyền cho middleware của Shieldon một hàm session_id đọc mã phiên; những người dùng chung một địa chỉ sẽ dùng chung giới hạn.',
  'help.edge.sync_on_change': 'Nếu tắt, chỉ lệnh shieldon edge-sync chạy theo lịch mới đẩy thay đổi lên.',
  'system.storage.custom': 'Kho lưu trữ riêng của ứng dụng, được truyền vào thay cho kho của Shieldon:',
  'system.storage.hint.undefined': 'Store hoặc kết nối chưa được đặt trong cấu hình (database.driver, counters.driver); phần kiểm tra tình trạng bên dưới có thêm thông tin.',
  'apiDocs.mcp.limit.never_block': 'các địa chỉ của chính máy chủ (edge.never_block);',
  'system.configCached': 'Cấu hình (ShieldonConfig và các biến SHIELDON_) được đọc khi tiến trình khởi động, nên thay đổi chỉ có hiệu lực sau khi khởi động lại.',
  'system.routesCached': 'Route của bảng quản trị được thiết lập khi tiến trình khởi động, nên việc bật hoặc tắt bảng quản trị chỉ có hiệu lực sau khi khởi động lại.',
  'mcp.status.not_routed': 'Bản Python chưa hỗ trợ',
  'mcp.disabledHint': 'Bản Python chưa có máy chủ MCP: tính năng này sẽ có trong một bản phát hành sau.',
  'mcp.notInstalledHint': 'Bản Python chưa có máy chủ MCP: tính năng này sẽ có trong một bản phát hành sau.',
  'mcp.notRoutedHint': 'Bản Python chưa có máy chủ MCP: tính năng này sẽ có trong một bản phát hành sau.',
  'mcp.install': 'Máy chủ MCP: bản Python chưa hỗ trợ',
  'system.hint.restNotRouted': 'Bản Python chưa cung cấp REST API: tính năng này sẽ có trong một bản phát hành sau.',
  'system.state.not_routed': 'Bản Python chưa hỗ trợ',
  'system.state.auth_mode.gate': 'Người dùng của ứng dụng (bản Python chưa hỗ trợ)',
  'system.row.mcp_package': 'Đã cài hỗ trợ MCP',
  'apiDocs.status.not_routed': 'Bản Python chưa hỗ trợ',
  'apiDocs.disabledHint': 'Bản Python chưa cung cấp REST API. Đây là những gì nó sẽ cung cấp khi có.',
  'apiDocs.notRoutedHint': 'Bản Python chưa cung cấp REST API: tính năng này sẽ có trong một bản phát hành sau.',
  'apiDocs.mcp.noSchemas': 'Bản Python chưa có máy chủ MCP, nên các công cụ được liệt kê mà không có tham số.',
};

export default port;
