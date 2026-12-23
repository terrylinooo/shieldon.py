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
  'blocklist.keepBanNote': 'never_block kemudian disimpan di basis data dengan seluruh daftar yang berlaku, sehingga perubahan berikutnya di static_settings baru berlaku setelah “Gunakan nilai konfigurasi” di halaman Firewall edge.',
  'ranges.manualList': '{edge} memublikasikan daftarnya di alamat baru setiap minggu: perbarui dengan EdgeRanges.write(), atau ubah di bawah.',
  'components.how.config': 'static_settings menentukan urutan dan status aktifnya; yang Anda simpan di sini menimpanya per tahap, dan “Kembali ke konfigurasi” menghapusnya. Perubahan berlaku mulai permintaan berikutnya; urutan yang mengandung kesalahan ditolak.',
  'components.fromConfig': 'Urutan yang berlaku adalah urutan di static_settings sampai Anda menyimpan urutan di sini.',
  'components.resetConfirm': 'Hapus urutan dan status aktif yang disimpan di sini? static_settings kembali menentukannya mulai permintaan berikutnya.',
  'components.resetDone': 'Alur pemeriksaan kembali mengikuti static_settings, mulai permintaan berikutnya.',
  'probes.intro': 'Grup dan polanya disertakan dalam Shieldon; static_settings dapat menggantinya (probes.catalogue) atau menambahkannya (probes.extra). Nonaktifkan grup, serta tambahkan pola dan pengecualian Anda sendiri, di opsi di atas; grup yang ditambahkan pada rilis berikutnya dalam keadaan aktif. Route aplikasi Anda selalu mengalahkan pola, tetapi aplikasi satu halaman (SPA) atau route catch-all menjawab semua jalur: daftarkan jalur yang benar-benar dilayaninya sebagai pengecualian.',
  'help.edge.providers.google.credentials': 'Kunci JSON akun layanan yang hanya memiliki networksecurity.addressGroups.get, .update, dan networksecurity.operations.get. Jalur ke file kunci hanya dapat diatur di static_settings.',
};

export default port;
