import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, for the keys
 * the contract README's "The frontend's own words" lists, where the PHP
 * package names its commands, its configuration and Laravel (PANEL.md,
 * "What differs from PHP").
 */
const port: Partial<Messages> = {
  'edge.unreadable': 'Eşitleme durumu okunamıyor. "shieldon migrate" komutunu çalıştırın.',
  'secret.hintConfig': 'Kodda verilen ayarlardan (static_settings) gelir, burada saklanmaz. Buraya girilen bir değer şifrelenerek saklanır ve bir daha gösterilmez.',
  'logo.configured': 'panel.logo_url içinde ayarlandı',
  'system.intro': 'Bu kurulumun nasıl yapılandırıldığı ve sağlıklı olup olmadığı; yapılandırmayı açmadan veya komut çalıştırmadan. Salt okunur: Bu sayfadaki hiçbir şey bir ayarı değiştirmez.',
  'system.healthIntro': 'Sağlık denetimleri; bu sayfa her yüklendiğinde, ağ çağrısı yapılmadan çalışır.',
  'system.healthNetworkIntro': 'Ağ kullanan sağlık denetimleri: Her uç güvenlik duvarından listesi istendi.',
  'system.envVar': 'Ortam:',
  'system.storageIntro': 'Kısa ömürlü sayaçlar sayaç deposunda (counters.driver); kurallar, güvenlik duvarı günlüğü ve ayarlar veritabanında (database.driver) tutulur. Sayaçları sıfırlamak hiçbir yasağı kaldırmaz.',
  'system.storage.settings.what': 'Ayarlar sayfasında, kodda verilen ayarların (static_settings) üzerine yapılan değişiklikler.',
  'system.storage.status.per_request': 'Yalnızca bu süreç',
  'system.storage.hint.per_request': 'Bu sürecin belleğinde tutulur ({driver}): Süreç bitince kaybolur ve her worker süreci kendi kopyasını tutar. Tek sunucuda database.driver değerini sqlite, birden çok sunucuda mysql veya pgsql yapın.',
  'system.row.php': 'Python',
  'system.row.laravel': 'Sunucu arayüzü',
  'system.row.app_key': 'Panelin gizli anahtarı',
  'blocklist.keepBanNote': 'Bundan sonra never_block, geçerli listenin tamamıyla birlikte veritabanında tutulur. Bu yüzden static_settings dosyasında sonradan yapılan bir değişiklik, ancak Uç güvenlik duvarları sayfasında “Yapılandırma değerini kullan” seçildikten sonra uygulanır.',
  'ranges.manualList': '{edge} listesini her hafta yeni bir adreste yayımlıyor: en güncelini indirip aralıklarını aşağıya ekleyin.',
  'components.how.config': 'Varsayılan sırayı build(stages=...) çağrısına verilen aşamalar belirler ve bu aşamalar açık olarak çalışır (static_settings içindeki pipeline.enabled ve pipeline.disabled aşamaları açıp kapatabilir); burada kaydettikleriniz aşama aşama bunun yerine geçer, “Yapılandırmaya dön” ise kaydedilenleri unutur. Değişiklikler bir sonraki istekten itibaren geçerli olur; hata içeren bir sıra reddedilir.',
  'components.fromConfig': 'Burada bir sıra kaydedene kadar build(stages=...) çağrısına verilen sıra geçerlidir.',
  'components.resetConfirm': 'Burada kaydedilen sıra ve açma/kapama durumları unutulsun mu? Bir sonraki istekten itibaren build(stages=...) çağrısına verilen sıra yeniden geçerli olur; açma/kapama durumları o listeden ve static_settings içinden gelir.',
  'components.resetDone': 'Denetim hattı, bir sonraki istekten itibaren yeniden build(stages=...) çağrısına verilen sıraya uyar.',
  'probes.intro': 'Gruplar ve kalıpları Shieldon ile birlikte gelir; static_settings bunların yerine geçebilir (probes.catalogue) veya bunlara ekleme yapabilir (probes.extra). Yukarıdaki seçeneklerden grupları kapatın, kendi kalıplarınızı ve istisnalarınızı ekleyin; sonraki bir sürümle gelen yeni bir grup açık olur. Uygulamanızdaki bir rota her zaman kalıptan önce gelir; ancak tek sayfalı bir uygulama veya her şeyi yakalayan bir rota her yola yanıt verir: gerçekten sunduğu yolları istisna olarak ekleyin.',
  'help.edge.providers.google.credentials': 'Yalnızca networksecurity.addressGroups.get, .update ve networksecurity.operations.get izinlerine sahip bir hizmet hesabının JSON anahtarı. Anahtar dosyasının yolu yalnızca static_settings içinde ayarlanabilir.',
  // The contract's 1.3.0 list (README, "The frontend's own words").
  'edgePage.intro': 'Kalıcı engelleri Cloudflare, AWS WAF, Google Cloud Armor veya Azure WAF\'a gönderin. Burada kaydedilen bir değer, sonraki eşitlemeden itibaren static_settings içindeki değerin yerine geçer; “Yapılandırma değerini kullan” eski değeri geri getirir.',
  'edgePage.proxyNone': 'Yok: istemci IP\'sini ara katmana verilen VisitorFactory belirler.',
  'edgePage.proxyHint': 'Burada değil, kodda ayarlanır (build(trusted_edge=...); onun Setup.visitors() sonucu ara katmana verilir): yanlış bir değer, her ziyaretçiye uç ağın adresini verir.',
  'settings.intro': 'Değişiklikler bir sonraki istekten itibaren geçerli olur. Burada değiştirilen bir değer, static_settings içindeki değerin yerine geçer; “Yapılandırma değerini kullan” eski değeri geri getirir.',
  'components.stored': 'Koddaki varsayılanların yerine burada kaydedilenler: build(stages=...) sırasından farklıysa sıra ve “Burada ayarlandı” olarak işaretlenen açma/kapama durumları. Geri kalan her şey yapılandırmaya uyar.',
  'stage.rule_list.description': 'Kurallar sayfasından ve koddaki BanIp ile AllowIp\'den gelen izin ve engelleri, ayrıca doğrulamaya yönlendirilen ziyaretçilerin geçici engellerini uygular. İzin verilen bir adres sonraki tüm bileşenleri atlar; geçici olarak engellenen bir adres, engel bitene veya CAPTCHA\'yı geçene kadar doğrulamaya yönlendirilir. İstek başına tek veritabanı sorgusu.',
  'stage.honeypot.description': 'Ön yüz derlemenizin betiklerine gizlediği tuzak URL\'lerden birini (TrapGenerator ile oluşturulur, TrapFile ile dosyaya yazılır) isteyen istemciyi, yöntem ne olursa olsun engeller. Hiçbir insan bu adresleri izlemez: onları yalnızca betiklerden URL toplayan tarayıcı araçları ve botlar ister. İstek reddedilir ve adres engellenir (varsayılan olarak bir gün). Başka bir site için yapılan tarayıcı isteği (örneğin başka birinin sayfasındaki bir görsel) reddedilir, ancak bu seçeneği açmadığınız sürece engellenmez; böylece varsayılan olarak kimse bir tuzak yerleştirerek ziyaretçilerinizi engelletemez. Ziyaretçilerinin bu aşamayı atlamasını sağlayan IP izin listesinin, kayıtlı kuralların ve güvenilir botların altında tutun; bot olduğunu iddia eden ama doğrulanamayan bir istemci en fazla 10 dakika engellenir. Tuzak dosyası oluşturulana kadar hiçbir şey yapmaz. Bellekte kontrol edilir.',
  'stage.header.description': 'Bir isteği iki durumda reddeder: rules.header.deny (static_settings) içinde adı geçen bir başlık, o başlık için verilen dizelerden birini içeriyorsa ya da Zorunlu başlıklar listesindeki bir başlık eksik veya boşsa. Başlık adları ve dizeler büyük/küçük harf farkı gözetilmeden karşılaştırılır; dize, değerin herhangi bir yerinde düz metin olarak eşleşir, düzenli ifade olarak değil. İki liste de varsayılan olarak boştur; bu yüzden biri doldurulana kadar hiçbir isteği reddetmez. Bellekte kontrol edilir.',
  'stage.cookie.description': 'Bir betiğin tarayıcıda ayarladığı çerez olmadan sayfa istemeye devam eden istemcileri doğrulamaya yönlendirir. Düzeninizde CookieFilter.script() bulunmalıdır; aksi halde her ziyaretçi birkaç istekten sonra doğrulamaya yönlendirilir.',
  'stage.multi_session.description': 'Çerezlerini atan botlar gibi, izin verilenden fazla oturum açan bir istemciyi doğrulamaya yönlendirir. Shieldon ara katmanına oturum kimliğini okuyan bir session_id işlevi verilmesi gerekir; ortak bir adresin arkasındaki kişiler sınırı paylaşır.',
  'help.edge.sync_on_change': 'Aksi halde değişiklikleri yalnızca zamanlanmış shieldon edge-sync gönderir.',
  'system.storage.custom': 'Shieldon\'unki yerine verilen, uygulamanın kendi deposu:',
  'system.storage.hint.undefined': 'Depo veya bağlantı yapılandırmada (database.driver, counters.driver) ayarlı değil; aşağıdaki sağlık kontrolleri daha fazla bilgi verir.',
  'apiDocs.mcp.limit.never_block': 'sunucunun kendi adresleri (edge.never_block);',
  'system.configCached': 'Yapılandırma (ShieldonConfig ve SHIELDON_ değişkenleri) süreç başlarken okunur; bu yüzden bir değişiklik ancak yeniden başlatmadan sonra geçerli olur.',
  'system.routesCached': 'Panelin rotaları süreç başlarken belirlenir; bu yüzden paneli açıp kapatmak ancak yeniden başlatmadan sonra geçerli olur.',
  'mcp.status.not_routed': 'Python sürümünde henüz yok',
  'mcp.disabledHint': 'Python sürümünde henüz MCP sunucusu yok: sonraki bir sürümde gelecek.',
  'mcp.notInstalledHint': 'Python sürümünde henüz MCP sunucusu yok: sonraki bir sürümde gelecek.',
  'mcp.notRoutedHint': 'Python sürümünde henüz MCP sunucusu yok: sonraki bir sürümde gelecek.',
  'mcp.install': 'MCP sunucusu: Python sürümünde henüz yok',
  'system.hint.restNotRouted': 'Python sürümü REST API\'yi henüz sunmuyor: sonraki bir sürümde gelecek.',
  'system.state.not_routed': 'Python sürümünde henüz yok',
  'system.state.auth_mode.gate': 'Uygulamanın kullanıcıları (Python sürümünde henüz yok)',
  'system.row.mcp_package': 'MCP desteği kurulu',
  'apiDocs.status.not_routed': 'Python sürümünde henüz yok',
  'apiDocs.disabledHint': 'Python sürümü REST API\'yi henüz sunmuyor. Sunmaya başladığında sunacakları aşağıdadır.',
  'apiDocs.notRoutedHint': 'Python sürümü REST API\'yi henüz sunmuyor: sonraki bir sürümde gelecek.',
  'apiDocs.mcp.noSchemas': 'Python sürümünde henüz MCP sunucusu yok; bu yüzden araçlar parametreleri olmadan listelenir.',
};

export default port;
