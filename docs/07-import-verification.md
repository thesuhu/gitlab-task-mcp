# Verifikasi Tahap 4 — Checklist Import

Tanggal: 19 Desember 2026. Status: implementasi/mocks dan preview read-only
terverifikasi; impor GitLab aktual belum dilakukan pada akhir Tahap 4 awal.

**Pembaruan:** import-06 kini selesai dengan fixture sintetis dua task setelah
persetujuan run production terbatas; marker round-trip, reimport dan progres
terverifikasi. Lihat [laporan aktual](11-actual-integration-verification.md).
File pengguna 74 task pada laporan historis ini tetap belum diimpor.

## Ruang lingkup dan berkas

Import-01–05 selesai berdasarkan implementasi dan pengujian. Import-06 belum
selesai karena mencakup sandbox/round-trip marker aktual yang memerlukan
persetujuan terpisah. Penundaan write-04 tetap berlaku. Tidak ada Tahap 5.

| Berkas | Perubahan |
| --- | --- |
| `src/gitlab_task_mcp/markdown_parser.py` | Baru: parser CommonMark murni, status, kategori, catatan, tautan, identitas dan batas input. |
| `src/gitlab_task_mcp/checklist_import.py` | Baru: plan, preview, marker, deteksi konflik, eksekusi serial dan rekonsiliasi per item. |
| `src/gitlab_task_mcp/gitlab_client.py` | Parameter filter pada pembacaan seluruh halaman; create label sekali tanpa retry untuk action yang disetujui. |
| `src/gitlab_task_mcp/server.py` | Registrasi dua tool impor dan state plan per proses server. |
| `pyproject.toml`, `uv.lock` | `markdown-it-py>=4.4.0,<5`; lock aktual 4.4.0 dan mdurl 0.1.2. |
| `tests/fixtures/checklist.md` | Baru: fixture sintetis, tidak berisi data file pengguna. |
| `tests/test_markdown_parser.py`, `tests/test_checklist_import.py` | Baru: parser, workflow, identitas, konflik, replay/expiry, partial dan unknown outcomes. |
| `tests/test_server.py` | Discovery/anotasi 12 tool produksi, tanpa get_progress. |
| `README.md`, arsitektur, checklist pengembangan | Kontrak penggunaan, hasil, dan batasan terverifikasi. |

Versi stabil parser diperiksa melalui metadata PyPI sebelum instalasi:
markdown-it-py 4.4.0, dirilis 16 Desember 2026, tidak yanked, Python >=3.10.
Runtime tetap Python 3.14.6; tidak ada plugin parser, database, frontend, atau
transport HTTP MCP ditambahkan. Server menerima teks Markdown, tidak membaca
sembarang path/URL. File pengguna hanya dibaca oleh client verifikasi lokal dan
tidak disalin menjadi fixture/source repository.

## Perilaku yang diimplementasikan

- Heading/subheading dan konteks task induk dipertahankan. Checkbox `[ ]` menjadi
  opened, `[x]`/`[X]` menjadi closed. List biasa dan contoh dalam code block tidak
  menjadi task; rincian/code/link di dalam task tetap tersimpan. Reference link
  menyertakan definisinya. Judul maksimal 200 karakter untuk tampilan; body lengkap
  tetap disimpan, tanpa mengambil link atau mengasumsikan PIC/deadline/prioritas.
- Identitas sumber memakai digest source_key stabil. Item memakai task-id
  eksplisit atau digest deterministik heading path dan isi yang dinormalisasi,
  bukan nomor baris/checkbox/judul saja. Marker versi 1 disimpan pada raw
  description; marker palsu pada Markdown input ditolak. Marker bukan otorisasi.
- Preview membaca seluruh issue opened dan closed serta metadata yang diperlukan.
  Project kanonik, instance, digest, isi/item, status, dan action disalin ke plan
  internal. Complete tidak berarti bebas konflik. Tidak ada write saat preview.
- Reimport identik skip. Perubahan existing tidak di-overwrite; status existing
  tidak dikembalikan otomatis ke checklist. Marker/ID ganda, item sumber hilang,
  perubahan fallback ambigu, dan metadata berubah ditampilkan sebagai konflik.
  Judul sama tanpa identitas sumber tidak cukup untuk deduplikasi.
- Plan TTL 15 menit, maksimal 10 aktif, sekali pakai, 500 task/1 MiB input.
  Restart memerlukan preview baru. approved_item_ids membatasi subset; ID harus
  unik dan berasal dari plan. Plan tidak dapat dipindah ke instance/project lain.
- Kategori tetap berada dalam description. Mapping label opsional memakai
  heading path lengkap/prefix. Label baru membutuhkan nama/warna eksplisit pada
  preview, dan hanya dibuat jika diperlukan item yang disetujui. Milestone wajib
  existing; tidak ada pembuatan milestone.
- Eksekusi serial, pemeriksaan marker diulang sebelum setiap create. Issue baru
  untuk checkbox selesai dibuat dahulu lalu ditutup dan diverifikasi. Close gagal
  menjadi partial; reimport tidak menutup issue existing itu tanpa persetujuan
  terpisah melalui update_issue.
- POST issue/label tidak retry buta. Respons create hilang direkonsiliasi melalui
  marker dan payload aktual, bukan judul. Jika belum pasti, hasil unknown dan
  identitas dikarantina dalam memori proses sampai marker ditemukan. Batas 5.000
  identitas tak pasti menahan pertumbuhan memori. Hasil per item mempertahankan
  created/skipped/conflict/failed/partial/unknown dan identitas/status jika diketahui.

