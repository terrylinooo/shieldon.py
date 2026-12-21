# Shieldon for Python 文档

本文档介绍如何安装、配置和运行 Shieldon for Python。Shieldon for Python 是一款适用于任意 Python Web 应用的 Web 应用防火墙，提供 ASGI 与 WSGI 中间件。建议先阅读[安装](installation.md)和[工作原理](how-it-works.md)，其余文档可按任意顺序阅读。项目首页请参阅 [README](../../../README.md)。

本包移植自 PHP 包 [Shieldon](https://github.com/terrylinooo/shieldon) 3.x Core，检测规则、默认值、存储的数据表和数据格式均与之相同。PHP 包中与 Laravel 相关的页面（管理面板、REST API、MCP 服务器、Artisan 命令）在 Python 中没有对应实现：在这里，你需要在代码中接入防火墙，并通过[操作](actions.md)和[运行时设置](configuration.md#run-time-settings)在运行时对其进行调整。

## 快速开始 {#getting-started}

| 文档 | 内容 |
|---|---|
| [安装](installation.md) | 环境要求、安装包、数据表、构建防火墙、CDN 或负载均衡器之后的客户端地址、定时清理、更新 Shieldon。 |
| [工作原理](how-it-works.md) | 术语、防御层级、检查管道、裁决、规则、过滤器与封禁。 |
| [配置](configuration.md) | 各阶段的选项、运行时设置，以及访客看到的页面。 |
| [中间件与框架](middleware.md) | ASGI 与 WSGI 中间件返回的响应，以及 Django、Flask、FastAPI、Starlette、Litestar、Quart、Falcon、Pyramid、Bottle、Sanic 和 aiohttp 的接入示例。 |

## 防护功能 {#protection}

| 文档 | 内容 |
|---|---|
| [规则组件](rule-components.md) | 阶段的排序与开关、顺序检查、基于数据构建的组件、试运行请求。 |
| [蜜罐](honeypot.md) | 隐藏在 JavaScript 中的诱饵 URL，请求它们的客户端会被封禁。 |
| [扫描器探测](scanner-probes.md) | 拒绝漏洞扫描器试探的路径，并封禁持续试探的客户端。 |
| [封禁面向其他站点的请求](cross-site-bans.md) | 为什么浏览器为其他站点发出的请求默认不会被封禁，以及启用封禁的开关。 |
| [JavaScript Cookie](javascript-cookie.md) | 对不运行 JavaScript 的客户端发起质询，同时保证 AJAX 和 API 客户端正常工作。 |
| [验证码驱动](captcha.md) | 图片验证码、工作量证明、滑块拼图、reCAPTCHA 与 Turnstile：各自能证明什么、代价如何。 |

## 运维部署 {#operations}

| 文档 | 内容 |
|---|---|
| [封禁、允许与清理](actions.md) | 在代码中封禁和允许地址，并清理已过期的记录。 |
| [存储](storage.md) | 基于 SQLite、MySQL、MariaDB 或 PostgreSQL 的 SQL 存储、计数器存储以及数据表。 |
| [告警通知](alerts.md) | 通过 Slack、Discord 和 Telegram 发送封禁告警，以及防洪泛保护。 |
| [边缘防火墙](edge-firewalls.md) | 将永久封禁推送至 Cloudflare、AWS WAF、Google Cloud Armor 或 Azure WAF，以及在边缘网络之后读取客户端地址。 |
| [使用 fail2ban 在服务器端封禁](fail2ban.md) | 在访客直接访问的单台服务器上丢弃已封禁地址的流量。 |
| [在多台服务器上运行](several-servers.md) | 各项状态存放在哪里，以及每台服务器必须共享哪些内容。 |
| [已知限制](known-limitations.md) | 需要了解的取舍。 |

## 扩展开发 {#extending}

| 文档 | 内容 |
|---|---|
| [扩展开发](extending.md) | 自定义阶段、验证码驱动、存储与设置。 |

## 贡献者须知 {#for-contributors}

[PORTING.md](../../../PORTING.md) 说明了本移植版如何遵循 PHP 源码，并列出了每一处刻意的差异。[CHANGELOG.md](../../../CHANGELOG.md) 列出了各版本的变更。
