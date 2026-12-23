import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
 */
const port: Partial<Messages> = {
  'edge.unreadable': '無法讀取同步狀態。請執行「shieldon migrate」。',
  'secret.hintConfig': '來自在程式碼中傳入的設定（static_settings），沒有存在這裡。在這裡輸入的新值會加密儲存，之後不會再顯示。',
  'logo.configured': '在 panel.logo_url 中設定',
  'system.intro': '這套網站怎麼設定、運作是否正常，不用打開設定檔或執行指令就看得到。這一頁只能看：不會改動任何設定。',
  'system.healthIntro': '健康檢查，每次開這一頁都會跑，不會連外部網路。',
  'system.healthNetworkIntro': '連網的健康檢查：已向每個邊緣防火牆讀取它的清單。',
  'system.envVar': '環境變數：',
  'system.storageIntro': '短期的計數器存在計數器儲存區（counters.driver）；規則、防火牆紀錄和設定存在資料庫（database.driver）。讓計數器歸零不會解除任何封鎖。',
  'system.storage.settings.what': '在「設定」頁改過的值，優先於在程式碼中傳入的設定（static_settings）。',
  'system.storage.status.per_request': '只在這個行程',
  'system.storage.hint.per_request': '存在這個行程的記憶體裡（{driver}）：行程結束就消失，而且每個 worker 行程各存各的。單台主機請把 database.driver 設成 sqlite，多台請設成 mysql 或 pgsql。',
  'system.row.php': 'Python',
  'system.row.laravel': '伺服器介面',
  'system.row.app_key': '後台密鑰',
};

export default port;
