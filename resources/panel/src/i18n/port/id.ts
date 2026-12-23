import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
 */
const port: Partial<Messages> = {
  'edge.unreadable': 'Status sinkronisasi tidak dapat dibaca. Jalankan "shieldon migrate".',
  'secret.hintConfig': 'Berasal dari pengaturan yang diberikan di kode (static_settings), tidak disimpan di sini. Nilai yang dimasukkan di sini disimpan terenkripsi dan tidak pernah ditampilkan lagi.',
  'logo.configured': 'Diatur di panel.logo_url',
  'system.intro': 'Bagaimana instalasi ini diatur dan apakah berjalan sehat, tanpa membuka konfigurasi atau menjalankan perintah. Hanya baca: tidak ada di halaman ini yang mengubah pengaturan.',
  'system.healthIntro': 'Pemeriksaan kesehatan, dijalankan setiap kali halaman ini dimuat, tanpa panggilan jaringan.',
  'system.healthNetworkIntro': 'Pemeriksaan kesehatan dengan jaringan: setiap firewall edge diminta daftarnya.',
  'system.envVar': 'Lingkungan:',
  'system.storageIntro': 'Penghitung berumur pendek disimpan di penyimpanan penghitung (counters.driver); aturan, log firewall, dan pengaturan di basis data (database.driver). Mengatur ulang penghitung tidak mencabut blokir apa pun.',
  'system.storage.settings.what': 'Apa saja yang diubah di halaman Pengaturan, menimpa pengaturan yang diberikan di kode (static_settings).',
  'system.storage.status.per_request': 'Hanya proses ini',
  'system.storage.hint.per_request': 'Disimpan di memori proses ini ({driver}): hilang saat proses berakhir, dan setiap proses worker menyimpan miliknya sendiri. Atur database.driver ke sqlite untuk satu server, atau ke mysql atau pgsql untuk beberapa server.',
  'system.row.php': 'Python',
  'system.row.laravel': 'Antarmuka server',
  'system.row.app_key': 'Kunci rahasia panel',
};

export default port;
