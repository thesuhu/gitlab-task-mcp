# Verifikasi Tahap 5 — Progress Monitoring

Tanggal: 19 Desember 2026. Implementasi, unit test/mocks, serta perbandingan
read-only pada sandbox Tahap 4 selesai. Tidak ada operasi tulis GitLab.

## Berkas dan preflight

| Berkas | Perubahan |
| --- | --- |
| `src/gitlab_task_mcp/progress.py` | Baru: scope/model hasil, validasi metadata sumber, filter dan agregasi seluruh halaman. |
| `src/gitlab_task_mcp/server.py` | Registrasi `get_progress` dengan anotasi read-only dan output terstruktur. |
| `tests/test_progress.py` | Baru: 59 test progres dengan API mock dan MCP modern/legacy. |
| `tests/test_server.py` | Discovery/anotasi 13 tool produksi, termasuk get_progress. |
| `README.md`, `docs/02-architecture.md`, `docs/03-development-checklist.md` | Kontrak, keputusan grouping yang disetujui, bukti dan batas verifikasi. |
| `docs/08-progress-verification.md` | Laporan ini. |

Repository dibaca sebelum perubahan. File project masih untracked pada branch
main; tidak ada commit/push. `.env` tersedia dengan permission 0600, tidak
dicetak atau diubah. Konfigurasi global Codex yang sudah ada dipakai tanpa
perubahan. Tidak ada dependency baru atau perubahan lockfile: MCP 2.4.0,
httpx 0.29.0, Pydantic 2.14.4, markdown-it-py 4.4.0, pytest 9.2.0 tetap digunakan.
Versi stabil sudah diperiksa pada tahap pemasangan sebelumnya; kompatibilitas
environment/lockfile diperiksa kembali. Runtime Python 3.14.6; syntax sumber
valid untuk Python 3.12, tetapi runtime Python 3.12 belum diuji.

## Perilaku

- Target project eksplisit di-resolve menjadi ID kanonik; tidak ada project
  aktif global. Filter label, ID milestone, dan source_key digabung AND.
- Label memakai filter API dan dicocokkan pada snapshot. ID milestone numerik
  dicocokkan lokal untuk menghindari parameter timebox `milestone_id` Issues API.
  ID tanpa kecocokan menghasilkan scope kosong, tanpa membuat metadata.
- Source memakai marker dan header impor Tahap 4 yang valid, bukan judul atau
  kemiripan body. Heading path lengkap menjadi kategori default; issue biasa
  masuk `(tanpa heading)`. Pilihan grouping `labels` disetujui pengguna dan
  memungkinkan overlap; total project tidak menjumlahkan kelompok label.
- `list_all` yang tersedia membaca seluruh halaman opened/closed. Deduplikasi
  memakai project ID + IID. Dua IID berbeda tetap dihitung sebagai dua issue,
  sekalipun judul atau identitas item impor sama.
- Persentase closed/total berbobot sama, dibulatkan satu desimal. Total nol
  atau data tidak lengkap menghasilkan null/N/A, termasuk setiap kategori.
- Kegagalan halaman lanjutan mempertahankan hitungan yang sudah terbaca.
  Field yang diperlukan tetapi hilang, envelope sumber rusak, issue salah
  project dan snapshot ganda yang berbeda dikecualikan dan ditandai INCOMPLETE.
  `excluded_issues` menghitung identitas yang dikecualikan; bukan perkiraan
  jumlah pada halaman yang gagal. Ketidakcocokan `X-Total` dengan jumlah unik
  juga meniadakan persentase. Raw error/credential tidak diteruskan.

Tidak ada database/cache persisten, dependency tambahan, atau fitur Tahap 6.
Pengecualian HTTP opt-in dari tahap sebelumnya tetap mengikuti persetujuan dan
konfigurasi lokal; verifikasi tidak mengubah endpoint atau credential.

## Pengujian otomatis

**422 test lulus**, termasuk 59 test baru dan 363 test regresi tahap sebelumnya.

