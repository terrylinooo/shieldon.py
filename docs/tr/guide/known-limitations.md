# Bilinen sınırlamalar

[Tüm dokümantasyon](README.md)

Shieldon for Python'ın yapmadığı ya da ona güvenmeden önce bilmeniz
gereken bir ödünleşimle yaptığı şeyler.

- **Yasaklamalar adres başına, sayımlar ağ başınadır.** Geçici
  yasaklamalar ve yükseltme IP adresi başına yapılırken filtreler IPv6
  istemcilerini `/64` başına (`ipv6_prefix`) sayar. `/64` bloğu içinde
  adres değiştiren bir istemci, sayım ortak olduğu için filtreleri hemen
  yeniden tetikler, ancak her yeni adres kendi yasaklamasını alır.
  Yasaklamaları ağa göre anahtarlamak, o ağı paylaşan herkesi de
  yasaklardı; bir `/64` bloğuna kalıcı yasaklama ise varsayılan olamayacak
  kadar kaba bir önlemdir.
- **Güvenlik duvarı kapalı (fail-closed) davranır.** Veritabanı çalışmıyorsa
  ara yazılımdan geçen istekler denetlenmeden geçmek yerine başarısız olur
  (bkz. [Kurulum](installation.md#create-the-tables)).
- **Çekirdek eşzamanlıdır (synchronous).** Depolar ve DNS sorguları
  engelleyicidir (blocking). ASGI ara yazılımı güvenlik duvarını bir
  çalışan iş parçacığında (`asyncio.to_thread`) çalıştırır; böylece olay
  döngüsü hiçbir zaman beklemez, ancak her istek incelenirken varsayılan
  yürütücüden (executor) bir iş parçacığını meşgul eder.
- **DNS sorguları bir çalışanı bekletir.** Güvenilir tarayıcı ve rDNS
  kuralları, çözümleyici yanıt verene kadar bir iş parçacığını bekletir.
  Güvenilir tarayıcılar sorgularını sınırlı tutar; çözümleyicinin zaman
  aşımını kısa tutun (örneğin `/etc/resolv.conf` içinde
  `options timeout:1 attempts:1` veya yerel bir önbellekli çözümleyici)
  ve `RdnsRule` kuralına bir `CachedResolver` verin.
- **MySQL upsert işlemi `VALUES(column)` kullanır**; bu, MySQL 8.0.20'den
  beri kullanımdan kaldırılmış (deprecated) olsa da hâlâ desteklenir,
  böylece MariaDB ve MySQL 5.7 çalışmaya devam eder.
- **Yönetim paneli, REST API veya MCP sunucusu yoktur.** Bunlar PHP
  paketinin Laravel entegrasyonuna aittir. Python sürümü, kendi yönetim
  sayfanız için bunların dayandığı eylemleri, sorguları ve denetimleri
  (`BanIp`, `UpdateSettings`, `ArrangePipeline`, `OrderJudge`,
  `PipelineTrial`, `Dashboard`) sunar.
- **Doğrulama formunda hız sınırı yoktur.** Ara yazılım, PHP paketinin
  rotasının yaptığı gibi `/shieldon/challenge` önüne bir kısıtlama
  ekleyemez; bunu proxy'nize koyun (bkz.
  [CAPTCHA sürücüleri](captcha.md#the-challenge-form)).
- **Bileşenler** sorgu dizesini (query string) veya gövdeyi okuyamaz (bir
  `Visitor` ikisini de tutmaz).
- **Shieldon sunucunun kendi güvenlik duvarını hiçbir zaman değiştirmez.**
  Web uygulamanız root olarak çalışmamalıdır, bu yüzden nftables ve
  iptables tasarım gereği olduğu gibi bırakılır. Yasaklanmış istemcileri
  Python çalışmadan önce düşürmek için [uç güvenlik duvarlarını](edge-firewalls.md)
  ya da doğrudan erişilen tek bir sunucuda [fail2ban](fail2ban.md)
  kullanın.

## Ayrıca bakınız {#see-also}

- [PORTING.md](../../../PORTING.md): PHP paketinden bilinçli olarak yapılan
  her farklılık.
- [CHANGELOG.md](../../../CHANGELOG.md).
