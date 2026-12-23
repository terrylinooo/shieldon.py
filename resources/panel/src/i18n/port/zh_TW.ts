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
  'blocklist.keepBanNote': '之後 never_block 會把目前生效的整份清單存進資料庫，所以日後改 static_settings 要到邊緣防火牆頁按「使用設定檔的值」才會生效。',
  'ranges.manualList': '{edge} 每週把清單放到新的網址：請用 EdgeRanges.write() 更新，或在下方編輯。',
  'components.how.config': 'static_settings 決定順序與開關；在這裡儲存的內容會逐一蓋過它，按「回到設定檔」即可清除。變更從下一個請求開始生效；有錯誤的順序會被拒絕。',
  'components.fromConfig': '在這裡儲存順序之前，使用的是 static_settings 的順序。',
  'components.resetConfirm': '要清除在這裡儲存的順序與開關嗎？從下一個請求起改由 static_settings 決定。',
  'components.resetDone': '檢查流程已回到 static_settings 的設定，從下一個請求起生效。',
  'probes.intro': '群組和其中的樣式隨 Shieldon 提供；static_settings 可以整份換掉（probes.catalogue），或另外加上（probes.extra）。要關閉群組、加上自己的樣式和例外，請在上面的選項設定；之後版本新增的群組預設開啟。網站自己的路由優先於樣式，但單頁應用程式或接住所有路徑的路由會回應每個路徑：它真正提供的路徑請列為例外。',
  'help.edge.providers.google.credentials': '服務帳戶的 JSON 金鑰，該帳戶只有 networksecurity.addressGroups.get、.update 與 networksecurity.operations.get 權限。金鑰檔的路徑只能在 static_settings 設定。',
};

export default port;
