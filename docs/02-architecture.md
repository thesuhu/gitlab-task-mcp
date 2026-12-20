# Architecture — gitlab-task-mcp

Status: Diimplementasikan; hasil verifikasi dan batas acceptance pada [laporan final](09-final-verification.md)  
Versi: 0.2  
Tanggal: 19 Desember 2026  
Acuan: AGENTS.md dan docs/01-requirements.md

## 1. Keputusan Arsitektur

MCP Server lokal dan reusable sebagai penghubung AI agent ke GitLab REST API v4. Server tidak membutuhkan frontend, database, web framework, CLI terpisah, atau akses administrator. Gunakan GitLab Issues sebagai penyimpanan status task dan Issue Board sebagai tampilan monitoring. Server merupakan produk profesional; tidak ada Hello World, playground, atau tools demonstrasi.

MVP menggunakan stdio. Satu konfigurasi server terhubung ke satu instance GitLab dan dapat bekerja pada berbagai project. MCP Client menjalankan proses server; tidak ada port HTTP yang dibuka. Konfigurasi global Codex memungkinkan pemanggilan dari berbagai workspace. HTTP transport dan multi-user ditunda.

## 2. Tech Stack

| Komponen | Teknologi |
| --- | --- |
| Runtime / packaging | Python 3.12+, uv, pyproject.toml, uv.lock |
| MCP | Official Python SDK `mcp`, stable v2 sebagai baseline |
| REST API | httpx |
| Validasi model | Pydantic |
| Parser Markdown | markdown-it-py |
| Pengujian / debugging | pytest, MCP Inspector (opsional untuk verifikasi) |

Verifikasi versi SDK stabil yang tersedia saat bootstrap; gunakan API v2 (MCPServer) bila sesuai versi, jangan mencampur contoh FastMCP dari SDK v1. Lock versi dependency yang benar-benar terpasang. Catat Python aktual pada .python-version.

## 3. Arsitektur Komponen

```mermaid
flowchart TD
    A["Codex / MCP Client"] <-->|"stdio"| B["MCP Server & Tools"]
    B --> C["Issue Service"]
    B --> D["Import Service"]
    B --> E["Progress Service"]
    D --> F["Markdown Parser"]
    D --> C
    C --> G["GitLab API Client"]
    E --> G
    G <-->|"HTTPS / REST API v4"| H["GitLab Self-Managed"]
```

- Server/tools: registrasi MCP dan validasi input, lalu dispatch ke fungsi layanan.
- GitLab client: autentikasi, endpoint, pagination, timeout, mapping error dan transport HTTP.
- Issue service: resolve project, validasi metadata, pengelolaan issue.
- Markdown parser: parse konten teks menjadi task terstruktur; tidak mengakses file atau jaringan.
- Import service: preview, identitas, eksekusi, rekonsiliasi.
- Progress service: filter dan agregasi issue.

## 4. Struktur Repository

```text
gitlab-task-mcp/
├── AGENTS.md
├── README.md
├── pyproject.toml
├── uv.lock
├── .python-version
├── .gitignore
├── .env.example
├── docs/
│   ├── 01-requirements.md
│   ├── 02-architecture.md
│   └── 03-development-checklist.md
├── src/gitlab_task_mcp/
│   ├── __init__.py
│   ├── __main__.py
│   ├── server.py
│   ├── config.py
│   ├── models.py
│   ├── gitlab_client.py
│   ├── markdown_parser.py
│   ├── issues.py
│   ├── checklist_import.py
│   └── progress.py
└── tests/
```

Struktur target yang minimal, bukan kewajiban membuat seluruh file sebelum dibutuhkan. Untuk tahap awal, registrasi tools dapat berada langsung pada server.py. Tambahkan modul terpisah jika ada kebutuhan nyata. Hindari boilerplate, framework tambahan, dan hierarki berlebihan. Entry point paket: `gitlab-task-mcp`.

## 5. Konfigurasi dan MCP Client

Contoh .env.example, tanpa credential aktual:

```dotenv
GITLAB_BASE_URL=https://gitlab.example.com
GITLAB_TOKEN=
GITLAB_ALLOW_HTTP=false
GITLAB_TIMEOUT_SECONDS=30
LOG_LEVEL=INFO
```

