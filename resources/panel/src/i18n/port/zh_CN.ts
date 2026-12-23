import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, for the keys
 * the contract README's "The frontend's own words" lists, where the PHP
 * package names its commands, its configuration and Laravel (PANEL.md,
 * "What differs from PHP").
 */
const port: Partial<Messages> = {
  'edge.unreadable': '无法读取同步状态。请运行“shieldon migrate”。',
  'secret.hintConfig': '来自在代码中传入的设置（static_settings），没有存在这里。在这里输入的新值会加密保存，之后不再显示。',
  'logo.configured': '在 panel.logo_url 中设置',
  'system.intro': '这套站点如何配置、运行是否正常，无需打开配置文件或运行命令即可查看。此页面只读：不会更改任何设置。',
  'system.healthIntro': '健康检查，每次打开此页面时运行，不会访问外部网络。',
  'system.healthNetworkIntro': '联网的健康检查：已向每个边缘防火墙读取其列表。',
  'system.envVar': '环境变量：',
  'system.storageIntro': '短期计数器保存在计数器存储中（counters.driver）；规则、防火墙日志和设置保存在数据库中（database.driver）。将计数器清零不会解除任何封禁。',
  'system.storage.settings.what': '在“设置”页修改过的值，优先于在代码中传入的设置（static_settings）。',
  'system.storage.status.per_request': '仅限本进程',
  'system.storage.hint.per_request': '保存在本进程的内存中（{driver}）：进程结束即丢失，且每个 worker 进程各自保存一份。单台服务器请将 database.driver 设为 sqlite，多台请设为 mysql 或 pgsql。',
  'system.row.php': 'Python',
  'system.row.laravel': '服务器接口',
  'system.row.app_key': '后台密钥',
  'blocklist.keepBanNote': '之后 never_block 会把当前生效的整份清单存进数据库，所以日后改 static_settings 要到边缘防火墙页点「使用配置文件的值」才会生效。',
  'ranges.manualList': '{edge} 每周把列表放到新的网址：请下载最新的列表，再把其中的范围加到下方。',
  'components.how.config': '默认顺序由传给 build(stages=...) 的阶段决定，这些阶段默认开启（static_settings 中的 pipeline.enabled 和 pipeline.disabled 也可以开启或关闭阶段）；在这里保存的内容会逐一覆盖它，点“回到配置文件”即可清除。更改从下一个请求开始生效；有错误的顺序会被拒绝。',
  'components.fromConfig': '在这里保存顺序之前，使用的是传给 build(stages=...) 的顺序。',
  'components.resetConfirm': '要清除在这里保存的顺序和开关吗？从下一个请求起恢复为传给 build(stages=...) 的顺序，开关则依照该列表和 static_settings。',
  'components.resetDone': '检查流程已回到传给 build(stages=...) 的顺序，从下一个请求起生效。',
  'probes.intro': '分组和其中的模式随 Shieldon 提供；static_settings 可以整份替换（probes.catalogue），或另外添加（probes.extra）。要关闭分组、添加自己的模式和例外，请在上面的选项中设置；之后版本新增的分组默认开启。网站自己的路由优先于模式，但单页应用或接住所有路径的路由会响应每个路径：它真正提供的路径请列为例外。',
  'help.edge.providers.google.credentials': '服务账号的 JSON 密钥，该账号只有 networksecurity.addressGroups.get、.update 和 networksecurity.operations.get 权限。密钥文件的路径只能在 static_settings 中设置。',
  // The contract's 1.3.0 list (README, "The frontend's own words").
  'edgePage.intro': '把永久封禁推送到 Cloudflare、AWS WAF、Google Cloud Armor 或 Azure WAF。在这里保存的值会从下一次同步起取代 static_settings 中的值；点“使用配置文件的值”即可改回。',
  'edgePage.proxyNone': '无：由传给中间件的 VisitorFactory 决定客户端 IP。',
  'edgePage.proxyHint': '请在代码中设置（build(trusted_edge=...)，把它的 Setup.visitors() 传给中间件），不在这里修改：设错会让每个访客都变成边缘网络的地址。',
  'settings.intro': '更改从下一个请求开始生效。在这里改的值会替代 static_settings 中的值；点击“使用配置文件的值”可以改回来。',
  'components.stored': '已在这里保存并覆盖代码默认值的：与 build(stages=...) 顺序不同时的顺序，以及标记为“在这里设置”的开关。其余都按配置文件。',
  'stage.rule_list.description': '应用「规则」页面与代码中 BanIp、AllowIp 创建的允许与封禁，以及被要求验证的访客所受的临时封禁。被允许的地址会跳过之后的所有组件；临时封禁的地址会被要求验证，直到封禁结束或通过 CAPTCHA。每个请求一次数据库查询。',
  'stage.honeypot.description': '封禁请求诱饵网址的客户端，不论用哪种 method。这些网址由 TrapGenerator 生成、TrapFile 写入文件，在前端构建时藏进网站的脚本里。真人不会访问它们，只有从脚本里抓网址的扫描器和机器人才会请求。请求会被拒绝，地址会被封禁，默认一天。浏览器替别的网站发出的请求（例如别人网页上的图片）只会被拒绝、不会封禁，除非你开启这个选项；所以默认情况下没人能靠嵌入诱饵网址让你的访客被封禁。请放在 IP 允许列表、已保存的规则和信任的爬虫下面，它们放行的访客就不会经过这里；自称爬虫但无法验证的客户端最多封禁 10 分钟。诱饵文件存在之前不做任何事。在内存中检查。',
  'stage.header.description': '两种情况会拒绝请求：static_settings 的 rules.header.deny 指定的请求头，值中含有列表里的任一字符串；或“必须有的请求头”中的请求头不存在、或值只有空白。请求头名称和字符串都不区分大小写；字符串出现在值的任何位置即算匹配，是普通文本，不是正则表达式。两个列表默认都是空的，填写之前不会拒绝任何请求。在内存中比对。',
  'stage.cookie.description': '一直没有带着浏览器脚本设置的 cookie 来请求页面的客户端，会被要求验证。布局中必须放置 CookieFilter.script() 生成的脚本，否则每个访客请求几次后都会被要求验证。',
  'stage.multi_session.description': '打开的 session 超过上限的客户端（例如丢弃 cookie 的机器人）会被要求验证。必须把读取 session id 的函数（session_id）传给 Shieldon 的中间件；共用同一个地址的人会共用这个上限。',
  'help.edge.sync_on_change': '关闭时，只有定时的 shieldon edge-sync 会推送更改。',
  'system.storage.custom': '应用自行传入、替代 Shieldon 默认实现的存储：',
  'system.storage.hint.undefined': '配置中没有指定这个 store 或连接（database.driver、counters.driver），下方的健康检查有更多说明。',
  'apiDocs.mcp.limit.never_block': '服务器自己的地址（edge.never_block）；',
  'system.configCached': '配置（ShieldonConfig 与 SHIELDON_ 环境变量）在进程启动时读取，因此修改后需重启才会生效。',
  'system.routesCached': '后台的路由在进程启动时设置，因此开关后台后需重启才会生效。',
  'mcp.status.not_routed': 'Python 版尚未提供',
  'mcp.disabledHint': 'Python 版还没有 MCP 服务器，会在之后的版本中加入。',
  'mcp.notInstalledHint': 'Python 版还没有 MCP 服务器，会在之后的版本中加入。',
  'mcp.notRoutedHint': 'Python 版还没有 MCP 服务器，会在之后的版本中加入。',
  'mcp.install': 'MCP 服务器：Python 版尚未提供',
  'system.hint.restNotRouted': 'Python 版还没有提供 REST API，会在之后的版本中加入。',
  'system.state.not_routed': 'Python 版尚未提供',
  'system.state.auth_mode.gate': '应用自己的用户（Python 版尚未提供）',
  'system.row.mcp_package': '已安装 MCP 支持',
  'apiDocs.status.not_routed': 'Python 版尚未提供',
  'apiDocs.disabledHint': 'Python 版还没有提供 REST API。以下是之后提供时的内容。',
  'apiDocs.notRoutedHint': 'Python 版还没有提供 REST API，会在之后的版本中加入。',
  'apiDocs.mcp.noSchemas': 'Python 版还没有 MCP 服务器，所以列出的工具不含参数。',
};

export default port;
