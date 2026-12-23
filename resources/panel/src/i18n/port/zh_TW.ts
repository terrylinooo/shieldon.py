import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, for the keys
 * the contract README's "The frontend's own words" lists, where the PHP
 * package names its commands, its configuration and Laravel (PANEL.md,
 * "What differs from PHP").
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
  'ranges.manualList': '{edge} 每週把清單放到新的網址：請下載最新的清單，再把其中的範圍加到下方。',
  'components.how.config': '預設順序由傳給 build(stages=...) 的階段決定，這些階段預設開啟（static_settings 裡的 pipeline.enabled 與 pipeline.disabled 也能開啟或關閉階段）；在這裡儲存的內容會逐一蓋過它，按「回到設定檔」即可清除。變更從下一個請求開始生效；有錯誤的順序會被拒絕。',
  'components.fromConfig': '在這裡儲存順序之前，使用的是傳給 build(stages=...) 的順序。',
  'components.resetConfirm': '要清除在這裡儲存的順序與開關嗎？從下一個請求起恢復成傳給 build(stages=...) 的順序，開關則依照那份清單與 static_settings。',
  'components.resetDone': '檢查流程已回到傳給 build(stages=...) 的順序，從下一個請求起生效。',
  'probes.intro': '群組和其中的樣式隨 Shieldon 提供；static_settings 可以整份換掉（probes.catalogue），或另外加上（probes.extra）。要關閉群組、加上自己的樣式和例外，請在上面的選項設定；之後版本新增的群組預設開啟。網站自己的路由優先於樣式，但單頁應用程式或接住所有路徑的路由會回應每個路徑：它真正提供的路徑請列為例外。',
  'help.edge.providers.google.credentials': '服務帳戶的 JSON 金鑰，該帳戶只有 networksecurity.addressGroups.get、.update 與 networksecurity.operations.get 權限。金鑰檔的路徑只能在 static_settings 設定。',
  // The contract's 1.3.0 list (README, "The frontend's own words").
  'edgePage.intro': '把永久封鎖推送到 Cloudflare、AWS WAF、Google Cloud Armor 或 Azure WAF。在這裡儲存的值會從下一次同步起取代 static_settings 的值；按「使用設定檔的值」即可改回。',
  'edgePage.proxyNone': '無：由傳給中介層的 VisitorFactory 決定用戶端 IP。',
  'edgePage.proxyHint': '請在程式碼中設定（build(trusted_edge=...)，把它的 Setup.visitors() 傳給中介層），不在這裡修改：設錯會讓每位訪客都變成邊緣網路的位址。',
  'settings.intro': '變更從下一個請求開始生效。在這裡改的值會取代 static_settings 裡的值；按「使用設定檔的值」可以改回來。',
  'components.stored': '已在這裡儲存並蓋過程式碼預設值的：與 build(stages=...) 順序不同時的順序，以及標示「在這裡設定」的開關。其餘都依照設定檔。',
  'stage.rule_list.description': '套用「規則」頁與程式碼中 BanIp、AllowIp 建立的允許與封鎖，以及被要求驗證的訪客所受的暫時封鎖。被允許的位址會跳過之後所有元件；暫時封鎖的位址會被要求驗證，直到封鎖結束或通過 CAPTCHA。每個請求一次資料庫查詢。',
  'stage.honeypot.description': '封鎖請求誘餌網址的用戶端，不論用哪種 method。這些網址由 TrapGenerator 產生、TrapFile 寫入檔案，在前端建置時藏進網站的腳本裡。真人不會點到它們，只有從腳本裡撈網址的掃描器和機器人才會請求。請求會被拒絕，位址會被封鎖，預設一天。瀏覽器替別的網站發出的請求（例如別人網頁上的圖片）只會被拒絕、不會封鎖，除非你開啟這個選項；所以預設下沒人能靠嵌入誘餌網址讓你的訪客被封鎖。請放在 IP 允許清單、已儲存的規則和信任的爬蟲下面，它們放行的訪客就不會經過這裡；自稱爬蟲但無法驗證的用戶端最多封鎖 10 分鐘。誘餌檔案存在之前不做任何事。在記憶體中檢查。',
  'stage.header.description': '兩種情況會拒絕請求：static_settings 的 rules.header.deny 指定的標頭，值裡含有清單中的任一字串；或「必須有的標頭」中的標頭不存在、或值只有空白。標頭名稱和字串都不分大小寫；字串出現在值的任何位置就算符合，是一般文字，不是正規表示式。兩份清單預設都是空的，填寫之前不會拒絕任何請求。在記憶體中比對。',
  'stage.cookie.description': '一直沒有帶著瀏覽器腳本設定的 cookie 來請求頁面的用戶端，會被要求驗證。版面裡必須放 CookieFilter.script() 產生的腳本，否則每個訪客請求幾次後都會被要求驗證。',
  'stage.multi_session.description': '開啟的 session 超過上限的用戶端（例如丟掉 cookie 的機器人）會被要求驗證。必須把讀取 session id 的函式（session_id）傳給 Shieldon 的中介層；共用同一個位址的人會共用這個上限。',
  'help.edge.sync_on_change': '關閉時，只有排程的 shieldon edge-sync 會推送變更。',
  'system.storage.custom': '應用程式自行傳入、取代 Shieldon 預設的儲存：',
  'system.storage.hint.undefined': '設定裡沒有指定這個 store 或連線（database.driver、counters.driver），下方的健康檢查有更多說明。',
  'apiDocs.mcp.limit.never_block': '伺服器自己的位址（edge.never_block）；',
  'system.configCached': '設定（ShieldonConfig 與 SHIELDON_ 環境變數）在行程啟動時讀取，所以改了之後要重新啟動才會生效。',
  'system.routesCached': '後台的路由在行程啟動時設定，所以開關後台之後要重新啟動才會生效。',
  'mcp.status.not_routed': 'Python 版尚未提供',
  'mcp.disabledHint': 'Python 版還沒有 MCP 伺服器，會在之後的版本加入。',
  'mcp.notInstalledHint': 'Python 版還沒有 MCP 伺服器，會在之後的版本加入。',
  'mcp.notRoutedHint': 'Python 版還沒有 MCP 伺服器，會在之後的版本加入。',
  'mcp.install': 'MCP 伺服器：Python 版尚未提供',
  'system.hint.restNotRouted': 'Python 版還沒有提供 REST API，會在之後的版本加入。',
  'system.state.not_routed': 'Python 版尚未提供',
  'system.state.auth_mode.gate': '網站本身的使用者（Python 版尚未提供）',
  'system.row.mcp_package': '已安裝 MCP 支援',
  'apiDocs.status.not_routed': 'Python 版尚未提供',
  'apiDocs.disabledHint': 'Python 版還沒有提供 REST API。以下是之後提供時的內容。',
  'apiDocs.notRoutedHint': 'Python 版還沒有提供 REST API，會在之後的版本加入。',
  'apiDocs.mcp.noSchemas': 'Python 版還沒有 MCP 伺服器，所以列出的工具不含參數。',
};

export default port;