Cakupan baru: contoh 58 task (34 closed, 24 opened, 58,6%); >100 task;
pagination; issue ganda identik/bertentangan; label overlap; judul/item impor
sama dengan IID berbeda; urutan/repetisi label; kategori impor dan escaping,
Unicode pada source_key, konteks nested task; source/milestone/label
secara terpisah dan gabungan; label Any/None; scope kosong; metadata sumber
rusak; field hilang; project salah; total API tidak cocok; partial timeout,
403, 429 dan respons invalid; penolakan input sebelum HTTP; perpindahan dua
project dan schema/anotasi melalui protokol MCP modern/legacy. Semua request
mock pada layanan progres harus GET.

Pemeriksaan yang dijalankan:

```sh
.tools/uv/bin/uv run --locked --offline --cache-dir .uv-cache pytest -q --tb=short
.tools/uv/bin/uv lock --check --offline --cache-dir .uv-cache
.tools/uv/bin/uv pip check --cache-dir .uv-cache
```

Lockfile valid dan seluruh dependency terpasang kompatibel. Pemeriksaan AST
dengan grammar Python 3.12 juga lulus. Tidak ada instalasi/upgrade dependency.

## Verifikasi GitLab aktual melalui MCP

Runtime Codex lokal menjalankan server stdio dari konfigurasi global yang sudah
ada. Harness memanggil discovery dan tools secara langsung melalui app-server,
tanpa turn model/agent tambahan. Output dibatasi ke angka, boolean, dan nama
scope; tidak mencetak URL internal, token, judul/deskripsi issue, atau akun.

| Pemeriksaan | Hasil aktual |
| --- | --- |
| Sandbox yang sama dengan Tahap 4 | Project ID 489. |
| Discovery global Codex | 13 tool, termasuk get_progress. |
| check_connection | authenticated=true. |
| Baseline list_issues | 1 halaman, 0 issue. |
| Metadata milestone | 0 milestone existing. |
| Scope dibandingkan | Project ID/path, label Any/None, label existing, ID milestone, source_key, group_by labels, dan gabungan ketiga filter. |
| Kesembilan hasil | total=0, opened=0, closed=0, progress_percent=null, complete=true, categories=[], excluded_issues=0. |
| Scope sumber | source_key stabil `02-checklist-pengembangan`; tidak ada issue hasil impor. |
| Scope milestone | ID positif tanpa kecocokan; hasil kosong, bukan bukti filter milestone existing berisi issue. |
| Baseline list_issues sebelum/sesudah | Sama. |
| Operasi tulis GitLab | 0. |

Untuk tiap scope, baseline issue dibaca secara independen melalui `list_issues`
dengan pagination eksplisit dan dihitung sesuai filter sebelum dibandingkan
dengan `get_progress`. Target path diambil di memori dari get_project dan
dibandingkan dengan ID kanonik tanpa dicetak.

Checklist progress-01–03 ditandai selesai berdasarkan implementasi, mocks, dan
kesesuaian ringkasan dengan data aktual kosong tersebut. Tidak ada issue dibuat
untuk memperoleh angka nonnol. Sebanyak 74 kandidat preview Tahap 4 bukan issue
yang sudah tersimpan dan tidak dihitung sebagai progres aktual.

## Batasan dan pekerjaan terbuka

- Progres nonkosong, kategori nonkosong, milestone existing berisi issue,
  pagination banyak halaman dan kegagalan parsial aktual hanya diuji dengan
  mock; sandbox aktual kosong. Verifikasi read-only tambahan dapat dilakukan
  ketika data tersedia, tanpa perlu mengizinkan write pada tahap ini.
- Offset pagination bukan transaksi atomik; perubahan bersamaan tidak selalu
  terdeteksi. Complete menyatakan halaman yang tersedia bagi credential
  berhasil dibaca dan validasi lulus, bukan akses ke issue yang tidak diizinkan.
- Marker bukan otorisasi atau tanda tangan. Agregasi memakai metadata sumber
  yang konsisten; perubahan manual terhadap envelope yang merusak konsistensi
  menghasilkan hasil tidak lengkap, tanpa memperbaiki GitLab otomatis.
- Write-04 dan import-06 tetap terbuka sesuai penundaan/persetujuan sebelumnya.
  Tidak ada pengujian write atau impor aktual. Tahap 6 tetap belum dikerjakan.

Referensi kontrak endpoint/filter:
[GitLab Issues API](https://docs.gitlab.com/api/issues/#list-all-project-issues).
