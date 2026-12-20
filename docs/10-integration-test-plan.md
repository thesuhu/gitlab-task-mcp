# Rencana Integrasi Aktual — write-04 dan import-06

Tanggal: 19 Desember 2026. **Status: preflight/preview read-only selesai;
rencana disetujui pengguna dan eksekusi aktual berhasil.**

Hasil dan kondisi akhir ada pada
[laporan integrasi aktual](11-actual-integration-verification.md): issue #1
closed, #2 opened, #3 closed; reimport dua skip, progres sumber 50%.
Dokumen ini tetap menyimpan rencana yang telah disetujui, bukan izin mengulang
run atau membuat issue tambahan.

Persetujuan eksplisit diterima: “Setuju, jalankan sesuai rencana pada production
ID 489”. Pertanyaan persetujuan mencantumkan SIPP/production, maksimal 3 issue,
3 POST + 5 PUT, kondisi akhir dan kemungkinan notifikasi/webhook. Persetujuan
berlaku hanya untuk tindakan pada dokumen ini.

## Target dan pengecualian lingkungan

Target yang dipilih pengguna: **project ID 489**, path
`subdit-ppsi/seksi-dtpma/gaji/ws-sipp-new`.

Project ini adalah **SIPP/production, bukan sandbox**. Permintaan awal melarang
SIPP/production. Setelah identitas target dijelaskan, pengguna menyatakan:
“tidak ada sandbox, gunakan prod”. Rencana ini meminta persetujuan tulis
terpisah yang secara eksplisit mencakup pengecualian tersebut. Pemilihan target
dan arahan memakai production belum dianggap persetujuan mengeksekusi write.
Tidak ada target lain atau repository code yang disentuh.

AGENTS.md mensyaratkan “Operasi tulis memerlukan persetujuan pengguna.”
Pengujian sandbox pada write-04/import-06 tidak akan dilaporkan seolah dijalankan
pada sandbox; jika rencana ini disetujui, bukti akan menyebut pengecualian uji
production yang disetujui pengguna. Checklist tetap terbuka sampai verifikasi
aktual selesai; hasil yang belum diuji tidak ditandai lulus.

## Preflight yang telah diverifikasi

- MCP stdio melalui konfigurasi global Codex: 13 tool tersedia, autentikasi
  berhasil, identitas target sesuai ID/path di atas.
- Seluruh halaman issue dibaca: **0 issue**, baseline sebelum/sesudah sama.
- Run/source_key tetap: `mcp-acceptance-a984780a6549`; belum ada issue sumber ini.
- Fixture [integration-checklist.md](../tests/fixtures/integration-checklist.md)
  diparse secara lokal dahulu: 2 task dengan ID eksplisit unik, 1 opened,
  1 closed, 2 heading path, rincian dan tautan dipertahankan.
- Preview aktual melalui MCP: complete=true, **2 create**, 0 konflik,
  0 action label baru, tanpa milestone. Tidak ada write GitLab.
- Digest teks Markdown yang dipreview:
  `d907ac5ccdd4618f60215cf701fd3f82dee1cd202543be504dd34628c0ffd336`.

## Batas perubahan untuk persetujuan

**Maksimal 3 issue baru dan 8 request write HTTP: 3 POST issue + 5 PUT issue.**
Tidak ada create label/milestone, assignment/PIC, due date, penghapusan issue,
perubahan issue yang sudah ada, commit, push atau perubahan repository code.

Semua payload dan target pada rencana harus sama saat eksekusi. IID baru hanya
diambil dari hasil yang terverifikasi; update dibatasi ke issue uji yang
dibuat dalam run ini. State diubah hanya melalui update_issue yang tersedia.
Write tidak diulang otomatis. Reimport termasuk persetujuan ini, tetapi wajib
berdasarkan preview baru yang berisi dua skip dan tidak boleh menambah issue.

### Issue manual: write-04

Create satu issue opened:

- Judul awal: `[UJI MCP a984780a6549] Verifikasi write`.
- Deskripsi awal persis:

```text
Task sintetis untuk verifikasi integrasi gitlab-task-mcp.
Run: mcp-acceptance-a984780a6549
Case: write-04
Bukan task operasional.
```

Satu update mengubah **hanya judul dan deskripsi**:

- Judul baru: `[UJI MCP a984780a6549] Verifikasi write - diperbarui`.
- Deskripsi baru: deskripsi awal ditambah baris
  `Perubahan judul/deskripsi terverifikasi melalui MCP.`

Kemudian tiga update state-only: **close → reopen → close final**.
Total untuk issue manual: 1 POST + maksimal 4 PUT.
Label, milestone, assignee dan due date tidak dikirim. Nilai metadata yang
terbaca pada issue awal harus kosong dan tetap sama selama setiap update;
jika ada metadata/efek otomatis di luar rencana, hentikan dan laporkan.

### Dua issue impor: import-06

Isi persis ada pada fixture yang sudah dipreview. Ringkasan:

| ID eksplisit | Judul | Kategori | State hasil impor |
| --- | --- | --- | --- |
| acceptance-open | [UJI MCP a984780a6549] Task opened | Verifikasi integrasi MCP mcp-acceptance-a984780a6549 / API | opened |
| acceptance-closed | [UJI MCP a984780a6549] Task closed | Verifikasi integrasi MCP mcp-acceptance-a984780a6549 / Dokumentasi | closed |

