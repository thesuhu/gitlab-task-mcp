# Checklist Pengembangan — gitlab-task-mcp

Acuan: [AGENTS.md](../AGENTS.md), [Requirements](01-requirements.md), dan [Architecture](02-architecture.md), revisi 0.2.  
Diperbarui: 19 Desember 2026.

Kerjakan tahapan secara berurutan, satu tahap sesuai persetujuan pengguna. Tandai selesai hanya setelah kriteria pekerjaan dan verifikasi terkait terpenuhi. Jika terkendala akses, catat kendala dan jangan menandai selesai. ID komentar Markdown dipertahankan agar item dapat diimpor ke GitLab tanpa kehilangan identitas saat teks diperbarui.

## 0. Perencanaan

- [x] Menyiapkan AGENTS.md yang berfokus pada MCP Server profesional. <!-- task-id: plan-01 -->
- [x] Menyiapkan requirement MVP dan daftar 13 tools produksi. <!-- task-id: plan-02 -->
- [x] Menyiapkan rancangan arsitektur, tech stack, dan integrasi GitLab REST API. <!-- task-id: plan-03 -->

## 1. Bootstrap dan MCP Connectivity

- [x] Verifikasi Python 3.12+, uv, dan versi stabil official MCP Python SDK yang kompatibel. <!-- task-id: setup-01 -->
- [x] Inisialisasi paket Python minimal dengan pyproject.toml, .python-version, dependency yang diperlukan, uv.lock, dan entry point gitlab-task-mcp. <!-- task-id: setup-02 -->
- [x] Siapkan .gitignore, .env.example, validasi konfigurasi GitLab/environment (HTTPS default, HTTP dengan opt-in yang disetujui), dan logging aman melalui stderr. <!-- task-id: setup-03 -->
- [x] Implementasikan MCP Server stdio dan check_connection menggunakan GitLab GET /user; verifikasi timeout, TLS, dan redaksi credential. <!-- task-id: setup-04 -->
- [x] Konfigurasikan MCP Server global pada Codex menggunakan path absolut; verifikasi tool discovery dan check_connection tanpa custom tool demonstrasi. Catat versi aktual GitLab dan hasil akses. <!-- task-id: setup-05 -->

Kriteria selesai: server produksi dapat dijalankan oleh Codex; check_connection mengembalikan hasil nyata tanpa membocorkan token. Tidak ada perubahan data GitLab.

Catatan verifikasi: setup-01–04 diuji dengan Python 3.14.6, uv 0.14.0 dan MCP
2.4.0. Setelah persetujuan pengguna untuk HTTP, 83 test lulus termasuk opt-in
HTTP serta subprocess stdio modern/legacy. Konfigurasi global Codex memuat `.env`
melalui path absolut; discovery dan pemanggilan `check_connection` melalui runtime
Codex berhasil dijalankan. Setelah port diperbarui pengguna dan path project
dihapus dari `.env` dengan persetujuan eksplisit, `check_connection` melalui MCP
stdio berhasil ke GitLab aktual: `authenticated=true`, `isError=false`, dengan
identitas akun terbatas yang valid. `GET /version` menghasilkan HTTP 200 dan
GitLab 19.2.0. Setup-05 dan kriteria penerimaan Tahap 1 selesai. Verifikasi memakai
runtime Codex bawaan extension; interaksi/restart melalui UI VS Code tidak diuji.
Bukti: [laporan bootstrap](04-bootstrap-verification.md).

## 2. GitLab Read-Only

- [x] Implementasikan GitLab API Client bersama untuk request HTTPS, pagination, timeout, error mapping, dan retry terbatas pada operasi read. <!-- task-id: read-01 -->
- [x] Implementasikan list_projects dan get_project, termasuk resolve ID numerik/path lengkap ke project kanonik. <!-- task-id: read-02 -->
- [x] Implementasikan list_issues dan get_issue dengan filter/pagination serta pemisahan project ID dan issue IID. <!-- task-id: read-03 -->
- [x] Implementasikan list_labels, list_milestones, dan list_project_members; keluarkan metadata yang diperlukan sesuai izin. <!-- task-id: read-04 -->
- [x] Uji tools read-only dengan mock dan minimal dua project yang diizinkan; pastikan hasil tidak tertukar dan akses ditolak ditangani dengan aman. <!-- task-id: read-05 -->

