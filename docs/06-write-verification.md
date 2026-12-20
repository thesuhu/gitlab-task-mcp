# Verifikasi Tahap 3 — GitLab Write

Tanggal: 19 Desember 2026. Ruang lingkup: `create_issue` dan `update_issue`.

Dokumen ini menyimpan hasil historis Tahap 3. Implementasi Tahap 4 kemudian
diminta pengguna; lihat [laporan impor](07-import-verification.md). Penundaan
di bawah berlaku pada saat laporan awal dibuat. **Pembaruan:** write-04 kini
selesai setelah persetujuan terpisah pada run production terbatas; lihat
[bukti aktual](11-actual-integration-verification.md). Rencana lama di bawah
tidak dijalankan dan tidak berlaku sebagai izin write berikutnya.

## Status pada akhir Tahap 3 awal

Write-01–03 diimplementasikan dan diuji dengan mock. **307 test lulus**.
Setelah rencana konkret ditinjau, pengguna memilih menunda pengujian tulis.
Write-04 tetap terbuka dan kriteria penerimaan akhir Tahap 3 belum terpenuhi.
Tidak ada operasi tulis GitLab aktual pada pengerjaan ini; rencana di bawah
disimpan sebagai rancangan, bukan otorisasi eksekusi. Persetujuan baru diperlukan
sebelum pengujian sandbox dilanjutkan.
Tahap 4 tidak diimplementasikan.

## Berkas dan implementasi

| Berkas | Perubahan |
| --- | --- |
| `src/gitlab_task_mcp/gitlab_client.py` | POST/PUT sekali tanpa retry, error hasil tidak pasti, pemeriksaan endpoint bersama, penolakan credential pada payload. |
| `src/gitlab_task_mcp/issues.py` | Guard persetujuan, validasi metadata, whitelist payload, read-back dan rekonsiliasi hasil. |
| `src/gitlab_task_mcp/models.py` | Input write tervalidasi dan hasil terstruktur, pemisahan omitted/null, whitelist changes. |
| `src/gitlab_task_mcp/server.py` | Registrasi dua tool write, anotasi MCP, confirmed default false. |
| `tests/test_write_tools.py` | Baru: mock create/update, error, timeout, field preservation, multi-project, dan guard. |
| `tests/test_server.py` | Discovery sepuluh tool serta perbedaan anotasi read/write. |
| `README.md`, `docs/02-architecture.md`, `docs/03-development-checklist.md` | Kontrak aktual dan progres berdasarkan bukti. |

Client, configuration, transport stdio, dan dependency yang sudah tersedia
digunakan kembali. Tidak ada dependency, tool close/reopen terpisah, database,
queue, parser, atau mekanisme impor ditambahkan. Repository kini merupakan Git
repository tanpa commit; file existing tidak di-stage, commit, atau push.

`confirmed=true` wajib setelah persetujuan manusia atas target dan perubahan.
MCP client sebaiknya meminta approval write; flag server sendiri bukan bukti
otorisasi manusia. Tanpa flag, tidak ada request GitLab. Metadata hanya memakai
label/milestone existing dan anggota target yang telah dibaca lengkap.

Update hanya mengirim field yang ada pada `changes`. Null diperbolehkan untuk
pengosongan description/milestone/due_date; daftar kosong menghapus label/assignee.
`state` opened/closed dipetakan menjadi reopen/close. Nilai yang sudah sesuai
menghasilkan `unchanged` tanpa PUT. Issue yang dibaca untuk verifikasi harus
memuat seluruh field editable; field hilang tidak diasumsikan kosong.

Setelah write, GET pada project/IID yang sama memverifikasi perubahan serta
preservasi field editable lain. Hasil menyediakan project, issue/IID bila
tersedia, outcome, verified, write_attempted, reconciled, unverified_fields,
dan unexpected_changes. Kegagalan setelah write tidak diturunkan menjadi klaim
aman bahwa write gagal.

POST/PUT tidak retry untuk timeout, error transport, redirect, 429, maupun 5xx.
Update timeout dapat direkonsiliasi melalui GET; jika kondisi aktual sesuai,
hasil dinyatakan terverifikasi dengan reconciled=true. Create tanpa IID yang
terpercaya tetap UNKNOWN_OUTCOME dan memerlukan rekonsiliasi manual sebelum
panggilan baru. Judul tidak dipakai sebagai identitas unik atau bukti deduplikasi.
Tidak ada jaminan exactly-once lintas proses/panggilan pada Tahap 3.

