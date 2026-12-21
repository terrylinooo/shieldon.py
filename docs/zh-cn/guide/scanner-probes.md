# 扫描器探测

[全部文档](README.md)

漏洞扫描器会在每个站点上试探同一批路径：`/.env`、`/.git/config`、`/wp-login.php`、`/phpmyadmin/`、`/backup.sql`、`/vendor/phpunit/.../eval-stdin.php` 以及各类 WebShell 文件名。`ProbeRule` 阶段会拒绝这类请求，并封禁持续试探的客户端。本页介绍该封禁机制、探测路径目录、如何选择分组与编写匹配模式，以及为何应用自身的路由始终优先。

## 工作机制 {#what-it-does}

`ProbeRule` 会拒绝任何指向探测路径的请求（无论使用何种 HTTP 方法），原因为 `scan_probe`；一旦客户端在 `ban_window` 秒内发起了 `ban_after` 次此类请求（默认为 10 分钟内 3 次），便会将其封禁 `ban_seconds` 秒（默认为一天；设为 `None` 表示永久封禁，同时会推送至[边缘防火墙](edge-firewalls.md)）。无论是否封禁，每次探测请求本身都会被拒绝：计数阈值只是为了放过偶然点到一个过期链接的普通用户，而扫描器往往会一口气试探几十个路径。

- 计数保存在你传给 `RequestedBans` 的计数器存储中，因此只要该存储在服务器之间共享，计数也会共享。如果没有计数器存储，`RequestedBans` 会在第一次探测时就执行封禁。
- 计数采用当前窗口与上一个窗口相加的方式，因此即便扫描器卡着窗口边界控制探测节奏，也依然会被累计。
- 与频率过滤器相同，它按网段（`ipv6_prefix`，默认 /64）对 IPv6 客户端计数；被计数捕获的每个地址都会被封禁。
- 该封禁会以 `probe_ban` 触发[告警通知](alerts.md)；对于公网站点，请不要将它列入告警的 `kinds`，因为扫描探测是任何公网站点都会遇到的背景噪声。

中间件会看到每一个请求，因此无论你的路由如何，每次探测都会到达该阶段。

![扫描器探测如何到达防火墙：中间件先于你的路由器看到每一个请求；扫描器探测阶段将路径与路径目录进行比对，放行由你的应用提供服务的路径（AppRoutes），其余的则以 403 拒绝并以 scan_probe 记录，在 10 分钟内第三次探测时将该地址封禁一天。](../../images/probes.svg)

## 路径目录 {#the-catalogue}

探测路径按分组组织，维护在 `shieldon.probes.default_catalogue.DefaultCatalogue` 中，并随包版本更新：

| 分组 | 示例 |
|---|---|
| `dotfiles` | 任意深度下的 `.env`、`.env.*`、`.git/`、`.svn/`、`.aws/`、`.ssh/`、`.htpasswd`、`.DS_Store`、`.idea/` |
| `wordpress` | `wp-login.php`、`xmlrpc.php`、`wp-config*`、`wp-admin/`、`wp-includes/`、`wp-content/plugins/`（不含 `wp-content/uploads`） |
| `db_admin` | 任意深度下的 `phpmyadmin*/`、`adminer*.php`；根路径下的 `/pma/`、`/adminer/` |
| `server_info` | `phpinfo.php`、`info.php`、`server-status` |
| `cms` | Drupal、Joomla、Magento、TYPO3 及其他 CMS 路径 |
| `frameworks` | `_ignition/`、`telescope/`、`horizon/`、`_debugbar/`、`vendor/phpunit/`；根路径下的 `/actuator/` |
| `config_files` | `config.json`、`config.php.bak`、`web.config`、`docker-compose.yml`、`appsettings.json` |
| `backups` | `*.sql` 及其压缩包、`backup.zip`、`site.tar.gz` 及其他编辑器备份文件；根路径下的 `/backup/`、`/backups/` |
| `webshells` | `shell*.php`、`c99.php`、`wso*.php`、`alfa*.php` |
| `devices` | 路由器、VPN 网关、Exchange、Tomcat、WebLogic 与 Solr 路径 |
| `php_files` | 任意 `.php`、`.asp`、`.aspx` 或 `.jsp` URL；默认关闭 |

普通单词形式的模式（`backups`、`adminer`、`actuator`）仅从根路径起匹配，因此 `/settings/backups` 依然归你的应用所有。Python 站点不会提供任何 `.php` 文件，因此在这类站点上开启 `php_files` 通常是安全的，还能捕获其他分组未列出的所有 PHP 探测。

## 选择分组与模式 {#choosing-groups-and-patterns}

