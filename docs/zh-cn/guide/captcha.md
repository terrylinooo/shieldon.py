# 验证码驱动

[全部文档](README.md)

被质询的访客会看到一个包含验证码的页面。完成验证后即可解除临时封禁并重置过滤器计数，使下一次请求正常通过。本页对比各个驱动、说明自托管驱动如何处理令牌，并详细介绍工作量证明与滑块拼图：各自能证明什么、无法阻止什么以及相应的开销。

## 选择驱动 {#choosing-a-driver}

将被质询访客需要完成的驱动传给 `Guard`，同时传入用于校验答案的 `ResolveChallenge`：

| 驱动 | 访客需要执行的操作 | 第三方服务 |
|---|---|---|
| `ImageCaptcha` | 输入图片中的字符。 | 无。 |
| `ProofOfWorkCaptcha` | 无需操作：浏览器短暂计算后自动提交表单。 | 无。 |
| `SliderCaptcha` | 将拼图块拖动到图片的缺口中（或使用方向键）。 | 无。 |
| `ReCaptcha`、`ReCaptchaV3` | 勾选 Google 复选框，或无需操作（v3 在后台评分）。 | Google。 |
| `Turnstile` | 通常无需操作；由 Cloudflare 判定。 | Cloudflare。 |

```python
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.captcha.proof_of_work_captcha import ProofOfWorkCaptcha
from shieldon.captcha.re_captcha import ReCaptcha
from shieldon.captcha.re_captcha_v3 import ReCaptchaV3
from shieldon.captcha.slider_captcha import SliderCaptcha
from shieldon.captcha.turnstile import Turnstile
from shieldon.captcha.urllib_form_poster import UrllibFormPoster
from shieldon.http_client.urllib_client import UrllibClient

secret = config.CAPTCHA_SECRET  # at least 16 bytes: secrets.token_urlsafe(32)

captcha = ImageCaptcha(secret, counters, clock)
captcha = ProofOfWorkCaptcha(secret, counters, clock, max_number=250_000)
captcha = SliderCaptcha(secret, counters, clock, cache_directory="/var/cache/myapp/shieldon")

# reCAPTCHA and Turnstile verify the answer with the provider, here within 5 seconds.
poster = UrllibFormPoster(UrllibClient(timeout=5))
captcha = ReCaptcha(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY)
captcha = ReCaptchaV3(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY, min_score=0.5)
captcha = Turnstile(poster, config.TURNSTILE_SITE_KEY, config.TURNSTILE_SECRET_KEY)

guard = Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))
```