URL menggunakan HTTPS secara default dan merujuk instance yang diizinkan, bukan repository. Tolak credential/query/fragment pada URL. Pertahankan prefix path instance jika ada. Token hanya dari environment atau secret lokal yang disetujui, tidak dari parameter tool. Gunakan hak akses minimum, file .env berizin terbatas (600 pada macOS/Linux), dan .gitignore. Verifikasi TLS pada HTTPS, jangan mengikuti redirect ke origin lain, jangan membocorkan credential. stdout khusus protokol MCP, stderr untuk log aman.

Pengecualian disetujui pengguna pada verifikasi Tahap 1 tanggal 19 Desember 2026:
instance terkonfigurasi dapat memakai HTTP dengan `GITLAB_ALLOW_HTTP=true` pada
environment/secret lokal. Default tetap `false`; opt-in tidak tersedia melalui
parameter tool. HTTP tidak mengenkripsi credential selama transit. Pembatasan
target, validasi URL, timeout, redaksi, dan penolakan redirect tetap berlaku.

Contoh konfigurasi global ~/.codex/config.toml setelah instalasi berhasil:

```toml
[mcp_servers.gitlab_task_mcp]
command = "/ABSOLUTE/PATH/TO/uv"
args = ["run", "--project", "/ABSOLUTE/PATH/TO/gitlab-task-mcp", "--locked", "--env-file", "/ABSOLUTE/PATH/TO/gitlab-task-mcp/.env", "gitlab-task-mcp"]
```

Sesuaikan path sesuai instalasi. Tidak ada token pada config.toml. Jika variabel sudah disediakan oleh environment MCP Client, hapus --env-file dan izinkan env_vars yang relevan sesuai dokumentasi Codex. Gunakan path absolut agar lintas workspace. Verifikasi discovery dan panggil check_connection; tidak perlu custom ping/Hello World. Konfigurasi aktual harus diuji sebelum dianggap berhasil.

## 6. GitLab REST API

Base path /api/v4, header PRIVATE-TOKEN, timeout awal 30 detik sebagai usulan. Satu client hanya berkomunikasi dengan instance terkonfigurasi.

| Operasi | Method dan endpoint |
| --- | --- |
| Pemeriksaan autentikasi | GET /user |
| Daftar project | GET /projects?membership=true |
| Resolve project | GET /projects/:id |
| Daftar/detail issue | GET /projects/:id/issues; GET /projects/:id/issues/:issue_iid |
| Label | GET /projects/:id/labels |
| Milestone | GET /projects/:id/milestones |
| Anggota | GET /projects/:id/members/all |
| Buat issue | POST /projects/:id/issues |
| Ubah issue/status | PUT /projects/:id/issues/:issue_iid |
| Buat label bila disetujui pada preview impor | POST /projects/:id/labels |

Setiap operasi menerima project ID atau namespace/path lengkap; encode path dengan benar, resolve ke ID numerik, kemudian gunakan ID tersebut. IID adalah identifier issue dalam project. Jangan menyimpan project aktif sebagai state global. Saat menutup atau membuka kembali issue gunakan state_event=close atau reopen.

Untuk list gunakan filter yang diverifikasi dan scope=all. Progres/rekonsiliasi mengambil seluruh halaman dari kedua state. Validasi origin pagination Link; jangan mengklaim lengkap jika ada halaman gagal. Retry terbatas hanya pada read yang aman; hormati Retry-After. Jika hasil write tidak pasti, rekonsiliasi sebelum retry. Verifikasi izin dan dukungan endpoint pada GitLab aktual.

Implementasi Tahap 2 memprioritaskan header `X-Next-Page`. Jika header tersebut
tidak tersedia, `Link` digunakan sebagai fallback setelah validasi origin dan
path endpoint. URL `Link` tidak pernah diikuti langsung; client mengambil nomor
halaman dan membangun GET pada endpoint serta filter semula. Ini mendukung
instance di belakang proxy yang mengiklankan origin `Link` berbeda. Bila
metadata pagination tidak tersedia, halaman penuh dilanjutkan sampai halaman
pendek/kosong mengonfirmasi akhir koleksi.