Kriteria selesai: seluruh tools read-only dapat digunakan untuk project yang berbeda, tanpa mutasi GitLab.

Catatan verifikasi: 201 test lulus. Discovery dan seluruh tujuh tool Tahap 2
dipanggil melalui MCP stdio pada konfigurasi global Codex untuk dua project
aktual; resolve ID/path dan urutan A → B → A tidak tertukar. Pagination project,
filter issue, label, milestone, dan anggota berhasil dibaca. Kedua project belum
memiliki issue/milestone: `get_issue` aktual memverifikasi `NOT_FOUND`, sedangkan
detail issue sukses dan metadata nonkosong terkait diuji dengan mock. HTTP
menggunakan opt-in yang telah disetujui sebelumnya; tidak ada operasi tulis.
Bukti dan batasan: [laporan read-only](05-readonly-verification.md).

## 3. GitLab Write

- [x] Implementasikan create_issue dengan validasi project, input, metadata, existing label, dan persetujuan eksplisit. <!-- task-id: write-01 -->
- [x] Implementasikan update_issue dengan whitelist field, perubahan status opened/closed, dan preservasi field yang tidak diminta diubah. <!-- task-id: write-02 -->
- [x] Uji penolakan tanpa konfirmasi, kegagalan request, timeout write, verifikasi hasil aktual, dan pencegahan retry write tanpa rekonsiliasi. <!-- task-id: write-03 -->
- [x] Dengan persetujuan terpisah, verifikasi create/update/close/reopen pada target uji yang disetujui; pastikan target benar dan issue lain tidak berubah. <!-- task-id: write-04 -->

Kriteria selesai: operasi tulis yang disetujui berhasil diverifikasi; sandbox
adalah default. Pengguna menyetujui pengecualian production khusus run pada
laporan integrasi aktual di bawah. Tidak ada close_issue/reopen_issue terpisah.

Catatan verifikasi awal Tahap 3: 307 test lulus, termasuk mock POST/PUT, preservasi field,
timeout/rekonsiliasi, hasil partial/unknown, dan tidak adanya retry write.
Write-01–03 selesai berdasarkan implementasi dan mock; write-04 tetap terbuka
sampai rencana uji disetujui dan write sandbox benar-benar diverifikasi. Pengguna
secara eksplisit menunda pengujian tulis setelah meninjau rencana; tidak ada
POST/PUT GitLab aktual. Discovery sepuluh tool dan penolakan confirmed=false
telah diverifikasi melalui runtime Codex. Preflight target pilihan pengguna
dilakukan secara read-only. Bukti dan rencana:
[laporan write](06-write-verification.md).

Pembaruan integrasi: pengguna mengganti batasan sandbox dan menyetujui secara
eksplisit uji terbatas pada SIPP/production ID 489. Issue #1 berhasil dibuat,
judul/deskripsi diupdate, closed, reopened, lalu closed final. Semua hasil
verified dan GET tambahan cocok; field lain tetap. Write-04 selesai dengan
pengecualian production, bukan klaim sandbox. Bukti:
[laporan integrasi aktual](11-actual-integration-verification.md).

## 4. Checklist Import

- [x] Implementasikan Markdown parser untuk heading, subheading, checkbox, catatan dan tautan; abaikan fenced code dan list non-checklist. <!-- task-id: import-01 -->
- [x] Implementasikan pemetaan kategori/status, identitas source_key dan item, ID eksplisit/fallback deterministik, dan marker metadata pada issue. <!-- task-id: import-02 -->
- [x] Implementasikan preview_checklist_import dengan pembacaan seluruh issue yang relevan, deteksi existing/duplikat/konflik, validasi label/milestone, serta plan sementara yang mengikat target tanpa write. <!-- task-id: import-03 -->
- [x] Implementasikan import_checklist dengan konfirmasi, validasi ulang plan, eksekusi serial item yang disetujui, label baru hanya jika disetujui, dan closed state sesuai sumber. <!-- task-id: import-04 -->
- [x] Implementasikan hasil per item dan rekonsiliasi partial/unknown outcome; tangani plan expiry, marker ganda, perubahan independen, dan reimport tanpa duplikasi yang diketahui. <!-- task-id: import-05 -->
- [x] Uji parser, preview tanpa write, marker round-trip, reimport, konflik identitas, dan partial failure melalui fixture/mocks serta integrasi aktual dengan persetujuan. <!-- task-id: import-06 -->

