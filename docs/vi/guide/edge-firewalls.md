# Tường lửa biên

[Tất cả tài liệu](README.md)

Shieldon quyết định ai bị chặn; một tường lửa biên (Cloudflare, AWS WAF,
Google Cloud Armor, Azure WAF) có thể loại bỏ các client đó trước khi chúng
chạm tới máy chủ. Trang này trình bày những gì được đẩy lên và những gì không
bao giờ được đẩy, cách thiết lập đồng bộ, cách cấu hình cùng giới hạn của
từng nhà cung cấp, và cách đọc địa chỉ thực của client phía sau một biên.

- [Những gì được đẩy lên](#what-is-pushed)
- [Những gì không bao giờ được đẩy lên](#what-is-never-pushed)
- [Cách đồng bộ hoạt động](#how-the-sync-works)
- [Thiết lập](#setting-it-up)
- [Các nhà cung cấp](#providers)
- [IP thực của client phía sau biên](#the-real-client-ip-behind-an-edge)

## Những gì được đẩy lên {#what-is-pushed}

- **Lệnh chặn vĩnh viễn và lệnh chặn thủ công**: mọi lệnh chặn thủ công (có
  hoặc không có thời hạn), các lệnh chặn tạm thời đã được nâng thành vĩnh
  viễn, và các lệnh chặn vĩnh viễn do một tầng yêu cầu (của
  [honeypot](honeypot.md), của [thăm dò của trình quét](scanner-probes.md),
  với `ban_seconds=None`). Một lệnh chặn có thời hạn do một tầng yêu cầu sẽ
  không được đẩy lên: nó sẽ gây xáo trộn liên tục cho danh sách ở biên và có
  thể đẩy các lệnh chặn thủ công vượt quá ngưỡng giới hạn.
- **Lệnh chặn tạm thời ở lại trong ứng dụng.** Tường lửa sẽ thử thách những
  người truy cập đó, và việc giải CAPTCHA sẽ gỡ bỏ lệnh chặn, điều mà một
  client bị loại bỏ ngay ở biên không bao giờ làm được.
- **Ưu tiên lệnh chặn thủ công trước, rồi đến các lệnh mới nhất, tối đa một
  ngưỡng giới hạn** (`max_entries`, mặc định 1,000), để các lệnh chặn tự động
  không bao giờ chiếm chỗ của lệnh chặn thủ công. Các lệnh chặn cũ hơn vượt
  quá ngưỡng vẫn nằm lại ở tường lửa, nơi chúng tiếp tục bị từ chối. Hãy giữ
  ngưỡng này trong giới hạn của nhà cung cấp (xem từng
  [nhà cung cấp](#providers)).

`DesiredBlocklist.pushes(rule)` là phép kiểm tra: nó cho biết một quy tắc đã
lưu có phải là quy tắc mà quá trình đồng bộ sẽ đẩy lên hay không.

## Những gì không bao giờ được đẩy lên {#what-is-never-pushed}

Một mục không bao giờ được đẩy lên nếu nó trùng bất kỳ địa chỉ nào với:

- một dải địa chỉ mục đích đặc biệt: private, loopback, link-local, CGNAT,
  tài liệu (documentation), benchmark, multicast và vùng dành riêng;
- `never_block`: các địa chỉ và dải bạn liệt kê, chẳng hạn như địa chỉ của
  chính máy chủ, bộ cân bằng tải và văn phòng;
- `allowed`: danh sách IP cho phép (allow list) mà `IpRule` của bạn sử dụng;
- một trình thu thập dữ liệu đã được `TrustedBotRule` xác minh, khi bạn truyền
  `is_verified` của nó vào làm `is_trusted_bot`.

## Cách đồng bộ hoạt động {#how-the-sync-works}

Mỗi lần chạy sẽ đọc danh sách của nhà cung cấp, đối chiếu với các lệnh chặn
cần có mặt tại đó rồi áp dụng phần chênh lệch, xóa trước rồi mới thêm, nhờ
vậy các lệnh chặn đã gỡ hoặc hết hạn sẽ rời khỏi danh sách, và một lần chạy
lỗi, sự cố gián đoạn tại nhà cung cấp hay thao tác chỉnh tay sẽ được sửa lại
đúng ở lần chạy tiếp theo. Shieldon xóa mọi mục không phải do nó đưa lên, vì
vậy **hãy cấp cho Shieldon một danh sách riêng**, được chặn bởi một quy tắc
WAF. Không cần cloud SDK nào: mọi nhà cung cấp đều được giao tiếp qua HTTP
client của thư viện chuẩn, các yêu cầu AWS được ký bằng Signature Version 4,
còn khóa service account của Google được ký bằng bộ ký RSA có sẵn. Không có
bước nào ở đây chạy trên luồng xử lý yêu cầu, nên sự cố ở biên không bao giờ
làm chậm trang web của bạn.

## Thiết lập {#setting-it-up}

Chạy đồng bộ từ cron, ví dụ năm phút một lần, trên một máy chủ, với cùng kho
quy tắc như ứng dụng của bạn:

```python
import os
import sys

from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient

http = UrllibEdgeHttp(UrllibClient(timeout=10))

sync = EdgeSync(
    DesiredBlocklist(
        rules,
        # Never pushed: your own servers and load balancers, and the list IpRule allows.
        EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config.IP_ALLOW),
        max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
    ),
    EdgeProviders.from_settings(
        http,
        {
            "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN"),
            "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID"),
            "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID"),
        },
    ),
)

# python shieldon_edge.py --dry-run shows the difference and changes nothing.
for result in sync.run(dry_run="--dry-run" in sys.argv).values():
    print(result.summary())
```

- `EdgeProviders.from_settings()` khởi tạo một nhà cung cấp cho mỗi bộ cài
  đặt đầy đủ, và bỏ qua những bộ có cài đặt trống hoặc thiếu. Một bộ đã đặt
  nhưng sai định dạng sẽ bị bỏ qua và được báo lại (một `InvalidEdgeSetting`
  nêu tên khóa bị lỗi, gửi tới callable `report` của nó hoặc logger
  `shieldon.edge`), còn các nhà cung cấp khác vẫn đồng bộ bình thường. Các
  khóa của từng nhà cung cấp được liệt kê trong mục
  [Các nhà cung cấp](#providers).
- `run()` không bao giờ ném ngoại lệ vì một nhà cung cấp: mỗi kết quả cho
  biết những gì đã thay đổi (`added`, `removed`, `held`, `excluded`,
  `over_cap`) và, khi thất bại, lý do (`error`), với thông tin xác thực đã
  được che đi; `summary()` là một dòng.
- Mỗi danh sách chỉ chạy một lượt đồng bộ tại một thời điểm: hãy tự giữ một
  khóa (lock) nếu hai máy chủ có thể chạy cùng lúc.
- Để một lệnh chặn có mặt ở biên sớm hơn lần chạy kế tiếp, hãy chạy đồng bộ
  cả sau khi chặn, từ một thread hoặc hàng đợi tác vụ của bạn, không bao giờ
  trong yêu cầu.

### Lưu lại từng lần chạy {#keeping-each-run}

`SyncEdge` chạy cùng `EdgeSync` đó và lưu từng lần chạy vào một
`EdgeStateRepository` (`SqlEdgeStateRepository`), phục vụ cho health check
hoặc một trang quản trị do bạn tự xây; nó phát ra `EdgeSynced`:

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

Một lần chạy thử (dry run) không thay đổi gì và không ghi lại gì. Các cài đặt
lúc chạy `edge.drivers`, `edge.max_entries`, `edge.never_block`,
`edge.dry_run`, `edge.skip_trusted_bots` và
`edge.providers.<provider>.<field>` (các trường bên dưới, thông tin xác thực
được mã hóa; xem [Cấu hình](configuration.md#credentials)) chứa cùng những
lựa chọn này, nếu bạn muốn cho quản trị viên thay đổi chúng.

## Các nhà cung cấp {#providers}

Tên các nhà cung cấp là `cloudflare`, `aws`, `google` và `azure`. Mỗi mục
trình bày cách thiết lập với quyền hạn tối thiểu, các cài đặt mà
`EdgeProviders.from_settings()` đọc, và các giới hạn mà `max_entries` cần
nằm trong.

### Cloudflare {#cloudflare}

Một **IP list** cấp tài khoản, được dùng bởi một **WAF custom rule** trên mỗi
zone cần loại bỏ các client.

1. Tạo một custom list loại IP trong tài khoản (Manage Account >
   Configurations > Lists), ví dụ `shieldon_bans`. Không dùng nó vào việc gì
   khác: quá trình đồng bộ sẽ xóa mọi mục không phải do nó đưa vào.
2. Thêm một WAF custom rule vào zone, biểu thức `ip.src in $shieldon_bans`,
   hành động Block
   ([dùng list trong biểu thức](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)).
3. Tạo một API token chỉ với một quyền duy nhất **Account Filter Lists
   Edit** cho tài khoản đó.
4. Đặt `cloudflare_api_token`, `cloudflare_account_id` và
   `cloudflare_list_id` (mỗi id gồm 32 ký tự thập lục phân; id của list nằm
   trong URL của list trên dashboard).

Giới hạn ([custom lists](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)):

- Một IP list nhận địa chỉ và dải IPv4 từ /8 đến /32, địa chỉ và dải IPv6 từ
  /12 đến /128; các dải rộng hơn sẽ bị từ chối.
- Số mục trên tất cả custom list: 10,000 với gói Free, Pro và Business,
  500,000 với Enterprise; gói Free chỉ có một custom list. Hãy đặt
  `max_entries` thấp hơn giới hạn của gói trừ đi số mục các list khác đang
  giữ.
- Tối đa 1,000,000 lượt thay đổi mục, và tối đa 30,000 yêu cầu API thay đổi
  mục, trong 12 giờ. Mỗi lô là một yêu cầu; với lô mặc định 1,000 và chạy
  năm phút một lần thì không gần chạm giới hạn nào.

### AWS WAF {#aws-waf}

Hai **IP set**, một `IPV4` và một `IPV6` (một IP set chỉ chứa một phiên bản
địa chỉ), mỗi set được tham chiếu bởi một IP set reference statement trong
một quy tắc Block của web ACL. Một nhà cung cấp quản lý cả hai; nếu chỉ cấp
một set, các lệnh chặn của phiên bản còn lại sẽ bị bỏ qua vì không được hỗ
trợ.

1. Tạo các IP set trong Region của web ACL (với CloudFront, scope
   `CLOUDFRONT` tại `us-east-1`), ví dụ `shieldon-v4` (IPv4) và
   `shieldon-v6` (IPv6), để trống. Không dùng chúng vào việc gì khác.
2. Thêm một quy tắc vào web ACL: khớp "IP set" với từng set, hành động Block
   (hoặc một quy tắc với OR statement bao cả hai).
3. Tạo một danh tính IAM cho quá trình đồng bộ chỉ với policy này (hai ARN
   nằm trên trang của từng IP set):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": ["wafv2:GetIPSet", "wafv2:UpdateIPSet"],
       "Resource": [
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v4/a1b2c3d4-...",
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v6/a1b2c3d4-..."
       ]
     }]
   }
   ```

   Với `aws_scope` là `CLOUDFRONT`, các set mang tính toàn cục, nên ARN của
   chúng có dạng
   `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...`.
4. Đặt `aws_access_key_id`, `aws_secret_access_key`, `aws_region`,
   `aws_ipv4_set_name` cùng `aws_ipv4_set_id`, `aws_ipv6_set_name` cùng
   `aws_ipv6_set_id`, và `aws_scope` (`REGIONAL`, mặc định, hoặc
   `CLOUDFRONT`). Với thông tin xác thực tạm thời, đặt thêm
   `aws_session_token`; chúng sẽ hết hạn, nên thứ chạy đồng bộ phải làm mới
   chúng.

Các Region thương mại và GovCloud (`us-gov-*`) được hỗ trợ; các Region Trung
Quốc (`cn-*`) và cô lập (`*-iso*-*`) bị từ chối như một lỗi cài đặt
`aws_region`. Địa chỉ được gửi đi theo ký pháp CIDR (`192.0.2.44/32`).

Giới hạn ([AWS WAF quotas](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)):
10,000 địa chỉ theo ký pháp CIDR mỗi IP set (cố định; nhà cung cấp từ chối
ghi nhiều hơn, nên hãy giữ `max_entries` trong 10,000 cho mỗi phiên bản);
mặc định 100 IP set mỗi tài khoản và Region; một lời gọi mỗi giây tới hành
động Update và năm lời gọi mỗi giây tới hành động Get, cho mỗi tài khoản và
Region, và lô 10,000 giúp mỗi lần chạy nằm thoải mái trong giới hạn đó.

### Google Cloud Armor {#google-cloud-armor}

Một quy tắc security policy của Cloud Armor chỉ chứa được mười dải, nên các
lệnh chặn được đưa vào **address group** của Network Security, được tham
chiếu bởi một quy tắc deny. Một group là IPv4 hoặc IPv6, cố định khi tạo,
dung lượng của nó cũng vậy, nên nhà cung cấp giữ hai group, mỗi phiên bản một
group (có thể bỏ một trong hai). Address group yêu cầu **Cloud Armor
Enterprise** và chỉ hoạt động với global backend security policy.

1. Bật Network Security API (`networksecurity.googleapis.com`).
2. Tạo các group, ví dụ:

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. Thêm một quy tắc deny vào backend security policy, biểu thức
   `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)`.
4. Tạo một service account và một khóa JSON cho nó, rồi cấp cho nó, trên
   project, một custom role chỉ gồm `networksecurity.addressGroups.get`,
   `networksecurity.addressGroups.update` và
   `networksecurity.operations.get`. Role có sẵn Compute Network Admin cũng
   dùng được, nhưng cấp nhiều quyền hơn hẳn.
5. Đặt `google_credentials` (chính nội dung khóa JSON, hoặc đường dẫn tới
   tệp chứa nó, chỉ quá trình đồng bộ được đọc), `google_ipv4_group` và/hoặc
   `google_ipv6_group`, và tùy chọn `google_project_id` (mặc định là
   `project_id` của khóa) cùng `google_location` (`global`).

Giới hạn ([quotas](https://docs.cloud.google.com/armor/quotas)): một group
chứa tối đa bằng dung lượng đặt khi tạo, nhiều nhất 150,000 dải IPv4 hoặc
50,000 dải IPv6; một lời gọi thay đổi tối đa 50,000 dải IPv4 hoặc 20,000 dải
IPv6. Hãy giữ `max_entries` trong dung lượng của các group; vượt quá, Google
sẽ từ chối thay đổi và kết quả sẽ báo điều đó.

### Azure WAF {#azure-waf}

Các custom rule với điều kiện `IPMatch` trong một WAF policy của **Front
Door** hoặc **Application Gateway**. Nhà cung cấp sở hữu các quy tắc tên
`{prefix}1`, `{prefix}2`, ... (mặc định `ShieldonBans1`, ...) với độ ưu tiên
từ `azure_first_priority` trở lên (mặc định từ 90 đến 99), và giữ nguyên mọi
quy tắc cùng cài đặt khác của policy như khi nó đọc được. Một quy tắc chứa
tối đa 600 dải, nên các lệnh chặn được chia ra bao nhiêu quy tắc tùy nhu
cầu, tối đa `azure_max_rules` (mặc định 10).

1. Tạo (hoặc chọn) WAF policy gắn với endpoint Front Door hoặc Application
   Gateway. Giữ trống các độ ưu tiên từ `azure_first_priority` đến
   `azure_first_priority + azure_max_rules - 1`: quá trình đồng bộ từ chối
   chạy khi có quy tắc khác đang dùng một trong số đó.
2. Đăng ký một app trong Entra ID, tạo một client secret cho nó, và cấp cho
   service principal của nó, chỉ trên policy đó, một custom role gồm:
   - Front Door: `Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read`
     và `/write`;
   - Application Gateway: `Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read`
     và `/write`.
3. Đặt `azure_tenant_id`, `azure_client_id`, `azure_client_secret`,
   `azure_subscription_id`, `azure_resource_group`, `azure_policy_name`,
   `azure_policy_type` (`front_door`, mặc định, hoặc
   `application_gateway`), và tùy chọn `azure_rule_prefix`,
   `azure_first_priority`, `azure_max_rules`, `azure_values_per_rule`,
   `azure_match_variable` và `azure_ipv6` (bên dưới).

Địa chỉ mà một quy tắc so sánh:

- Front Door có `SocketAddr`, địa chỉ đã kết nối tới Front Door, và
  `RemoteAddr`, địa chỉ client gốc, thường lấy từ `X-Forwarded-For`, thứ mà
  client có thể tự ghi. Nhà cung cấp mặc định dùng `SocketAddr`, địa chỉ mà
  một client bị chặn không thể thay đổi. `azure_match_variable` phải khớp
  với header mà Shieldon dùng để đọc IP của client: với `SocketAddr`, hãy đọc
  `X-Azure-SocketIP` (thứ mà `VisitorFactory.for_edge(TrustedEdge.AZURE)`
  đọc), không bao giờ đọc `X-Azure-ClientIP`, nếu không Shieldon sẽ chặn một
  địa chỉ do client tự ghi trong khi quy tắc ở biên lại so sánh một địa chỉ
  khác. Chỉ đặt `RemoteAddr` khi có một proxy tin cậy đứng trước Front Door
  và Shieldon đọc địa chỉ mà proxy đó chuyển tiếp.
- Các quy tắc của Application Gateway so sánh `RemoteAddr`, địa chỉ của kết
  nối, và `IPMatch` của nó chỉ nhận IPv4; các lệnh chặn IPv6 bị bỏ qua vì
  không được hỗ trợ.
- Tài liệu tham chiếu của Front Door không nói rõ `IPMatch` có nhận IPv6 hay
  không, nên các lệnh chặn IPv6 cũng bị bỏ qua ở đó trừ khi đặt
  `azure_ipv6`; hãy thử trên policy của bạn trước khi đặt, vì một lần ghi bị
  từ chối cũng sẽ chặn luôn các lệnh chặn IPv4.

Giới hạn: 100 custom rule mỗi policy trên cả hai, dùng chung với các quy tắc
của riêng bạn; 600 dải IP mỗi custom rule (Front Door) và 540 mỗi điều kiện
khớp trên Application Gateway (600 với CRS 3.2 hoặc DRS).
`azure_values_per_rule` mặc định là 600 trên Front Door và 540 trên
Application Gateway (tối đa 600), và độ ưu tiên của Application Gateway chạy
từ 1 đến 100. Nhà cung cấp từ chối ghi nhiều hơn `azure_max_rules` x
`azure_values_per_rule` mục (mặc định 6,000 hoặc 5,400); hãy giữ
`max_entries` trong giới hạn đó.

## IP thực của client phía sau biên {#the-real-client-ip-behind-an-edge}

Phía sau một biên, kết nối đến từ biên: mọi lệnh chặn sẽ rơi vào địa chỉ của
biên. Hãy tạo visitor bằng `VisitorFactory.for_edge()` và truyền nó vào
middleware. Khi đó Shieldon đọc client từ header của biên, chỉ khi kết nối
đến từ các dải địa chỉ đã công bố của biên (hoặc các `proxies` bạn liệt kê,
chẳng hạn bộ cân bằng tải của riêng bạn nằm giữa biên và máy chủ), duyệt
`X-Forwarded-For` từ phải sang. Mỗi lần chỉ một biên: các biên gửi header
khác nhau.

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware

visitors = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=["10.0.0.0/8"])
app = AsgiMiddleware(app, guard, visitors)

# With ranges refreshed into a directory of your own (below):
visitors = VisitorFactory.for_edge(
    TrustedEdge.CLOUDFLARE, EdgeRanges.load(TrustedEdge.CLOUDFLARE, "/var/lib/myapp/edge-ranges")
)
```

| Biên | Header | Dải được tin cậy |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | Các dải IP của Cloudflare |
| `TrustedEdge.AWS` | `X-Forwarded-For` | Các máy chủ hướng về origin của CloudFront (`CLOUDFRONT_ORIGIN_FACING`) |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`, trừ địa chỉ của chính bộ cân bằng tải | `130.211.0.0/22`, `35.191.0.0/16`, `2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | service tag `AzureFrontDoor.Backend` |

- Bộ cân bằng tải của Google nối thêm `client, load-balancer` vào
  `X-Forwarded-For`, nên factory bỏ qua một mục sau mỗi chặng đến từ các dải
  của Google, và chỉ trong trường hợp đó.
- `X-Azure-SocketIP` là địa chỉ mà các quy tắc `SocketAddr` của Front Door so
  sánh; `X-Azure-ClientIP`, thứ client có thể tự ghi, không bao giờ được đọc.
- AWS Application Load Balancer không có dải địa chỉ công bố: hãy thêm các
  subnet của nó vào `proxies`. Phía sau CloudFront và một ALB, factory tin
  cậy cả hai.
- Các dải địa chỉ đi kèm Shieldon, cùng ngày công bố, và không bao giờ được
  tải về trong một yêu cầu. Để dùng dữ liệu mới hơn, hãy tải danh sách của
  Cloudflare hoặc AWS (`EdgeRanges.SOURCES`) từ một tác vụ chạy hằng tuần,
  phân tích bằng `EdgeRanges.parse(edge, body)` và lưu bằng
  `EdgeRanges.write(edge, ranges, updated, source, directory)`; tệp service
  tag của Azure đổi chỗ mỗi tuần và phải tải về thủ công
  (`EdgeRanges.AZURE_DOWNLOAD`). `EdgeRanges.load(edge, directory)` ưu tiên
  tệp đó hơn dữ liệu đi kèm. Google chỉ mô tả các dải của mình bằng văn bản,
  nên chúng thay đổi theo bản phát hành của Shieldon.

```python
from datetime import UTC, datetime

from shieldon.http_client.message import HttpRequest

edge = TrustedEdge.CLOUDFLARE
response = UrllibClient(timeout=10).send(HttpRequest("GET", EdgeRanges.SOURCES[edge.value]))
ranges = EdgeRanges.parse(edge, response.body.decode())
EdgeRanges.write(
    edge, ranges, datetime.now(UTC).date().isoformat(), EdgeRanges.SOURCES[edge.value], "/var/lib/myapp/edge-ranges"
)
```

Header của biên chỉ áp dụng cho `Visitor` của chính Shieldon: hãy cấu hình
cả cơ chế xử lý proxy của framework (`ProxyFix` của Werkzeug,
`SECURE_PROXY_SSL_HEADER` của Django, `--forwarded-allow-ips` của Uvicorn)
cho phần còn lại của ứng dụng. Nếu có một bộ cân bằng tải giữa biên và ứng
dụng, xem
[Chạy trên nhiều máy chủ](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge).

## Xem thêm {#see-also}

- [fail2ban](fail2ban.md): chặn trên một máy chủ đơn lẻ được truy cập trực
  tiếp, không qua biên.
- [Lệnh chặn, lệnh cho phép và việc dọn dẹp](actions.md): các lệnh chặn được
  đẩy lên.