Perubahan bersamaan tidak dilindungi transaksi atomik. API REST menerima label
berdasarkan nama dan dapat membuat label ketika nama tidak ada; server memvalidasi
existing label sebelum write, tetapi race penghapusan label oleh pihak lain
antara validasi dan request tidak dapat dicegah secara atomik. Tidak ada
pembuatan label/milestone secara eksplisit pada implementasi ini. Timestamp dan
efek otomatis GitLab bukan bagian field editable yang dibandingkan.

## Pengujian lokal

```sh
.tools/uv/bin/uv run --locked --offline --cache-dir .uv-cache pytest -q --tb=short
.tools/uv/bin/uv lock --check --offline --cache-dir .uv-cache
.tools/uv/bin/uv pip check --cache-dir .uv-cache
.tools/uv/bin/uv build --offline --cache-dir .uv-cache
```

307 test lulus pada Python 3.14.6. Test mencakup sepuluh tool pada protokol MCP
modern/legacy, POST/PUT sintetis, dua project dengan IID sama, semua field update,
guard tanpa request, parameter/whitelist/metadata invalid, snapshot tidak lengkap,
credential pada payload, close/reopen/no-op, timeout create/update, rekonsiliasi,
5xx, read-back gagal, partial failure, dan tidak adanya retry write.
Lockfile valid, dependency kompatibel, syntax valid untuk Python 3.12, wheel/sdist
berhasil dibuat dan diperiksa tanpa secret/environment/cache/tooling. Runtime
3.12 belum diuji. Warning uv terkait lokasi cache tetap tercatat seperti tahap awal.

Verifikasi pengaman tanpa mutasi: runtime Codex dari konfigurasi global
menemukan sepuluh tool, dan kedua tool write dipanggil dengan confirmed=false.
Keduanya mengembalikan CONFIRMATION_REQUIRED serta write_attempted=false.

## Preflight dan rencana sandbox yang ditunda

Target yang diberikan pengguna di-resolve secara read-only ke **project ID 489**.
Path project diambil dari alamat repository yang diberikan tanpa suffix `.git`;
base URL instance dan credential tidak diubah. Hasil metadata: 60 label existing,
0 milestone project, 8 anggota. Akun autentikasi adalah anggota project.
URL internal dan token tidak ditampilkan atau disalin ke laporan/source.

Rencana yang belum dieksekusi:

1. Buat tepat satu issue sintetis dengan prefix judul
   `[gitlab-task-mcp] Verifikasi Tahap 3` dan penanda acak uji pada judul.
   Deskripsi menyebut verifikasi sandbox; tidak ada metadata bisnis yang ditebak.
2. Update judul/deskripsi, label existing `area:analis::behavioural`, assignee
   akun autentikasi ID 105, due date `2027-01-31`, dan milestone null.
3. Ubah hanya deskripsi dan verifikasi field lain tetap sama.
4. Close lalu reopen melalui `update_issue` pada issue uji yang sama.
5. Kosongkan label, assignee, milestone, due date; tutup issue dan pertahankan
   sebagai jejak uji. Tidak menghapus issue atau menyentuh issue existing.

Batas: satu POST create dan paling banyak lima PUT. Setiap hasil diverifikasi
melalui server serta GET MCP tambahan. Snapshot issue existing dan daftar label
dibandingkan sebelum/sesudah. Script uji lokal mencatat percobaan create sebelum
dispatch untuk mencegah pengulangan create jika hasil eksekusi script tidak pasti.
Ini pengaman harness pengujian, bukan mekanisme idempotency produk atau impor.
Milestone non-null tidak akan dibuat hanya untuk pengujian; skenario tersebut
tetap diverifikasi dengan mock karena target tidak memiliki milestone existing.

Persetujuan terpisah telah diminta sesuai instruksi pengguna dan AGENTS.md.
Pengguna memilih: “Tunda pengujian tulis; pertahankan hasil implementasi dan mock
saja.” Pemilihan target sebelumnya bukan otorisasi write. Tidak ada issue uji
dibuat, hasil integrasi tidak diklaim, dan tidak ada pekerjaan Tahap 4 dilanjutkan.

Referensi: [Issues API](https://docs.gitlab.com/api/issues/),
[Labels API](https://docs.gitlab.com/api/labels/),
[Milestones API](https://docs.gitlab.com/api/milestones/), dan
[Project Members API](https://docs.gitlab.com/api/project_members/).