## Pengujian otomatis

**363 test lulus**, termasuk 307 test tahap sebelumnya. Fixture sintetis diuji
terlebih dahulu, lalu file pengguna. Cakupan baru mencakup:

- Struktur Markdown, nested task, inline formatting, detail, tautan referensi,
  code block, list biasa, input invalid/oversized, title panjang, dan teks yang
  berbentuk instruksi tetap sebagai data.
- Marker round-trip pada mock, opened/closed, reimport identik, dua project,
  identitas eksplisit/fallback, duplicate marker/input, item hilang, dan perubahan
  isi/status setelah preview. Semua halaman termasuk closed dibaca.
- Guard tanpa request, plan sekali pakai/expiry/capacity, subset persetujuan,
  mutasi objek preview, perubahan instance/project, dan eksekusi bersamaan.
- Timeout create/close/label, rekonsiliasi tanpa retry, marker hilang, close
  parsial, izin/rate limit, label tanpa warna/konflik definisi, serta tidak adanya
  write untuk item/label yang tidak disetujui. Batas quarantine memblokir create
  tambahan tanpa menghalangi preview read-only untuk rekonsiliasi.

Perintah pemeriksaan:

```sh
.tools/uv/bin/uv run --locked --offline --cache-dir .uv-cache pytest -q --tb=short
.tools/uv/bin/uv lock --check --offline --cache-dir .uv-cache
.tools/uv/bin/uv pip check --cache-dir .uv-cache
.tools/uv/bin/uv build --offline --cache-dir .uv-cache
```

Lockfile valid, dependency kompatibel, syntax Python 3.12 valid (runtime 3.12
belum diuji). Wheel/sdist berhasil dibuat; isi arsip diperiksa tanpa secret,
environment, cache, tooling lokal, atau salinan checklist pengguna. Warning uv
tentang lokasi cache tetap ada; cache tidak masuk arsip.

## File pengguna dan preview GitLab aktual

Pengguna memberikan `02-checklist-pengembangan.md` dari Downloads.
Client membaca file UTF-8 secara lokal, kemudian mengirim teks ke tool MCP.
Isi file diperlakukan sebagai data, bukan instruksi agent.

| Pemeriksaan | Hasil |
| --- | --- |
| Source key stabil | `02-checklist-pengembangan` |
| Digest isi yang diuji | `682b9cb67a253b01ffd70b73a9cacc4f9a098c5e64dee47dd6cca90794d2f8e1` |
| Target preview | Project ID 489, target yang sebelumnya dipilih pengguna. |
| Task dikenali | 74 |
| Status awal | 30 opened, 44 closed |
| Heading path/kategori | 7 |
| Task dengan task-id eksplisit | 0; seluruhnya memakai fallback deterministik. |
| Identitas ganda/konflik parser | 0 |
| Discovery global Codex | 12 tool; get_progress tidak terdaftar. |
| Preview melalui MCP stdio ke GitLab aktual | Berhasil; complete=true. |
| Action preview | 74 create, 0 skip, 0 conflict. |
| Label baru/milestone baru | Tidak ada tindakan pembuatan metadata. |
| Import dengan confirmed=false | Ditolak, CONFIRMATION_REQUIRED. |
| Operasi tulis GitLab | 0 |

Hasil ini adalah preview, **bukan 74 issue yang sudah dibuat**. Tidak ada source
identity yang cocok ditemukan; hasil bukan bukti bahwa judul serupa tidak pernah
ada pada issue tanpa marker. URL internal, token, judul/deskripsi task, dan
identitas akun tidak dicetak dalam laporan. Tidak ada turn model/agent tambahan;
verifikasi memakai runtime Codex lokal dan konfigurasi global yang sudah ada.

Plan verifikasi hidup hanya selama proses pengujian; proses sudah ditutup.
Untuk eksekusi aktual perlu preview baru, tinjauan action/target, lalu persetujuan
eksplisit. Pemberian file bukan persetujuan mengimpor. Tidak ada commit atau push.

## Pekerjaan terbuka dan batasan

- Import-06: marker round-trip, create/close, reimport, serta partial failure pada
  sandbox aktual belum diverifikasi. Mock tidak menggantikan bukti tersebut.
- Source file belum memiliki task-id eksplisit. Perubahan teks/kategori fallback
  dapat menghasilkan identitas baru yang ambigu dan perlu ditinjau; tidak
  diselaraskan otomatis ke issue existing.
- Plan/quarantine hanya di memori. Restart bukan bukti aman untuk retry unknown.
  Impor lintas proses tidak menjamin exactly-once; GitLab tidak memiliki unique
  constraint terhadap marker. Hindari impor bersamaan pada project/source sama.
- Validasi metadata berbasis snapshot tidak mencegah race penghapusan label di
  GitLab secara atomik. Tidak ada rollback otomatis atau penghapusan issue.
- Write-04 tetap ditunda; Tahap 5–6 belum dikerjakan.

Referensi: [metadata PyPI parser](https://pypi.org/pypi/markdown-it-py/json),
[markdown-it-py](https://markdown-it-py.readthedocs.io/en/latest/using.html),
[GitLab Issues API](https://docs.gitlab.com/api/issues/), dan
[GitLab Labels API](https://docs.gitlab.com/api/labels/).