Kriteria selesai: impor yang disetujui mempertahankan status checklist; reimport identik tidak menduplikasi issue yang telah dikenali dan konflik tidak ditimpa otomatis.

Catatan verifikasi akhir Tahap 4 awal: 363 test lulus, termasuk fixture sintetis dan impor/reimport
dengan mock. File pengguna `02-checklist-pengembangan.md` diparse dan dipreview
melalui MCP stdio pada GitLab aktual: 74 task (30 opened, 44 closed), 74 kandidat
create, tanpa konflik dan tanpa pembuatan label. Import tanpa konfirmasi ditolak.
Tidak ada write GitLab. Import-01–05 selesai; import-06 tetap terbuka karena
round-trip marker serta impor/reimport sandbox aktual belum disetujui/dilakukan.
Bukti Tahap 4: [laporan impor](07-import-verification.md).

Pembaruan integrasi: fixture sintetis diimpor setelah persetujuan production
yang eksplisit. Issue #2 opened dan #3 closed; marker/rincian cocok. Reimport
dua skip tanpa issue tambahan; preview perubahan judul dengan task-id yang sama menghasilkan
konflik dan tidak dieksekusi. Progres source_key 2 task, 1 closed, 50%, lengkap.
Proses MCP baru tetap menghasilkan dua skip. Import-06 selesai berdasarkan
mock serta integrasi positif dan konflik read-only aktual; timeout/partial
failure tetap diuji melalui mock, tidak diinjeksi pada production. File pengguna
74 task belum diimpor. Bukti: [laporan integrasi aktual](11-actual-integration-verification.md).

## 5. Progress Monitoring

- [x] Implementasikan get_progress dengan scope project, label, milestone, dan/atau sumber impor; hitung total, opened, closed, progress_percent, serta complete. <!-- task-id: progress-01 -->
- [x] Uji agregasi seluruh halaman, deduplikasi issue, grouping yang overlap, total kosong, dan data parsial; pastikan 34 dari 58 menghasilkan 58,6%. <!-- task-id: progress-02 -->
- [x] Verifikasi ringkasan progres terhadap issue aktual pada project sandbox. <!-- task-id: progress-03 -->

Kriteria selesai: persentase sesuai ruang lingkup issue, dan N/A ditampilkan saat total nol atau data tidak lengkap.

Catatan verifikasi: 422 test lulus; 59 test baru mencakup progres, termasuk
34/58 = 58,6%, >100 issue, seluruh halaman, deduplikasi, filter AND, kategori
overlap, input invalid, dan hasil parsial. MCP stdio melalui konfigurasi global
Codex menemukan 13 tool. Sembilan variasi scope pada sandbox ID 489 cocok dengan
pembacaan `list_issues` independen: total/opened/closed 0, complete=true,
progress_percent=null. Baseline sebelum/sesudah sama; tidak ada write GitLab.
Sandbox belum memiliki issue atau milestone; progres nonkosong, kategori
nonkosong, pagination banyak halaman dan milestone existing baru terverifikasi
dengan mock. Ini tidak membuktikan impor Tahap 4 sudah dijalankan. Write-04 dan
import-06 tetap terbuka. Pada akhir verifikasi Tahap 5, Tahap 6 belum dikerjakan.
Bukti: [laporan progres](08-progress-verification.md).

## 6. Packaging dan Final Verification

- [x] Jalankan seluruh unit test, mock/integration test yang relevan, dan review keamanan/error handling; perbaiki masalah dalam ruang lingkup MVP. <!-- task-id: release-01 -->
- [x] Verifikasi instalasi dengan uv.lock dan penggunaan konfigurasi global Codex dari beberapa workspace, termasuk ketersediaan seluruh 13 tools produksi. <!-- task-id: release-02 -->
- [x] Lengkapi README.md: persyaratan, instalasi, konfigurasi secret, konfigurasi Codex, daftar tools, contoh penggunaan nyata, batasan, dan troubleshooting. <!-- task-id: release-03 -->
- [x] Lakukan acceptance review terhadap FR-01–FR-13 dan NFR-01–NFR-08. Catat bukti verifikasi dan batasan yang masih berlaku; sinkronkan dokumentasi dengan implementasi. <!-- task-id: release-04 -->