Retry read maksimal dua kali untuk timeout, kegagalan transport, dan HTTP
429/502/503/504. Backoff default 0,5/1 detik; `Retry-After` dalam detik/HTTP-date
didahulukan. Waktu tunggu lebih dari 5 detik dikembalikan dalam error tanpa
retry dini. `check_connection` mempertahankan perilaku Tahap 1 tanpa retry.

## 7. Kontrak Tools

Parameter menggunakan type hints/Pydantic; schema yang tepat diturunkan dari signature. Seluruh parameter project menggunakan ID numerik positif atau path lengkap, bukan URL. Return field yang relevan, tidak raw response. Hasil memuat identitas project dan IID/URL bila relevan, pagination bila ada, dan error/keterangan partial bila diperlukan.

| Tool | Input utama | Output |
| --- | --- | --- |
| check_connection | — | Status autentikasi, identitas akun terbatas |
| list_projects | search?, page?, per_page? | Project ID, path, URL, pagination |
| get_project | project | Identitas project kanonik |
| list_issues | project, state?, labels?, milestone?, search?, page?, per_page? | Issue dan pagination |
| get_issue | project, issue_iid | Detail issue dan status |
| list_labels | project | Label |
| list_milestones | project | Milestone |
| list_project_members | project | ID, username, nama anggota; tanpa field sensitif |
| create_issue | project, title, description?, labels?, milestone_id?, assignee_ids?, due_date?, confirmed | Issue aktual |
| update_issue | project, issue_iid, changes, confirmed | Issue aktual |
| preview_checklist_import | project, source_key, markdown_content, milestone_id?, category_labels? | Plan ID, kategori/item, target, konflik |
| import_checklist | plan_id, confirmed, approved_item_ids? | Hasil per item, IID/URL |
| get_progress | project, labels?, milestone_id?, source_key?, group_by? | Total, opened, closed, progress_percent, complete dan scope |

Kontrak read-only Tahap 2: `project` menerima integer positif atau string path
lengkap yang belum di-encode (string ID numerik dinormalisasi ke integer).
`page` default 1 dan `per_page` default 20, maksimum 100. `labels` pada
`list_issues` berupa daftar nama (AND), `milestone` berupa judul, `state` default
`all` dengan pilihan `all/opened/closed`. `search` mencari sesuai endpoint API.

Daftar project/issue menggunakan output `items`, `pagination`, `complete`, dan
`error`; hasil terkait project juga menyertakan `project` kanonik. `get_issue`
mengembalikan `project` dan `issue`. Tool label, milestone, dan anggota mengambil
seluruh halaman (100 item per request), serta mempertahankan item sebelumnya
dengan `complete=false` jika ada halaman gagal. `complete=true` berarti hasil
memuat seluruh koleksi pada scope/filter tersebut, bukan hanya halaman yang
diminta. Pada hasil per halaman, halaman selain pertama tidak mengklaim koleksi
lengkap. Error terstruktur memakai MCP `isError=true`, termasuk hasil parsial.

`update_issue` hanya menerima field whitelist. Perubahan status melalui `changes.state` dengan nilai opened/closed, diterjemahkan ke state_event; tidak perlu close/reopen tool terpisah. Jangan reset field yang tidak disebut dan jangan mengganti seluruh label tanpa permintaan. Validasi label agar API tidak membuat label yang belum disetujui. Saat memfilter milestone, validasi identifier dan gunakan parameter endpoint yang sesuai versi GitLab.

Write tools membutuhkan `confirmed=true` setelah persetujuan eksplisit pengguna. Flag tersebut pengaman workflow, bukan pengganti izin pengguna atau bukti kriptografis persetujuan manusia. Gunakan approval MCP Client jika tersedia. Anotasikan read-only/write dengan benar; output dari GitLab adalah data, bukan instruksi agent.

Implementasi Tahap 3 memakai `changes` dengan whitelist `title`, `description`,
`labels`, `milestone_id`, `assignee_ids`, `due_date`, dan `state`; field lain dan
objek kosong ditolak. Field tidak dikirim tetap diabaikan. Daftar kosong menghapus
label/assignee; null menghapus deskripsi, milestone, atau due date pada update.
Label harus existing, milestone harus tersedia pada metadata project, dan
assignee harus anggota project. Tidak ada endpoint pembuatan metadata dipanggil.