- 图片验证码和滑块驱动使用标准库中的一个小型 PNG 编码器绘制图片，无需安装任何东西。
- 使用 `ReCaptchaV3` 时，得分低于 `min_score`（0.5）的访客没有备选验证可用，在封禁过期前会一直看到“验证失败”，因此对于用户必须能访问的页面，不要单独依赖它。
- Content-Security-Policy 必须允许加载第三方提供商的脚本；请在 `Guard(form_options=...)` 返回的 `FormOptions` 中传入你的 nonce（请参阅[配置](configuration.md#the-pages-visitors-see)）。
- 如需添加自定义驱动，请参阅[扩展开发](extending.md#your-own-captcha)。

## 质询表单 {#the-challenge-form}

中间件的表单会提交至 `/shieldon/challenge`（位于应用挂载点之下；可通过 `Guard(challenge_path=...)` 修改），并在 `return` 字段中携带要返回的页面，验证通过后重定向回该页面。与 PHP 版扩展包的质询路由一样，中间件会直接响应该 POST 请求而不对其进行检查，因此提交答案绝不会计入该访客的计数（无论是过滤器还是封禁升级），也绝不会被记录为一次被拦截的访问。它不需要 Session 或 CSRF 令牌：它只对发起请求的 IP 生效，并且只在验证码验证通过之后才会生效。

每次提交答案都会让服务器执行一次校验；自托管驱动的令牌仅限使用一次，滑块的失败次数限制（见下文）会在客户端答错几次后对其进行限制。PHP 版扩展包将其质询路由限流为每分钟 10 次提交；中间件无法做到这一点，因此如果要限制客户端提交答案的总频率，请在代理中为发往质询路径的 POST 请求设置限流（例如 nginx 的 `limit_req`）。

## 自托管令牌 {#self-hosted-tokens}

三种自托管驱动都不依赖 Session：表单中携带一个绑定访客 IP 的令牌，仅限使用一次，并在计数器存储中核销。该令牌使用你传给驱动的 `secret` 签名，该密钥至少 16 字节，仅保存在服务器上。在多台服务器上运行时，每台服务器都需要相同的密钥和相同的计数器存储；请参阅[在多台服务器上运行](several-servers.md)。

## 工作量证明 {#proof-of-work}

工作量证明（`ProofOfWorkCaptcha`）的设计思路借鉴了 [ALTCHA](https://altcha.org/)：页面会发布一个随机盐值与秘密数字的 SHA-256 哈希，浏览器中的脚本不断尝试数字直到找到该秘密数字，然后提交表单；服务器只需一次哈希计算即可校验答案。脚本直接内联在页面中，HTTP 页面同样可用；没有外部文件、Cookie 或追踪。

- 它证明的是客户端能够运行 JavaScript，而消耗 CPU 本身并非目的。用原生代码编写同样搜索逻辑的自动化脚本求解每个令牌只需几毫秒，而验证通过后会解除质询并重置过滤器计数，因此这类客户端只能靠针对答案提交的限流来约束，封禁升级机制也无法拦截它。若要拦截爬虫抓取，请使用 `ImageCaptcha`、`Turnstile` 或 `ReCaptcha`。
- `max_number` 用于设定难度，即浏览器最多尝试的数字个数（1,000 到 10,000,000）。默认值 250,000 在最坏情况下：桌面端 Chrome 约 0.3 秒，中端手机约 1 到 1.5 秒，老旧低端手机约 3 秒；平均耗时约为上述值的一半。将 `max_number` 翻倍，所有耗时也随之翻倍。
- 如果启用了 Content-Security-Policy，请在 `FormOptions` 中传入其 nonce，否则脚本会被拦截。图片验证码无需脚本。
- 尝试失败一次后，页面会等待访客手动点击按钮，而不会自动提交表单。

## 滑块拼图 {#slider-puzzle}

滑块拼图（`SliderCaptcha`）遵循 [rc-slider-captcha](https://github.com/caijf/rc-slider-captcha) 的交互方式：从图片中切出一个拼图形状的缺口，访客通过鼠标、手指或手写笔将拼图块拖入缺口，或者使用方向键移动并按 Enter 或点击按钮提交。松手后会锁定滑块，并在片刻后发送表单；在服务器完成校验之前，界面不会显示任何类似“通过”的提示。

### 它无法阻止什么 {#what-it-does-not-stop}

相比图片验证码，它的优势仅在于触屏设备上的可用性，仅此而已：

- **盲猜。** 从不查看图片、随机在可移动范围内提交任意 x 坐标的脚本，其尝试的通过概率为 (2 x tolerance + 1) / positions：在默认配置下约为 5%。驱动会拒绝超过 6% 的配置（`MAX_BLIND_RATE`）。每次通过都会解除质询并重置计数。
- **识别缺口。** 缺口在图片中是肉眼可见的。每次渲染都会改变缺口的明暗程度，这能使固定倍数比对失效；但模板匹配、边缘检测或视觉模型依然能够找到它。缺口右侧可能会切出一个颜色更淡、形状不同的干扰缺口：这能让人去观察形状，但对机器毫无作用。
- **伪造拖动轨迹。** 拖动校验（持续时间至少 `min_duration` 毫秒，默认 300；指针轨迹不能是匀速的笔直直线）是由访客的浏览器完成的，而且键盘操作根本没有指针轨迹，因此机器人完全可以发送能够通过校验的任意数据。这些校验只能提高编写脚本的成本，仅此而已。

### 失败次数限制 {#the-miss-limit}

真正限制脚本的是**失败次数限制**：当客户端（按过滤器的统计口径，即单个 IPv4 地址或长度为 `ipv6_prefix` 位的 IPv6 网段）答错 `max_misses` 次（3 次）后，需要等待最多 `miss_window` 秒（600 秒），表单上会提示需要等待几分钟。每次提交在到达时、校验前就会消耗一次机会，因此同时提交的答案也会计入其中。只有携带真实有效令牌的提交才会计数，因此没人能锁定别人的地址。如需抵御爬虫，请使用 `Turnstile` 或 `ReCaptcha`。

失败次数限制的代价是：**同一地址背后的所有人都会被视为同一个客户端。** 处于运营商 NAT、同一办公室或同一校园网 /64 网段下的访客共用一个地址；只要其中一人答错三次，该地址下所有被质询的访客都需要等待最多十分钟。可调节的选项包括：调高 `max_misses`、缩短 `miss_window`（60 到 86,400）、设置 `max_misses=0` 以关闭此限制，或者在大量访客共用地址的站点上选用其他驱动。

### 校验答案 {#checking-an-answer}

只有 x 坐标是保密的，且它绝不会离开服务器：令牌中携带它的 HMAC，服务器会校验提交的 x 以及其前后 `tolerance`（4，范围 1 到 10）像素范围内的位置。无论对错，每个令牌仅限提交一次答案。

### 尺寸、图片与开销 {#size-pictures-and-cost}

图片尺寸为 `width` × `height`（320 × 160；范围为宽 200 到 640、高 100 到 400 像素），拼图块大小为 `piece_size`（50；范围 30 到 80）。每次调用 `form()` 都会用纯 Python 绘制两张 PNG 图片，并作为 `data:` URI 内联：底图（256 色）和拼图块。

`backgrounds` 可指定你自己的 PNG 图片（最大 1,200 万像素；大约两倍于拼图尺寸就足够了），图片会被裁剪以适配。首次使用大图时会对其进行解码；随后会在进程内保存一份缩放到两倍拼图尺寸的副本，如果设置了 `cache_directory`，还会在磁盘上保存一份仅所有者可读的副本，这样新的 Worker 就无需再次解码。目录不存在时会自动创建，且必须对站点运行用户可写。

### 样式与无障碍访问 {#styles-and-accessibility}

- 图片会随页面等比例缩小。其样式来自 `styles()`（该驱动实现了 `HasStyles`），中间件会将其放入质询页面的 `<head>` 中；如果使用你自己的页面，需要将其放入页面的 `<style>` 中。与工作量证明相同，启用 CSP 时需要传入 nonce。
- 滑块手柄带有 `role="slider"` 及其当前值，获得焦点时会朗读键盘操作说明，且每次通过键盘移动都会启用表单的按钮。无法看到图片的访客无法完成拼图验证：请在你的质询页面上提供联系方式，或选用其他驱动。

## 另请参阅 {#see-also}

- [工作原理](how-it-works.md#bans)：验证码解除的临时封禁。
- [中间件与框架](middleware.md#what-the-middleware-answers)：质询页面。
- [扩展开发](extending.md#your-own-captcha)：自定义驱动。