Kriteria selesai: paket siap digunakan sesuai requirement yang disetujui; tidak melakukan commit, push, release, deployment, atau perubahan GitLab di luar sandbox tanpa persetujuan eksplisit.

Catatan pada akhir Tahap 6: review/packaging release-01–04 selesai, sedangkan
write-04/import-06 saat itu masih terbuka. Ada 442 test unik
yang lulus pada environment pengembangan dan masing-masing instalasi bersih
wheel/sdist dengan dependency dari uv.lock. Workflow 13 tool berhasil pada mock
melalui MCP modern/legacy dan subprocess stdio. Dua workspace global Codex
menemukan/memanggil 13 tool, read dua project tidak tertukar, preview berhasil,
dan tiga write guard menolak tanpa konfirmasi. Tidak ada write GitLab.

Review memperbaiki total pagination tidak konsisten, pelestarian rincian
Unicode, serta pemeriksaan credential pada key dictionary; satu import tidak
terpakai dihapus. Sdist menyertakan lockfile, konfigurasi contoh, dokumentasi
dan test sintetis; arsip dipastikan tanpa secret/cache/tooling lokal.
Siap untuk read-only/preview pada konfigurasi yang diuji. Detail issue sukses,
progres/milestone nonkosong, write, dan impor/reimport aktual masih terbatas
sesuai [matriks acceptance final](09-final-verification.md). Menandai review
selesai tidak menandai acceptance yang tertunda sebagai lulus.

Pembaruan setelah persetujuan integrasi: write-04/import-06 kini selesai dengan
pengecualian production ID 489. Sebanyak 150 test terkait lulus sebelum write
(subset dari 442 test), diikuti hasil aktual pada #1/#2/#3 sesuai rencana.
Tidak ada perubahan source produk atau dependency. Total akhir 3 issue
(1 opened, 2 closed); progres project 66,7%, progres sumber impor 50%.
Status dan batas acceptance diperbarui pada laporan final; skenario yang hanya
diuji dengan mock tetap dibedakan dari hasil aktual.

## Catatan Pelaksanaan

- Implementasi dan kriteria penerimaan Tahap 1 selesai: setup-01–05 terverifikasi,
  termasuk autentikasi GitLab aktual melalui MCP stdio pada konfigurasi global Codex.
- Implementasi dan verifikasi Tahap 2 selesai: read-01–05 terverifikasi dengan
  mock serta dua project aktual. Batas pengujian data kosong dicatat pada laporan.
- Implementasi Tahap 3 dan mock write-01–03 selesai; write-04 ditunda sesuai
  keputusan awal pengguna, kemudian diselesaikan setelah persetujuan integrasi
  production yang terpisah.
- Atas permintaan pengguna, implementasi Tahap 4 dan mock import-01–05 selesai;
  preview file pengguna terverifikasi read-only. Import-06 masih menunggu
  pengujian aktual pada akhir Tahap 4. Import-06 dan write-04 kini selesai melalui
  run production terbatas yang disetujui secara eksplisit.
- Atas permintaan pengguna, Tahap 5 progress-01–03 terverifikasi dengan mock dan
  perbandingan read-only pada sandbox kosong. Batas verifikasi aktual dicatat
  pada laporan progres.
- Tahap 6 review/packaging selesai sesuai ruang lingkup tanpa write aktual.
  Setelah uji integrasi lanjutan disetujui, tiga issue sintetis dibuat/diverifikasi.
  Tidak ada commit, push, publish, deployment atau perubahan issue existing.
- Progres perencanaan dapat dipisahkan dari progres implementasi (tahap 1–6).
- Gunakan data sintetis dan mock untuk test otomatis. Integrasi aktual menggunakan akses yang diizinkan dan tidak mengungkapkan token/data internal.
