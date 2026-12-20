# Verifikasi Integrasi Aktual — write-04 dan import-06

Tanggal: 19 Desember 2026. **Status: seluruh langkah rencana yang disetujui
berhasil; write-04 dan import-06 selesai dengan pengecualian production.**

## Persetujuan dan batas eksekusi

Pengguna awalnya melarang SIPP/production, lalu memilih ID 489. Setelah metadata
target dikonfirmasi sebagai SIPP dan konflik batasan dijelaskan, pengguna
menyatakan “tidak ada sandbox, gunakan prod”. Persetujuan write terpisah baru
diterima setelah rencana lengkap dan preview aktual ditampilkan:

> Setuju, jalankan sesuai rencana pada production ID 489

Target: **project ID 489 (SIPP/production)**. Rencana, identitas target, payload,
fixture, source_key, batas request serta kondisi akhir tercatat pada
[rencana integrasi](10-integration-test-plan.md). Ini bukan pengujian sandbox
dan bukan izin umum melakukan perubahan production berikutnya.

Rencana membatasi 3 issue sintetis baru, maksimal 3 POST + 5 PUT, tanpa
perubahan issue existing, label/milestone, assignment atau due date.
Kemungkinan notifikasi/webhook dan penyimpanan tiga issue sebagai jejak uji
dicantumkan sebelum persetujuan. Tidak ada commit, push, release, deployment,
penghapusan issue atau perubahan repository code GitLab.

## Preflight dan bukti lokal

- **150 test mock terkait lulus** sebelum write: test_write_tools,
  test_checklist_import dan test_acceptance. Ini subset dari 442 test yang
  lulus pada verifikasi final sebelumnya, bukan penambahan 150 test unik.
- Fixture [integration-checklist.md](../tests/fixtures/integration-checklist.md)
  diparse lokal sebelum preview: dua task dengan ID eksplisit unik, dua
  kategori, rincian dan tautan dipertahankan.
- Preview aktual melalui konfigurasi global Codex/MCP stdio: dua create,
  1 opened/1 closed, complete=true, nol konflik dan nol action label baru.
- Source key tetap: `mcp-acceptance-a984780a6549`.
- Digest isi yang diimpor:
  `d907ac5ccdd4618f60215cf701fd3f82dee1cd202543be504dd34628c0ffd336`.
- Baseline seluruh halaman issue sebelum write: kosong. Identitas project,
  baseline, sumber, digest dan action preview diperiksa ulang sebelum dispatch.

Harness lokal memakai file jurnal eksklusif berizin 0600 dan mencatat dispatch
sebelum setiap tool write. Eksekusi ulang otomatis diblokir bila jurnal sudah
ada. Update hanya menerima IID issue uji run ini. Target/payload dibatasi ke
persetujuan dan budget; journal/summary tidak memuat credential atau URL.
Ini pengaman pengujian, bukan fitur atau database tambahan pada produk.

## Hasil aktual melalui MCP

| Pengujian | Bukti aktual | Status |
| --- | --- | --- |
| Create issue manual | Issue **#1**, opened, outcome created dan verified=true; GET tambahan cocok. | Lulus |
| Update judul/deskripsi | #1 menjadi judul/deskripsi persis rencana; field editable lain tetap sama. | Lulus |
| Close | #1 closed; title/description dan metadata tetap. | Lulus |
| Reopen | #1 opened; title/description dan metadata tetap. | Lulus |
| Preview impor | Dua create, satu opened/satu closed, tanpa konflik/action metadata. | Lulus |
| Import | Issue **#2 opened** dan **#3 closed**, kedua item created dan complete=true. | Lulus |
| Marker round-trip | Source/item marker unik pada raw description, body/title/state cocok dengan preview. | Lulus |
| Preview reimport identik | Dua skip dengan IID #2/#3 yang sama, nol create/konflik. | Lulus |
| Eksekusi reimport | Dua skipped, complete=true; snapshot seluruh issue sebelum/sesudah sama. | Lulus |
| Konflik identitas read-only | Judul input satu item diubah, task-id/source tetap: satu conflict EXISTING_ITEM_CHANGED dan satu skip; plan konflik tidak dieksekusi. | Lulus |
| Progres sumber impor | total=2, opened=1, closed=1, progress_percent=50.0, complete=true. | Lulus |
| Progres kategori | API: 1 opened, 0%; Dokumentasi: 1 closed, 100%; tidak dijumlah sebagai total tambahan. | Lulus |
| Close final manual | #1 closed, hanya state berubah dan hasil GET cocok. | Lulus |
| Rekonsiliasi akhir | Tepat #1/#2/#3, tidak ada issue tambahan; semua field/status terverifikasi. | Lulus |