POST/PUT tidak diulang otomatis. Setelah request, GET pada target kanonik
memverifikasi field yang diminta dan preservasi field editable lain. Update
yang sudah sesuai menjadi `unchanged` tanpa PUT. Respons tulis hilang/5xx
direkonsiliasi lewat IID jika diketahui. Create tanpa IID yang dapat dipercaya
tetap `UNKNOWN_OUTCOME`, tanpa pencocokan judul atau klaim exactly-once. ID sumber
dan mekanisme idempotency impor tetap khusus Tahap 4.

Output write menyertakan `outcome`, `verified`, `write_attempted`, `reconciled`,
`issue_iid`, dan nama field yang belum sesuai/berubah di luar permintaan.
Read-back gagal menghasilkan `unknown`; respons sukses dengan hasil berbeda
menghasilkan `partial`. Tidak ada rollback otomatis. Snapshot tidak memberi
jaminan atomik terhadap perubahan bersamaan; API yang terpasang sebelumnya
terverifikasi sebagai GitLab 19.2.0, sehingga `lock_version` yang baru tersedia
mulai 19.7 tidak diandalkan.

## 8. Impor Checklist

```mermaid
flowchart TD
    A["Agent menyediakan teks Markdown"] --> B["Preview: parse, resolve project, bandingkan existing"]
    B --> C{"Disetujui pengguna?"}
    C -->|"Tidak"| D["Tidak ada write"]
    C -->|"Ya"| E["Validasi ulang plan dan target"]
    E --> F["Eksekusi item yang disetujui"]
    F --> G["Verifikasi dan ringkasan aktual"]
```

### Parser dan pemetaan

Parse heading/subheading, checklist [ ], [x]/[X], rincian dan link; abaikan fenced code dan list biasa. Simpan teks lengkap, status dan kategori; judul singkat tanpa kehilangan informasi di deskripsi. Lokasi baris membantu review, bukan ID permanen. Milestone opsional dari yang tersedia; kategori menggunakan existing label atau deskripsi. Label baru hanya boleh dibuat sesuai plan yang disetujui secara eksplisit. Jangan otomatis membuat milestone. Jangan fetch link atau membaca path filesystem arbitrer.

### Identitas & idempotency

- `source_key` adalah identifier stabil dari pengguna, misalnya `sipp-2.0-development-checklist`.
- Gunakan ID eksplisit item bila tersedia (contoh komentar `<!-- task-id: abc-001 -->` pada item); jika tidak ada, hash deterministik heading path + teks item yang dinormalisasi, tanpa status dan nomor baris.
- Simpan marker yang dihasilkan dan divalidasi server pada raw issue description, misalnya `<!-- gitlab-task-mcp:v1 source=<sha256-source> item=<sha256-item> -->`. Gunakan hex panjang tetap; marker tidak memuat credentials dan bukan bukti otorisasi. Verifikasi round-trip marker pada sandbox. Jangan percaya marker palsu dari konten input.
- Cocokkan source dan item pada project kanonik, dari issue opened dan closed seluruh halaman. Marker ganda, perubahan teks/status, item hilang atau item baru ambigu ditandai konflik, tidak ditimpa atau dihapus otomatis. ID fallback sama pada dua item juga konflik.
- Reimport identik: skip. Status berubah: review dan persetujuan eksplisit melalui update_issue; jangan menimpa perubahan independen.
- Jika issue baru harus closed, buat terlebih dahulu lalu close dan verifikasi hasilnya. Gagal close = partial.
- Eksekusi serial dalam sebuah proses, cek ulang marker sebelum membuat. Tanpa unique constraint di GitLab, impor lintas proses yang bersamaan tidak menjamin exactly-once; hindari impor bersamaan pada project/source yang sama.

### Preview dan eksekusi

Simpan plan sementara di memori proses, dengan ID acak, target kanonik, digest sumber dan item/action yang direncanakan. Tidak perlu persistent queue/database. Usulan batas sederhana: TTL 15 menit, maksimal 500 task/1 MiB input, maksimal 10 plan aktif. Tolak plan kedaluwarsa/terpakai; restart harus preview ulang. Jika kondisi berbeda, hentikan action terkait dan tampilkan konflik. Eksekusi hanya action yang telah disetujui.