`DefaultCatalogue.groups()` 返回内置分组，但不包括默认关闭的分组（`DefaultCatalogue.OFF`，即 `php_files`）；也可以改为传入要排除的分组名称。`ProbeCatalogue` 接受按尝试顺序排列的分组，以及例外路径：即永远不算作探测的路径，例如由 Web 服务器直接提供、不经过应用的路径，或曾经使用过的路径（从 WordPress 迁出的站点仍保留着指向 `/wp-content/...` 的旧链接）。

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

请在启动时构建一次路径目录：它会在那时编译其中的模式。`probes.find(path)` 会说明哪个模式命中了某个路径，相当于 PHP 版面板提供的测试器。它接受的是该阶段所看到的路径，即已解码并解析后的路径（`/.env`，而非 `/%2eenv`）；对于原始请求路径，请传入访客的 `visitor.normalized_path`。运行时设置 `probes.disabled_groups`、`probes.enabled_groups`、`probes.patterns`、`probes.exceptions` 以及与封禁相关的键保存的是同样的选择，供你在需要时让管理员修改；详见[配置](configuration.md#run-time-settings)。

## 编写匹配模式 {#writing-a-pattern}

模式的写法与路径目录中的相同，不使用正则表达式：

| 模式 | 匹配范围 |
|---|---|
| `/wp-login.php` | 根路径下的该路径。 |
| `/wp-admin/` | 以 `/` 结尾：匹配该路径及其下的所有路径。 |
| `/*.sql` | `*` 匹配单个路径段内的任意字符。 |
| `**/.env` | 开头路径段为 `**` 时匹配任意深度：`/.env`、`/api/.env` 和 `/django/core/.env` 都会匹配。 |

匹配时忽略字母大小写。每个模式除 `*` 和 `/` 外至少需要 3 个字符，且最多只能有 8 个星号，因此不会有模式能匹配所有路径；不符合要求的模式会抛出 `InvalidProbePattern`。模式中的路径段不能以点号结尾，因为参与比对的路径都不会保留末尾的点号。

路径在比对前会经过解码和解析：`\` 视为 `/`，每个路径段会在 NUL 字节处截断，并去除末尾的点号和空格。因此 `/%2eenv`、`//.env`、`/x/../.env`、`/.ENV` 和 `/.env.` 都等价于 `/.env`。

## 应用自身的路由始终优先 {#a-route-of-your-app-always-wins}

由你的应用提供服务的路径永远不会被视为探测，无论模式如何配置：提供 `/info.php` 的应用可以继续正常使用它。请以 `AppRoutes` 的形式把你的路由交给 `ProbeRule`，这是一个只有一个方法 `answering(visitor)` 的对象，返回为访客路径提供服务的路由，或返回 `None`。`StaticAppRoutes` 接受一个路径列表，写法与模式相同：

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

也可以直接询问框架的路由器。`AppRoutes` 不得抛出异常，也不得把能响应任意路径的路由（例如 `/<path:anything>` 这样的通配路由，或 fallback 路由）计算在内：否则所有路径都会被视为你的路由。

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

该阶段只会针对被某个模式命中的路径询问路由器，因此普通请求不会查询路由器。如果没有提供 `routes`，则只有例外路径能表明哪些路径属于你的应用。

### 单页应用与通配路由 {#single-page-apps-and-catch-all-routes}

单页应用或通配路由会把所有路径交给同一个处理器，因此没有任何探测路径算是“你的”路由，该阶段会在处理器运行之前拒绝每一个探测路径。如果你的前端路由使用了某个模式所列出的路径（例如 `/backups` 页面或 `/adminer` 界面），请将其加入例外路径，或关闭对应分组；`probes.find()` 会告诉你是哪个模式命中了该路径。

## 不触发封禁的命中 {#hits-that-do-not-ban}

其余部分与[蜜罐](honeypot.md#hits-that-do-not-ban)相同：

- 内网地址会被拒绝，但绝不会被封禁。
- 已有的手动封禁保持不变。
- 声称自己是可信爬虫（使用你传入的 `crawlers` 之一的 User-Agent）却未通过验证的客户端，最多只会被封禁 10 分钟。
- 浏览器为其他站点发起的请求（例如某人页面上指向 `/.env` 的 `<img>`）会被拒绝，但除非你传入 `ban_cross_site=True`，否则不会被封禁；关于该开关能捕获与无法捕获的情况，请参阅[封禁跨站发起的请求](cross-site-bans.md)。

请将该阶段放在 IP 规则、已存储规则和可信爬虫之后；在用你自己的安全扫描器扫描站点之前，请先将其加入允许列表。在应用前端被缓存的页面（CDN、Web 服务器直接提供的静态文件）永远不会到达 Python；由 Web 服务器自行响应的探测请求也是如此，例如在拒绝访问点文件的规则下对 `/.git/config` 的请求。

## 延伸阅读 {#see-also}

- [蜜罐](honeypot.md)。
- [封禁跨站发起的请求](cross-site-bans.md)。
- [规则组件](rule-components.md#try-a-request)：在检查管道中试运行某个路径。
