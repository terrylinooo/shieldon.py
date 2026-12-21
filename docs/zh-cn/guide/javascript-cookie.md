# JavaScript Cookie

[全部文档](README.md)

`CookieFilter` 用于对不运行 JavaScript 的客户端发起质询。本页介绍如何启用该过滤器、设置 Cookie 的脚本、哪些请求会携带该 Cookie（AJAX、单页应用、其他主机、API 客户端）以及该过滤器无法阻止的情况。

## 启用方式 {#turning-it-on}

1. 将 `CookieFilter` 加入管道，放在频率过滤器之后：

   ```python
   from shieldon.inspection.filters.cookie_filter import CookieFilter

   cookie_filter = CookieFilter(counters, clock, limit=5, window=3600)

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           FrequencyFilter(counters, clock, per_second=5, per_minute=60),
           cookie_filter,
       ]
   )
   ```

2. 在防火墙保护的每个页面的 `<head>` 中输出它的脚本，放在你自己的脚本之前。`cookie_filter.script(nonce)` 会返回该脚本；如果传入 Content-Security-Policy nonce，脚本会带上该 nonce：

   ```python
   head = cookie_filter.script()  # or cookie_filter.script(csp_nonce)
   ```

   它是一段内联脚本，用于设置有效期为 30 天的 Cookie：

   ```html
   <script>document.cookie="ssjd=1; path=/; max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");</script>
   ```

   在模板中请以不转义的方式输出该字符串（Jinja 和 Django 中使用 `{{ cookie_script|safe }}`，Flask 中使用 `Markup(...)`）。

随后浏览器在向同一主机发送的每个请求（包括页面发起的 `fetch` 和 XHR 调用）中都会携带该 Cookie，因此这些请求都能通过。未携带该 Cookie 的请求会按客户端进行计数：由于首次访问时还没有 Cookie，因此在 `window` 秒（1 小时）内允许 `limit` 次（5 次）无 Cookie 请求通过；再有下一次请求就会触发质询，且客户端会像其他被质询的访客一样遭到封禁。

## AJAX 与 API {#ajax-and-apis}

关键在于客户端是否运行了脚本，而不在于请求是否为 AJAX：

| 请求 | 是否携带 Cookie？ |
|---|---|
| 来自已输出该脚本的页面的 `fetch` / XHR / htmx 请求 | 是，在同一主机下会携带。 |
| 同一主机下、HTML 并非由你的 Python 应用渲染的单页应用 | 仅当应用自行设置该 Cookie 时携带（见下文）。 |
| 位于另一主机上的前端（`app.example.com` 调用 `api.example.com`） | 否：该 Cookie 仅针对页面所在主机设置。 |
| curl、移动应用、Webhook、其他服务器、API 客户端 | 否。 |

未携带 Cookie 的客户端在超过 `limit` 次请求后会受到质询，而 API 客户端无法完成此类质询。因此请将面向这类客户端的路由排除在防火墙中间件之外：只包裹网站中提供页面的部分，并将 API 挂载在旁边（请参阅[挂载点](middleware.md#mount-points)）。所有阶段会作用于中间件处理的每个请求，因此无法仅针对部分路由关闭该过滤器。

## 非应用渲染的前端 {#a-front-end-not-rendered-by-your-app}

对于并非由你的 Python 应用渲染的前端，应在首次请求之前自行设置相同的 Cookie，名称和值使用你传给过滤器的 `name` 和 `value`：

```js
document.cookie = 'ssjd=1; path=/; max-age=2592000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
```

## 它无法阻止什么 {#what-it-does-not-stop}

由于该 Cookie 由 JavaScript 写入，因此不包含任何密钥，也无法设为 `HttpOnly`。手动设置该 Cookie 的机器人仍可通过检查：该过滤器只能筛选掉完全不运行脚本的客户端，而频率过滤器仍会对所有客户端进行计数。

## 另请参阅 {#see-also}

- [工作原理](how-it-works.md#filters)：其他过滤器。
- [验证码驱动](captcha.md)：被质询的客户端会看到什么。
