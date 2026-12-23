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
};

export default port;
