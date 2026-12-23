import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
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
  'ranges.manualList': '{edge} 每周把列表放到新的网址：请用 EdgeRanges.write() 更新，或在下方编辑。',
  'components.how.config': 'static_settings 决定顺序和开关；在这里保存的内容会逐一覆盖它，点“回到配置文件”即可清除。更改从下一个请求开始生效；有错误的顺序会被拒绝。',
  'components.fromConfig': '在这里保存顺序之前，使用的是 static_settings 中的顺序。',
  'components.resetConfirm': '要清除在这里保存的顺序和开关吗？从下一个请求起改由 static_settings 决定。',
  'components.resetDone': '检查流程已回到 static_settings 的设置，从下一个请求起生效。',
  'probes.intro': '分组和其中的模式随 Shieldon 提供；static_settings 可以整份替换（probes.catalogue），或另外添加（probes.extra）。要关闭分组、添加自己的模式和例外，请在上面的选项中设置；之后版本新增的分组默认开启。网站自己的路由优先于模式，但单页应用或接住所有路径的路由会响应每个路径：它真正提供的路径请列为例外。',
  'help.edge.providers.google.credentials': '服务账号的 JSON 密钥，该账号只有 networksecurity.addressGroups.get、.update 和 networksecurity.operations.get 权限。密钥文件的路径只能在 static_settings 中设置。',
};

export default port;
