# Verifikasi Tahap 2 — GitLab Read-Only

Tanggal: 19 Desember 2026. Ruang lingkup: tujuh tool read-only Tahap 2.

Dokumen ini menyimpan hasil historis Tahap 2. Progres write berikutnya dicatat
pada [verifikasi Tahap 3](06-write-verification.md) dan checklist utama.

## Implementasi

Client GitLab Tahap 1 diperluas menjadi `GitLabClient` bersama untuk GET,
timeout, verifikasi TLS pada HTTPS, error terstruktur, pagination, dan retry
terbatas. Kontrak `check_connection` dipertahankan, termasuk tanpa retry otomatis.
Opt-in HTTP yang disetujui pengguna sebelumnya tetap digunakan pada instance
aktual. Tidak ada dependency baru, perubahan lockfile, atau project aktif global.

| Berkas | Perubahan |
| --- | --- |
| `src/gitlab_task_mcp/gitlab_client.py` | Client bersama, pagination, retry, validasi target, dan mapping error aman. |
| `src/gitlab_task_mcp/models.py` | Validasi ID/path/filter dan kontrak output project, issue, metadata, pagination. |
| `src/gitlab_task_mcp/issues.py` | Baru: layanan resolve project dan pembacaan issue/metadata. |
| `src/gitlab_task_mcp/server.py` | Tujuh registrasi tool read-only, schema, serta dispatch dan error MCP bersama. |
| `tests/test_gitlab_client.py` | Baru: mock client, retry/rate limit, pagination, dan kegagalan parsial. |
| `tests/test_read_tools.py` | Baru: mock tujuh tool, filter, validasi input, isolasi dua project, dan redaksi. |
| `tests/test_server.py` | Discovery delapan tool produksi pada protokol modern dan legacy. |
| `README.md`, `docs/02-architecture.md`, `docs/03-development-checklist.md` | Kontrak penggunaan, perilaku final pagination/retry, dan progres terverifikasi. |

Tool tersedia: `check_connection`, `list_projects`, `get_project`, `list_issues`,
`get_issue`, `list_labels`, `list_milestones`, dan `list_project_members`.
Seluruhnya dianotasi read-only, idempotent, dan tidak destruktif. Tidak ada tool
tulis, impor, atau progres yang ditambahkan.

Setiap operasi terkait target menerima ID positif atau namespace/path lengkap.
Path di-encode sekali saat resolve dan operasi berikutnya memakai ID kanonik.
Respons issue diperiksa agar project ID dan IID sesuai target; tidak ada
fallback ke workspace atau nama project pendek. `list_projects` memakai
`membership=true`; `list_issues` memakai `scope=all` serta filter yang diberikan.

Output hanya memuat field terpilih, bukan raw response GitLab. Anggota dan
assignee dibatasi pada ID, username, dan nama. Credential yang terpantul pada
field output ditolak. Error dan log tidak mengeluarkan header/response mentah.

## Pagination dan retry

- `list_projects`/`list_issues` mengambil halaman eksplisit, default page 1,
  per_page 20, batas 100. Metadata mengambil seluruh halaman, 100 per request.
- `complete=true` berarti seluruh koleksi pada scope/filter ada di hasil.
  Halaman selain pertama tidak mengklaim koleksi lengkap; metadata baru lengkap
  setelah semua halaman berhasil. Halaman lanjutan gagal mempertahankan item
  sebelumnya dengan `complete=false`, error penyebab, dan MCP `isError=true`.
- `X-Next-Page` diprioritaskan. `Link` hanya fallback yang diperiksa origin/path
  dan nomor halamannya. URL `Link` tidak pernah diikuti; GET dibangun ulang pada
  endpoint dan filter semula. Total yang tidak tersedia tetap `null`.
- Instance aktual mengiklankan origin berbeda pada `Link`, tetapi menyediakan
  header numerik valid. Penggunaan header tersebut diverifikasi melalui mock
  dan pagination project aktual tanpa mengirim credential ke origin lain.
- GET dapat retry dua kali untuk timeout/kegagalan transport dan 429/502/503/504.
  Backoff 0,5/1 detik mengikuti `Retry-After` jika tersedia. Waktu tunggu lebih
  dari 5 detik dikembalikan dalam error, tanpa mencoba lebih dini.

## Pengujian otomatis

```sh
.tools/uv/bin/uv run --locked --offline --cache-dir .uv-cache pytest -q --tb=short
.tools/uv/bin/uv lock --check --offline --cache-dir .uv-cache
.tools/uv/bin/uv pip check --cache-dir .uv-cache
.tools/uv/bin/uv build --offline --cache-dir .uv-cache
```