Impor membuat dua issue opened, lalu menutup item completed sesuai checklist.
Total impor awal: 2 POST + maksimal 1 PUT. Tidak ada category_labels atau
milestone_id; kategori, rincian, link, source_key dan marker item disimpan pada
deskripsi oleh importer yang sudah tersedia. Kedua status dipertahankan saat
reimport. Tidak ada write untuk reimport identik yang berhasil dikenali.

## Urutan eksekusi dan bukti yang wajib lulus

| Langkah | Operasi | Kriteria lulus |
| --- | --- | --- |
| 1 | Periksa ulang target, baseline seluruh halaman dan fixture | ID/path, baseline, run dan digest sama; tidak ada konflik/issue sumber yang tidak diharapkan. |
| 2 | create_issue manual, setelah persetujuan | Satu IID baru pada target, outcome created, verified=true; GET tambahan cocok. |
| 3 | update_issue judul/deskripsi | Hanya dua field tersebut berubah; metadata/state tetap; verified=true dan GET cocok. |
| 4 | update_issue close | state closed; seluruh field editable lain tetap sama. |
| 5 | update_issue reopen | state opened; seluruh field editable lain tetap sama. |
| 6 | Preview ulang fixture untuk impor awal | Dua create, 1 opened/1 closed, tanpa konflik/action metadata. |
| 7 | import_checklist pada plan yang sesuai | Dua created, IID berbeda, source/item marker round-trip dan body/status aktual cocok; tidak ada partial/unknown. |
| 8 | Preview fixture identik | Dua skip, IID sama dengan hasil impor, tidak ada konflik/create. |
| 9 | import_checklist plan reimport | Dua skipped, tidak ada issue baru atau perubahan status/metadata. |
| 10 | Preview konflik read-only | Ubah judul satu item di salinan input, pertahankan task-id/source_key: satu conflict dan satu skip; plan ini tidak dieksekusi. |
| 11 | get_progress dengan project+source_key | total=2, opened=1, closed=1, progress_percent=50.0, complete=true; API 0%, Dokumentasi 100%. |
| 12 | Tutup issue manual sebagai kondisi akhir | State closed, metadata dan judul/deskripsi hasil update tetap. |
| 13 | Rekonsiliasi akhir melalui seluruh issue dan GET tiap IID uji | Tepat 3 issue baru; baseline existing tetap; marker tidak ganda; source tetap 2 issue dan 50%. |

Dengan baseline saat ini 0 issue, kondisi akhir project yang diharapkan adalah
**3 issue: 1 opened dan 2 closed**, progress project 66,7%; scope sumber impor
tetap 50%. Jika ada perubahan bersamaan, jangan membuat klaim total final atau
menimpa perubahan tersebut; hentikan write dan tinjau ulang.

Hasil tiap operasi harus memuat identitas kanonik dan GET read-back. Snapshot
field editable dibandingkan sebelum/sesudah, bukan sekadar respons HTTP sukses.
Ringkasan laporan hanya memuat ID/IID, state, counts, kode error aman dan hasil
verifikasi; URL internal, token serta detail akun tidak dicetak.

## Masa hidup plan dan penanganan kegagalan

Plan preview awal hanya hidup dalam proses preflight yang telah ditutup.
Setelah persetujuan, preview baru wajib memakai target, source_key dan teks
dengan digest yang sama. Eksekusi hanya boleh berjalan jika action identik
dengan rencana: dua create untuk impor awal; dua skip untuk reimport.
Perubahan target/isi/action atau konflik membutuhkan tinjauan/persetujuan baru.
Plan baru tidak memperluas persetujuan ke item atau metadata lain.

Sebelum dispatch, harness mencatat run, operasi dan IID terkait secara lokal,
tanpa credential. Jika timeout/partial/unknown muncul, hentikan write berikutnya
dan rekonsiliasi secara read-only melalui IID atau marker sumber/item yang
tersedia. Create manual tanpa IID tidak boleh diulang hanya karena judul tidak
ditemukan; periksa seluruh snapshot dan penanda run/deskripsi, lalu laporkan
ketidakpastian jika tidak ada bukti unik. Tidak ada rollback/penghapusan atau
cleanup otomatis yang memodifikasi issue di luar allowlist run.

Tidak ada fault injection pada production. Timeout, partial failure, konflik
identitas dan izin gagal sudah memiliki mocks; laporan aktual akan membedakan
bukti tersebut dari positive-path yang benar-benar terjadi di GitLab.

## Kondisi akhir dan dampak production

Tiga issue sintetis akan **tetap tersimpan** sebagai jejak verifikasi:
manual closed, item API opened, item Dokumentasi closed. Item API sengaja tidak
ditutup sebagai cleanup agar status sumber/reimport/progres tetap terbukti.
Penutupan/penghapusan lebih lanjut memerlukan instruksi terpisah.

Pembuatan/perubahan issue production dapat memicu notifikasi atau webhook
GitLab yang sudah dikonfigurasi. Rencana tidak mengubah atau menonaktifkan
konfigurasi tersebut. Pengguna harus menyetujui dampak ini bersama target dan
batas write di atas sebelum confirmed=true digunakan.

Setelah semua bukti lulus, barulah write-04/import-06 dan matriks final
diperbarui dengan pengecualian production yang disetujui dan batas skenario
yang tetap hanya diuji melalui mock. Tidak ada klaim sandbox aktual.
