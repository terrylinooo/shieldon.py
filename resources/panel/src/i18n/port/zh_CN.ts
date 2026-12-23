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
};

export default port;
