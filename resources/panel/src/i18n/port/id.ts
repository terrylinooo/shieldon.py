import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, for the keys
 * the contract README's "The frontend's own words" lists, where the PHP
 * package names its commands, its configuration and Laravel (PANEL.md,
 * "What differs from PHP").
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
  'ranges.manualList': '{edge} memublikasikan daftarnya di alamat baru setiap minggu: unduh yang terbaru lalu tambahkan rentangnya di bawah.',
  'components.how.config': 'Tahap yang diberikan ke build(stages=...) menentukan urutan bawaan dan berjalan dalam keadaan aktif (pipeline.enabled dan pipeline.disabled di static_settings dapat mengaktifkan atau menonaktifkan tahap); yang Anda simpan di sini menimpanya per tahap, dan “Kembali ke konfigurasi” menghapusnya. Perubahan berlaku mulai permintaan berikutnya; urutan yang mengandung kesalahan ditolak.',
  'components.fromConfig': 'Urutan yang berlaku adalah urutan yang diberikan ke build(stages=...) sampai Anda menyimpan urutan di sini.',
  'components.resetConfirm': 'Hapus urutan dan status aktif yang disimpan di sini? Mulai permintaan berikutnya, urutan yang diberikan ke build(stages=...) berlaku lagi, dan status aktif mengikuti daftar itu serta static_settings.',
  'components.resetDone': 'Alur pemeriksaan kembali mengikuti urutan yang diberikan ke build(stages=...), mulai permintaan berikutnya.',
  'probes.intro': 'Grup dan polanya disertakan dalam Shieldon; static_settings dapat menggantinya (probes.catalogue) atau menambahkannya (probes.extra). Nonaktifkan grup, serta tambahkan pola dan pengecualian Anda sendiri, di opsi di atas; grup yang ditambahkan pada rilis berikutnya dalam keadaan aktif. Route aplikasi Anda selalu mengalahkan pola, tetapi aplikasi satu halaman (SPA) atau route catch-all menjawab semua jalur: daftarkan jalur yang benar-benar dilayaninya sebagai pengecualian.',
  'help.edge.providers.google.credentials': 'Kunci JSON akun layanan yang hanya memiliki networksecurity.addressGroups.get, .update, dan networksecurity.operations.get. Jalur ke file kunci hanya dapat diatur di static_settings.',
  // The contract's 1.3.0 list (README, "The frontend's own words").
  'edgePage.intro': 'Kirim blokir permanen ke Cloudflare, AWS WAF, Google Cloud Armor, atau Azure WAF. Nilai yang disimpan di sini menggantikan nilai di static_settings mulai sinkronisasi berikutnya; “Gunakan nilai konfigurasi” mengembalikan nilai tersebut.',
  'edgePage.proxyNone': 'Tidak ada: VisitorFactory yang diberikan ke middleware yang menentukan IP klien.',
  'edgePage.proxyHint': 'Diatur di kode (build(trusted_edge=...), yang Setup.visitors()-nya diberikan ke middleware), bukan di sini: nilai yang salah akan membuat setiap pengunjung tercatat dengan alamat edge.',
  'settings.intro': 'Perubahan berlaku mulai permintaan berikutnya. Nilai yang diubah di sini menggantikan nilai di static_settings; “Gunakan nilai konfigurasi” mengembalikan nilai tersebut.',
  'components.stored': 'Disimpan di sini, menimpa bawaan dari kode: urutan, jika berbeda dari yang diberikan ke build(stages=...), dan status aktif yang bertanda “Diatur di sini”. Selebihnya mengikuti konfigurasi.',
  'stage.rule_list.description': 'Menerapkan izin dan blokir dari halaman Aturan serta BanIp dan AllowIp di kode, serta blokir sementara bagi pengunjung yang diminta verifikasi. Alamat yang diizinkan melewati semua komponen berikutnya; alamat yang diblokir sementara diminta verifikasi sampai blokirnya berakhir atau lolos CAPTCHA. Satu kueri basis data per permintaan.',
  'stage.honeypot.description': 'Memblokir klien yang meminta salah satu URL umpan yang disembunyikan build front-end Anda di dalam skripnya (dibuat dengan TrapGenerator dan ditulis dengan TrapFile), apa pun metodenya. Manusia tidak pernah membuka URL tersebut: hanya pemindai dan bot yang mengambil URL dari skrip yang memintanya. Permintaan ditolak dan alamatnya diblokir, secara default selama satu hari. Permintaan browser yang dibuat untuk situs lain, seperti gambar di halaman milik orang lain, ditolak tetapi tidak diblokir kecuali Anda mengaktifkan opsi itu, sehingga secara default tidak ada yang bisa membuat pengunjung Anda diblokir dengan menyematkan jebakan. Letakkan di bawah daftar izin IP, aturan tersimpan, dan crawler tepercaya, yang membuat pengunjungnya melewati tahap ini; klien yang mengaku sebagai crawler tetapi tidak dapat diverifikasi diblokir paling lama 10 menit. Tidak melakukan apa pun sampai file jebakan tersedia. Diperiksa di memori.',
  'stage.header.description': 'Menolak permintaan dalam dua kasus: header yang disebut di rules.header.deny (static_settings) mengandung salah satu string-nya, atau header dalam daftar Header wajib tidak ada atau kosong. Nama header dan string dibandingkan tanpa membedakan huruf besar dan kecil, dan string cocok di bagian mana pun dari nilai, sebagai teks biasa, bukan ekspresi reguler. Kedua daftar kosong secara default, jadi tahap ini tidak menolak apa pun sampai Anda mengisi salah satunya. Diperiksa di memori.',
  'stage.cookie.description': 'Meminta verifikasi dari klien yang terus meminta halaman tanpa cookie yang dipasang skrip di browser. Memerlukan CookieFilter.script() di layout Anda; jika tidak, setiap pengunjung akan diminta verifikasi setelah beberapa permintaan.',
  'stage.multi_session.description': 'Meminta verifikasi dari klien yang membuka sesi melebihi batas, seperti yang dilakukan bot yang membuang cookie-nya. Memerlukan fungsi session_id yang membaca ID sesi, diberikan ke middleware Shieldon; orang-orang di balik satu alamat bersama berbagi batas yang sama.',
  'help.edge.sync_on_change': 'Jika tidak, hanya shieldon edge-sync terjadwal yang mengirim perubahan.',
  'system.storage.custom': 'Penyimpanan milik aplikasi, diberikan sebagai pengganti milik Shieldon:',
  'system.storage.hint.undefined': 'Store atau koneksi tidak diatur di konfigurasi (database.driver, counters.driver); pemeriksaan kondisi di bawah memberikan keterangan lebih lanjut.',
  'apiDocs.mcp.limit.never_block': 'alamat milik server sendiri (edge.never_block);',
  'system.configCached': 'Konfigurasi (ShieldonConfig dan variabel SHIELDON_-nya) dibaca saat proses dimulai, sehingga perubahan baru berlaku setelah proses dimulai ulang.',
  'system.routesCached': 'Route panel ditetapkan saat proses dimulai, sehingga mengaktifkan atau menonaktifkan panel baru berlaku setelah proses dimulai ulang.',
  'mcp.status.not_routed': 'Belum tersedia di versi Python',
  'mcp.disabledHint': 'Versi Python belum memiliki server MCP: fitur ini hadir di rilis berikutnya.',
  'mcp.notInstalledHint': 'Versi Python belum memiliki server MCP: fitur ini hadir di rilis berikutnya.',
  'mcp.notRoutedHint': 'Versi Python belum memiliki server MCP: fitur ini hadir di rilis berikutnya.',
  'mcp.install': 'Server MCP: belum tersedia di versi Python',
  'system.hint.restNotRouted': 'Versi Python belum menyediakan REST API: fitur ini hadir di rilis berikutnya.',
  'system.state.not_routed': 'Belum tersedia di versi Python',
  'system.state.auth_mode.gate': 'Pengguna aplikasi (belum tersedia di versi Python)',
  'system.row.mcp_package': 'Dukungan MCP terpasang',
  'apiDocs.status.not_routed': 'Belum tersedia di versi Python',
  'apiDocs.disabledHint': 'Versi Python belum menyediakan REST API. Inilah yang akan disediakannya nanti.',
  'apiDocs.notRoutedHint': 'Versi Python belum menyediakan REST API: fitur ini hadir di rilis berikutnya.',
  'apiDocs.mcp.noSchemas': 'Versi Python belum memiliki server MCP, jadi alat-alatnya ditampilkan tanpa parameter.',
};

export default port;
