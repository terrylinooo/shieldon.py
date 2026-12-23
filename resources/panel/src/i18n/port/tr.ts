import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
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
  'ranges.manualList': '{edge} listesini her hafta yeni bir adreste yayımlıyor: EdgeRanges.write() komutuyla yenileyin ya da aşağıdan düzenleyin.',
  'components.how.config': 'Sırayı ve açma/kapama durumlarını static_settings belirler; burada kaydettikleriniz aşama aşama bunların yerine geçer, “Yapılandırmaya dön” ise kaydedilenleri unutur. Değişiklikler bir sonraki istekten itibaren geçerli olur; hata içeren bir sıra reddedilir.',
  'components.fromConfig': 'Burada bir sıra kaydedene kadar static_settings içindeki sıra geçerlidir.',
  'components.resetConfirm': 'Burada kaydedilen sıra ve açma/kapama durumları unutulsun mu? Bir sonraki istekten itibaren bunları yeniden static_settings belirler.',
  'components.resetDone': 'Denetim hattı, bir sonraki istekten itibaren yeniden static_settings dosyasına uyar.',
  'probes.intro': 'Gruplar ve kalıpları Shieldon ile birlikte gelir; static_settings bunların yerine geçebilir (probes.catalogue) veya bunlara ekleme yapabilir (probes.extra). Yukarıdaki seçeneklerden grupları kapatın, kendi kalıplarınızı ve istisnalarınızı ekleyin; sonraki bir sürümle gelen yeni bir grup açık olur. Uygulamanızdaki bir rota her zaman kalıptan önce gelir; ancak tek sayfalı bir uygulama veya her şeyi yakalayan bir rota her yola yanıt verir: gerçekten sunduğu yolları istisna olarak ekleyin.',
  'help.edge.providers.google.credentials': 'Yalnızca networksecurity.addressGroups.get, .update ve networksecurity.operations.get izinlerine sahip bir hizmet hesabının JSON anahtarı. Anahtar dosyasının yolu yalnızca static_settings içinde ayarlanabilir.',
};

export default port;