Hasil: **201 test lulus** pada Python 3.14.6, MCP SDK 2.4.0, httpx 0.29.0,
dan Pydantic 2.14.4. Lockfile valid dan dependency terpasang kompatibel.
Syntax modul diperiksa terhadap Python 3.12; runtime 3.12 belum diuji.
Wheel/sdist berhasil dibuat dan diperiksa: modul layanan baru tercakup tanpa
secret, environment, cache, atau tooling lokal. Warning cache dalam direktori
project dari uv tetap ada; pemeriksaan isi arsip memastikan cache tidak terpaket.

Cakupan mock meliputi:

- Dua project dengan IID issue sama, pemilihan bergantian, resolve ID/path
  nested yang di-encode, dan penolakan respons salah project/IID.
- Detail issue nonkosong, assignee aman, label/milestone nonkosong, status,
  judul milestone, pencarian, label AND, serta pagination per halaman.
- Pagination semua metadata, fallback tanpa header, halaman konfirmasi kosong,
  Link lintas origin/path, loop/skip halaman, metadata rusak, dan kegagalan parsial.
- Penolakan URL/ID/path/filter/page tidak valid sebelum request; 400/401/403/404/
  422, timeout, rate limit, Retry-After detik/HTTP-date, retry terbatas, dan redaksi.
- Discovery schema/anotasi delapan tool, subprocess stdio, serta protokol MCP
  modern dan legacy. Alur tujuh tool diperiksa agar hanya menggunakan GET.

## Verifikasi GitLab aktual melalui Codex

Verifikasi menggunakan konfigurasi global `gitlab_task_mcp`, path `.env` absolut,
dan runtime Codex bawaan extension. Client verifikasi memanggil RPC discovery dan
tool melalui stdio, tanpa turn model/agent tambahan. Nama, ID, path, URL internal,
isi issue, identitas akun, dan token tidak dicetak dalam laporan.

| Pemeriksaan | Project A | Project B |
| --- | --- | --- |
| Resolve ID dan namespace/path | Berhasil, identitas kanonik sama. | Berhasil, identitas kanonik sama. |
| `list_issues`, termasuk filter opened/closed, label Any, milestone None | Berhasil, hasil kosong. | Berhasil, hasil kosong. |
| `get_issue` untuk IID tidak ada | `NOT_FOUND` aman dan target tetap benar. | `NOT_FOUND` aman dan target tetap benar. |
| `list_labels` | 60 label, lengkap. | 60 label, lengkap. |
| `list_milestones` | 0 milestone, lengkap. | 0 milestone, lengkap. |
| `list_project_members` | 5 anggota, lengkap; field dibatasi. | 5 anggota, lengkap; field dibatasi. |

Discovery menemukan tepat delapan tool produksi. `check_connection` berhasil
ke instance aktual yang pada Tahap 1 terverifikasi sebagai GitLab 19.2.0.
`list_projects` diverifikasi dengan pencarian dan halaman 1/2 berukuran satu item.
Dua project yang dihasilkan berbeda; urutan resolve A → B → A tidak tertukar.
Kedua project dipilih dari hasil keanggotaan akun, tanpa hardcode ID/path.

Semua tujuh tool Tahap 2 dipanggil melalui MCP. Karena dua project aktual belum
memiliki issue/milestone, detail issue sukses, pencarian issue berisi data,
pagination issue nonkosong, dan milestone nonkosong dibuktikan melalui mock,
bukan diklaim sebagai hasil integrasi aktual. Kegagalan izin dan halaman parsial
juga diuji dengan mock tanpa mencoba mengubah izin atau data GitLab.

## Status dan batasan

Read-01–05 selesai sesuai bukti implementasi, mock, dan akses dua project aktual.
Tidak ada mutasi GitLab, commit, push, atau perubahan konfigurasi secret/global
pada pengerjaan Tahap 2. `.env` dan persetujuan HTTP sebelumnya digunakan kembali.
Tahap 3–6 tidak diimplementasikan dan checklist-nya tetap belum dicentang.
Interaksi langsung melalui UI VS Code serta runtime selain Python 3.14.6 belum
diuji. Endpoint/izin dan data dapat berubah setelah waktu pemeriksaan.

Referensi resmi: [Projects API](https://docs.gitlab.com/api/projects/),
[Issues API](https://docs.gitlab.com/api/issues/),
[Labels API](https://docs.gitlab.com/api/labels/),
[Milestones API](https://docs.gitlab.com/api/milestones/),
[Project Members API](https://docs.gitlab.com/api/project_members/), dan
[REST API pagination](https://docs.gitlab.com/api/rest/).