Terdapat **7 pemanggilan tool write** yang selesai: create manual, empat update
manual, import awal dan reimport. Budget yang dicadangkan untuk jalur server
adalah 3 POST + maksimal 5 PUT, sesuai rencana; tidak ada retry write. Reimport
tidak membuat issue atau mengubah snapshot. Tidak ada error partial/unknown
selama eksekusi. Jumlah request HTTP tidak diukur dengan packet capture;
batas diperiksa berdasarkan pemanggilan tool dan jalur server yang digunakan.

Setiap write manual mengembalikan verified=true, tanpa unverified_fields atau
unexpected_changes, lalu diperiksa lagi melalui get_issue. Setelah impor,
setiap issue dibaca tersendiri, marker diperiksa, dan hasil dibandingkan dengan
kandidat preview. Tidak ada label, assignee, milestone atau due date pada
ketiga issue uji. Baseline tidak memiliki issue existing untuk dimodifikasi;
hasil akhir berisi tepat tiga IID uji.

## Postflight dari proses MCP baru

Proses MCP pertama ditutup setelah eksekusi. Proses baru kemudian memverifikasi
secara read-only:

- GET #1/#2/#3: state tetap closed/opened/closed dan snapshot cocok.
- get_progress pada source_key yang sama: 2 task, 1 closed, 50%, complete=true.
- Preview fixture identik: **2 skip, 0 create, 0 conflict**, IID tetap #2/#3.
- Seluruh snapshot sebelum/sesudah postflight sama; **0 write tambahan**.

Ini membuktikan deteksi reimport memakai metadata yang tersimpan di GitLab
setelah proses berganti, bukan bergantung pada plan/memori proses lama.
Tidak membuktikan jaminan exactly-once untuk impor bersamaan lintas proses.

## Kondisi akhir yang sengaja dipertahankan

| Issue IID pada project 489 | State akhir | Fungsi |
| --- | --- | --- |
| #1 | closed | Create/update/close/reopen manual. |
| #2 | opened | Item acceptance-open, kategori API. |
| #3 | closed | Item acceptance-closed, kategori Dokumentasi. |

Progres project: **3 task, 1 opened, 2 closed, 66,7%, complete=true**.
Progres scope impor: **2 task, 1 opened, 1 closed, 50%, complete=true**.
Ketiga issue tetap tersimpan sesuai persetujuan; tidak ada cleanup atau
penutupan tambahan. File checklist pengguna berisi 74 task tidak diimpor.

## Pembaruan acceptance dan batas bukti

Write-04 ditutup berdasarkan create/update/close/reopen yang diverifikasi;
import-06 berdasarkan mocks/parser, preview, marker round-trip, impor/reimport,
konflik read-only, dan progres aktual. Keterangan sandbox pada checklist
disesuaikan untuk **pengecualian production yang disetujui**, tidak ditandai
seolah pengujian berlangsung pada sandbox. Kebijakan default pengujian
integrasi write tetap sandbox; pengecualian berlaku hanya untuk run ini.

Yang tetap hanya dibuktikan dengan mock: perubahan label/milestone/assignee/
due date berisi, banyak halaman issue, timeout, rate limit, partial/unknown
write dan kegagalan akses. Tidak ada fault injection pada production.
Pemeliharaan metadata kosong selama update aktual telah diverifikasi.

Tidak ada perubahan source produk, schema tool, dependency atau ruang lingkup
MVP. Artefak kode runtime tetap sama dengan yang lulus 442 test sebelumnya.
Ringkasan/jurnal lokal disimpan berizin 0600 untuk run ini; bukti penting
disalin pada laporan ini agar tidak bergantung pada umur file sementara.