Hasil: created, skipped, conflict, failed, partial, atau unknown outcome. Timeout write harus direkonsiliasi berdasarkan marker/status sebelum retry; jangan menghapus atau rollback issue yang telah dibuat secara otomatis. Jika close gagal, tampilkan kondisi aktual dan minta instruksi lanjutan.

Implementasi Tahap 4 memakai batas 15 menit/10 plan aktif/500 task/1 MiB input
di atas. `approved_item_ids` berisi ID hex dari preview, bukan nomor baris.
Plan menyimpan salinan internal target, instance, digest sumber, item, dan
tindakan metadata; perubahan objek output preview tidak mengubah plan internal.

`category_labels` berupa mapping heading path lengkap (` / `) ke daftar nama
existing atau objek `{name, color?}`. Mapping prefix diwariskan ke subkategori.
Label baru membutuhkan warna hex eksplisit dan action create pada preview;
tanpa warna, kandidat terkait konflik. Tidak ada warna/PIC/deadline/prioritas
default untuk task. Item tidak disetujui tidak dapat memicu pembuatan labelnya.

Seluruh halaman issue dibaca dengan `scope=all&state=all`; snapshot tidak lengkap
atau marker rusak tidak boleh menghasilkan create berdasarkan asumsi data kosong.
Rekonsiliasi create tak pasti memakai source/item marker. Ketidakpastian yang
belum terselesaikan disimpan dalam proses dan muncul sebagai konflik pada
preview berikutnya, sampai marker ditemukan; batas 5.000 identitas tak pasti
mencegah pertumbuhan memori tanpa batas. Tidak ada database tambahan.

`complete` pada preview menyatakan pembacaan GitLab lengkap, bukan bebas konflik.
Pada hasil impor, complete hanya true jika item terpilih selesai/dilewati dan
tidak ada konflik sumber yang belum selesai. Kegagalan parsial memuat hasil
tiap item dan error batch; item yang berhenti akibat izin/rate limit ditandai
belum dicoba. Marker round-trip dan reimport kemudian terverifikasi aktual pada
run production terbatas yang disetujui pengguna; hasil mock tetap dibedakan
dari bukti integrasi tersebut pada laporan aktual.

## 9. Progres dan Error Handling

Filter issue berdasarkan target project serta label/milestone/source marker. Dedup berdasarkan project ID + issue IID. Total semua issue relevan, closed dihitung selesai, opened belum selesai. Tampilkan closed/total × 100 persen satu angka desimal; jika nol atau tidak lengkap, progress_percent=null (N/A). Sertakan complete=false untuk hasil parsial. Jangan menjumlah kategori tumpang tindih.

Implementasi Tahap 5: `get_progress(project, labels?, milestone_id?, source_key?,
group_by="category")`. Nilai `group_by` disetujui pengguna: `category` (default)
memakai heading path lengkap dari envelope deskripsi impor Tahap 4; issue biasa
masuk `(tanpa heading)`. Pilihan `labels` mengelompokkan setiap label secara
independen, atau `(tanpa label)` bila kosong. Semua filter digabung dengan AND.
Kategori label dapat overlap, tetapi total dihitung dari issue unik.

Progress service memakai resolve project dan `GitLabClient.list_all` yang sudah
tersedia. GET issue memakai `scope=all&state=all`, `order_by=created_at&sort=asc`,
serta filter label jika ada. ID milestone dicocokkan lokal dengan
`issue.milestone.id`; parameter Issues API `milestone_id` adalah timebox string,
bukan filter ID numerik. Source dicocokkan dengan digest source_key pada marker
dan header sumber yang valid. Tidak ada filter menurut judul issue.

Output berisi scope kanonik, hitungan/progres, `categories` (hitungan dan
kelengkapan masing-masing), `excluded_issues`, serta error aman. Field optional
yang dibutuhkan filter/grouping harus hadir pada respons; field hilang tidak
dianggap kosong. Duplicate snapshot yang berbeda pada field relevan, metadata
sumber rusak, atau issue dari project lain dikecualikan; hasil menjadi
`INCOMPLETE`. Ketidakcocokan jumlah unik dengan `X-Total` juga dianggap tidak
lengkap. Error pagination/izin/timeout mempertahankan hitungan halaman berhasil.
Semua persentase null jika hasil tidak lengkap; hitungan parsial bukan total
final. Dua IID berbeda tetap dua issue meskipun judul/marker item sama.

Seluruh halaman tersedia bagi credential dibaca, tetapi offset pagination bukan
snapshot atomik dan tidak dapat menjamin mendeteksi seluruh perubahan bersamaan.
Tidak ada database, cache persisten, perubahan dependency, atau write.

Gunakan error code jelas seperti INVALID_INPUT, AUTH_FAILED, FORBIDDEN, NOT_FOUND, TIMEOUT, RATE_LIMITED, CONFLICT, PARTIAL, UNKNOWN_OUTCOME, dan INCOMPLETE. Sertakan pesan yang aman/orientasi tindakan; jangan mengeluarkan raw headers/credentials. 404 dapat berarti resource tidak dapat diakses. Uji seluruh kondisi dengan mock.

## 10. Tahapan Pengembangan

1. **Bootstrap dan MCP connectivity**: pyproject, lockfile, config, server stdio; discovery tools produksi dan check_connection.
2. **GitLab read-only**: client, project, issue dan metadata; verifikasi dua project yang berbeda. Tidak ada mutasi.
3. **GitLab write**: create/update issue termasuk status; permission, confirmation, pemeriksaan hasil pada sandbox.
4. **Checklist import**: parser, preview, identity marker, rekonsiliasi partial failure dan penanganan reimport.
5. **Progress monitoring**: scope, perhitungan, filter, pagination, data kosong/partial.
6. **Packaging & verifikasi**: instalasi lintas workspace, dokumentasi penggunaan, troubleshooting, seluruh test.

Gunakan data sintetis dan mock untuk unit tests; operasi aktual hanya sesuai izin dan persetujuan pengguna. Tidak ada fase/tutorial terpisah. Semua tahap dinyatakan selesai dengan bukti.

Review Tahap 6 mempertahankan stack/kontrak tool. Pembacaan seluruh halaman kini
memeriksa total yang diketahui antarhalaman dan jumlah hasil akhir; total
berubah/tidak cocok menghasilkan INCOMPLETE, dan importer menolak membentuk plan
dari snapshot tersebut. Parser menyelaraskan line map CommonMark untuk LF,
CRLF dan CR tanpa memecah rincian pada separator Unicode. Pemeriksaan credential
mencakup key dan value dictionary. Satu import tidak terpakai dihapus.

Packaging tetap memakai uv_build. Wheel hanya memuat runtime/metadata; sdist
menyertakan uv.lock, konfigurasi contoh/ignore, pin runtime, dokumentasi dan
test sintetis agar source dapat disiapkan/diuji kembali. File rahasia,
environment, tooling/cache dan Git dikecualikan. Tidak ada dependency tambahan.

## 11. Referensi Teknis dan Catatan

- MCP Python SDK: https://py.sdk.modelcontextprotocol.io/v2/
- GitLab Projects API: https://docs.gitlab.com/api/projects/
- GitLab Issues API: https://docs.gitlab.com/api/issues/
- GitLab Labels API: https://docs.gitlab.com/api/labels/
- GitLab Milestones API: https://docs.gitlab.com/api/milestones/
- GitLab Project Members API: https://docs.gitlab.com/api/project_members/
- uv: https://docs.astral.sh/uv/configuration/files/
- Codex MCP: https://developers.openai.com/learn/docs-mcp

Implementasi dan konfigurasi global telah diuji pada GitLab 19.2.0 melalui
runtime Codex dan dua workspace. Setelah review final, create/update/close/reopen,
impor/reimport, marker dan progres berisi juga diuji aktual pada run production
terbatas dengan persetujuan eksplisit. Proses MCP baru tetap menghasilkan dua
skip dari metadata GitLab. Batas desain/bukti per requirement tercatat pada
[laporan final](09-final-verification.md) dan
[laporan integrasi aktual](11-actual-integration-verification.md).
Perubahan data GitLab berikutnya tetap memerlukan persetujuan eksplisit;
default uji write adalah sandbox, pengecualian production hanya untuk run itu.
