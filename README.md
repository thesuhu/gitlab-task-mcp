# gitlab-task-mcp

[![CI](https://github.com/thesuhu/gitlab-task-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/thesuhu/gitlab-task-mcp/actions/workflows/ci.yml)

MCP Server lokal untuk GitLab Self-Managed, menggunakan Python 3.12+, uv,
official MCP Python SDK v2, dan transport stdio.

Implementasi mencakup konektivitas, read-only, write, checklist import, dan
progress monitoring. Packaging dan final review Tahap 6 telah dilakukan;
seluruh 13 tool diuji melalui MCP dengan mock. Read-only, preview, dan progres
telah diverifikasi pada dua project melalui konfigurasi global Codex dari dua
workspace terpisah. **Siap digunakan lokal pada konfigurasi/lingkup yang diuji.**
Create/update/close/reopen dan impor/reimport sintetis telah diverifikasi aktual
melalui MCP setelah persetujuan eksplisit untuk run production terbatas.
Write-04 dan import-06 selesai; setiap write berikutnya tetap memerlukan
persetujuan baru. Pengujian lanjutan ini memakai pengecualian production yang
disetujui pengguna, bukan sandbox.

Tidak membutuhkan frontend, database, atau akses administrator GitLab. Target
project selalu eksplisit; tidak ada project aktif yang mengikuti workspace.

## Instalasi

Prasyarat: Python 3.12+, uv, akses jaringan ke REST API v4 instance GitLab yang
diizinkan, dan MCP Client yang mendukung stdio. Gunakan checkout/salinan project
yang memuat `pyproject.toml` dan `uv.lock`. Tidak perlu Node.js atau MCP Inspector.

Jalankan dari direktori project menggunakan Python dan uv yang tersedia:

```sh
uv sync --locked
```

Runtime yang diverifikasi pada bootstrap adalah Python 3.14.6 (macOS arm64),
dicatat pada `.python-version`. Batas minimum paket adalah Python 3.12;
verifikasi CI lokal berikutnya juga lulus pada Python 3.12.16 dan 3.13.18 di
macOS arm64. Instalasi source default mengikuti `.python-version` dan `uv.lock`;
matriks CI memilih interpreter secara eksplisit.

Untuk penggunaan tanpa dependency pengujian, gunakan `uv sync --locked --no-dev`.
Gunakan `uv run --locked --no-dev --project /ABSOLUTE/PATH/TO/gitlab-task-mcp
--env-file /ABSOLUTE/PATH/TO/gitlab-task-mcp/.env gitlab-task-mcp` pada konfigurasi
client produksi; pertahankan path absolut. Checkout harus tetap tersedia selama
client menggunakan mode ini. Mode pengembangan/global yang diuji di bawah
tetap memakai environment beserta dependency pengujian yang sudah disiapkan.

Pada environment pengembangan saat ini, uv 0.14.0 terpasang terisolasi pada
`.tools/uv/bin/uv`, sehingga perintah ekuivalennya:

```sh
.tools/uv/bin/uv sync --locked --cache-dir .uv-cache
```

Jika uv belum tersedia pada instalasi lain, gunakan metode pada
[dokumentasi instalasi uv](https://docs.astral.sh/uv/getting-started/installation/).
Alternatif instalasi terisolasi yang digunakan saat bootstrap:

```sh
python3.14 -m venv .tools/uv
.tools/uv/bin/python -m pip install uv==0.14.0
```

### Instalasi dari GitHub Release

Wheel dan sdist tersedia sebagai assets setelah workflow release berhasil.
Unduh dari [GitHub Releases](https://github.com/thesuhu/gitlab-task-mcp/releases),
lalu pasang salah satunya dengan uv. Contoh untuk versi metadata saat ini:

```sh
uv tool install --python 3.14 /ABSOLUTE/PATH/TO/gitlab_task_mcp-0.1.0-py3-none-any.whl
uv tool dir --bin
```

Sdist dapat dipasang dengan perintah yang sama menggunakan file `.tar.gz`.
Gunakan path absolut executable `gitlab-task-mcp` dari direktori bin tersebut
pada MCP Client. Untuk memuat file secret melalui uv tanpa checkout project:

```toml
[mcp_servers.gitlab_task_mcp]
command = "/ABSOLUTE/PATH/TO/uv"
args = ["run", "--no-project", "--env-file", "/ABSOLUTE/PATH/TO/.env", "/ABSOLUTE/PATH/TO/gitlab-task-mcp"]
```

Versi pada nama file mengikuti release yang dipilih. Instalasi wheel/sdist
memakai batas dependency pada metadata; gunakan checkout dan `uv sync --locked`
jika membutuhkan seluruh dependency persis sesuai `uv.lock`. Server tetap
membaca credential dari environment, tanpa token pada konfigurasi TOML.

## Konfigurasi GitLab

```sh
cp .env.example .env
chmod 600 .env
```

Isi `.env` melalui editor lokal yang diizinkan. Jangan kirim token melalui chat,
parameter tool, command line, atau konfigurasi Codex. File ini diabaikan Git.
Server membaca environment proses; pemuatan `.env` dilakukan oleh uv melalui
`--env-file`, bukan oleh aplikasi.

`GITLAB_BASE_URL` menunjuk root instance beserta prefix instalasi yang sah,
tanpa path project, akhiran `.git`, atau `/api/v4` (ditambahkan server).
Untuk pembacaan saja, gunakan scope `read_api`. Write membutuhkan scope `api`
dan izin project yang sesuai. Batasi cakupan akun/group/project dan masa berlaku
credential sesuai kebutuhan; scope repository saja tidak menggantikan akses
API. Tidak perlu `sudo` atau `admin_mode`. Lihat
[scope token GitLab](https://docs.gitlab.com/security/tokens/access_token_scopes/).
Izin/scope credential aktual tidak diubah oleh server atau pengujian ini.

| Environment | Keterangan |
| --- | --- |
| `GITLAB_BASE_URL` | URL instance yang diizinkan; HTTPS default, tanpa credential/query/fragment. Prefix path instance dipertahankan. |
| `GITLAB_TOKEN` | Credential dari environment/secret lokal dengan izin minimum sesuai endpoint yang digunakan. Write memerlukan izin membuat/memperbarui issue pada target. |
| `GITLAB_ALLOW_HTTP` | Default `false`. Gunakan `true` hanya setelah persetujuan eksplisit untuk HTTP pada instance terkonfigurasi. |
| `GITLAB_TIMEOUT_SECONDS` | Timeout connect/read/write/pool dalam detik; nilai positif dan finite, default 30. |
| `LOG_LEVEL` | DEBUG, INFO, WARNING, ERROR, atau CRITICAL; default INFO. |

Verifikasi TLS pada HTTPS selalu aktif. HTTP dengan opt-in tidak mengenkripsi
credential selama transit; pengecualian untuk instance saat ini telah disetujui
pengguna. Redirect tidak diikuti. `check_connection` tidak melakukan retry;
tool read-only lainnya memakai retry terbatas sebagaimana dijelaskan di bawah.
Untuk CA internal, gunakan trust store/environment CA yang diizinkan
sesuai [dokumentasi HTTPX](https://www.python-httpx.org/advanced/ssl/);
izinkan variabel CA yang diperlukan pada MCP Client. Jangan menonaktifkan TLS.

## Konfigurasi global Codex

Entri berikut sudah ditambahkan pada `~/.codex/config.toml` di mesin bootstrap:

```toml
[mcp_servers.gitlab_task_mcp]
command = "/Users/thesuhu/Repos/GitHub/gitlab-task-mcp/.tools/uv/bin/uv"
args = ["--cache-dir", "/Users/thesuhu/Repos/GitHub/gitlab-task-mcp/.uv-cache", "run", "--project", "/Users/thesuhu/Repos/GitHub/gitlab-task-mcp", "--locked", "--offline", "--env-file", "/Users/thesuhu/Repos/GitHub/gitlab-task-mcp/.env", "gitlab-task-mcp"]
env_vars = ["GITLAB_BASE_URL", "GITLAB_TOKEN", "GITLAB_TIMEOUT_SECONDS", "LOG_LEVEL", "GITLAB_ALLOW_HTTP"]
```

Sesuaikan seluruh path absolut untuk instalasi lain. `--offline` mengandalkan
environment/cache yang sudah disiapkan oleh `uv sync --locked`.

Konfigurasi ini memuat `.env` melalui path absolut; isi secret tidak disalin ke
TOML. Jika seluruh variabel sudah disediakan melalui environment Codex, hapus
dua argumen `"--env-file", "/ABSOLUTE/PATH/TO/.env"`. Variabel environment proses
yang sudah tersedia memiliki prioritas terhadap file environment uv.

Setelah perubahan, restart Codex Extension melalui menu MCP servers. Penyimpanan
global dan pemakaian bersama oleh Codex CLI/IDE dijelaskan pada
[dokumentasi MCP Codex](https://learn.chatgpt.com/docs/extend/mcp?surface=cli).
Discovery dan `check_connection` ke GitLab aktual sudah diverifikasi melalui
runtime Codex bawaan extension. Aktivasi ulang pada UI VS Code belum diuji manual.

Konfigurasi global yang sama telah diuji tanpa diubah dari dua direktori
workspace terpisah: discovery 13 tool dan pemanggilan ke dua project berhasil.
Konfigurasi server tetap menunjuk instalasi/secret yang sama; pergantian
workspace tidak mengganti target GitLab atau project secara otomatis.

## Tool yang tersedia

| Tool | Akses | Fungsi |
| --- | --- | --- |
| `check_connection` | Read-only | Autentikasi dan identitas akun terbatas. |
| `list_projects` | Read-only | Pencarian project yang dapat dipilih. |
| `get_project` | Read-only | Resolve ID/path ke project kanonik. |
| `list_issues` | Read-only | Issue dengan filter dan pagination. |
| `get_issue` | Read-only | Detail issue menurut IID lokal project. |
| `list_labels` | Read-only | Seluruh label yang tersedia. |
| `list_milestones` | Read-only | Seluruh milestone project. |
| `list_project_members` | Read-only | Seluruh anggota, termasuk inherited. |
| `create_issue` | Write | Membuat issue setelah persetujuan. |
| `update_issue` | Write | Mengubah field yang diminta, termasuk close/reopen. |
| `preview_checklist_import` | Read-only | Parse, periksa konflik, dan susun plan impor. |
| `import_checklist` | Write | Eksekusi plan/subset yang telah disetujui. |
| `get_progress` | Read-only | Agregasi progres seluruh issue yang relevan. |

`check_connection` tidak menerima parameter dan hanya melakukan `GET /api/v4/user`
pada instance terkonfigurasi. Respons sukses berisi `authenticated=true` dan
`user` dengan `id`, `username`, serta `name`. Email dan field sensitif dari
respons GitLab tidak diteruskan.

Kegagalan menghasilkan `authenticated=false`, `user=null`, dan `error` berisi
`code` serta pesan aman. MCP `isError=true` menandai kegagalan. stdout khusus
protokol MCP; diagnostik berada di stderr. Discovery tidak memerlukan credential;
konfigurasi divalidasi saat tool dipanggil.

Contoh permintaan kepada client: “Panggil `check_connection` untuk memeriksa
autentikasi GitLab yang dikonfigurasi.” Respons sukses pada mock bukan bukti
koneksi GitLab nyata.

Tujuh tool Tahap 2 yang tersedia:

| Tool | Input | Output utama |
| --- | --- | --- |
| `list_projects` | `search?`, `page=1`, `per_page=20` | `items` berisi ID, `path_with_namespace`, `web_url`; hanya project keanggotaan akun. |
| `get_project` | `project` | `project` dengan identitas kanonik. |
| `list_issues` | `project`, `state=all`, `labels?`, `milestone?`, `search?`, `page=1`, `per_page=20` | `project`, `items` issue dan pagination. |
| `get_issue` | `project`, `issue_iid` | `project` dan `issue` dengan IID/status/deskripsi/metadata yang relevan. |
| `list_labels` | `project` | `project` dan `items` label, seluruh halaman. |
| `list_milestones` | `project` | `project` dan `items` milestone project, seluruh halaman. |
| `list_project_members` | `project` | `project` dan `items` anggota termasuk inherited; hanya ID, username, nama. |

`project` wajib berupa ID positif atau namespace/path lengkap tanpa URL dan tanpa
encoding manual. String ID numerik juga diterima. Tidak ada project aktif global.
`issue_iid` adalah nomor lokal issue dalam project, bukan ID global GitLab.
`page` positif dan `per_page` antara 1–100. `state` menerima `all`, `opened`,
atau `closed`. `labels` berupa daftar nama, harus cocok seluruhnya (AND), tanpa
koma dalam satu nama. Filter khusus `["None"]` dan `["Any"]` dipakai sendiri.
`milestone` berupa judul milestone; nilai khusus `None`/`Any` mengikuti API
GitLab. `search` mencari judul/deskripsi issue atau project sesuai endpoint.

Daftar mengembalikan `pagination` dengan `page`, `per_page`, `next_page`, serta
`total`/`total_pages` bila tersedia. `complete=true` berarti seluruh koleksi untuk
filter tersebut terdapat dalam hasil. Pada tool per halaman, hanya halaman 1
tanpa kelanjutan yang lengkap; hasil halaman berikutnya tetap `complete=false`
karena tidak memuat halaman sebelumnya. Ikuti `next_page` untuk mengambil halaman
lain. Tool metadata menggabungkan seluruh halaman secara otomatis.

Jika halaman lanjutan metadata gagal, hasil yang sudah diperoleh dipertahankan,
`complete=false`, `error` menjelaskan penyebab, dan MCP `isError=true`. Total tidak
direka ketika API tidak menyediakannya. Pagination memprioritaskan `X-Next-Page`;
`Link` hanya fallback dengan validasi origin/path. Request halaman berikutnya
selalu dibangun ulang pada endpoint/filter semula, tanpa mengikuti URL `Link`.

Pembacaan seluruh halaman memeriksa konsistensi `X-Total` antarhalaman dan
kecocokannya dengan jumlah hasil. Jika tidak cocok, hasil `INCOMPLETE`
mempertahankan data teramati; preview/impor tidak mengasumsikannya sebagai
koleksi kosong. Header total yang tidak tersedia tidak direka.

GET memakai retry maksimal dua kali untuk timeout/kegagalan
transport serta HTTP 429/502/503/504, dengan backoff 0,5 dan 1 detik bila tidak ada
`Retry-After`. Header tersebut menerima detik atau HTTP-date. Jika waktu tunggu
melebihi 5 detik, error dikembalikan beserta `retry_after_seconds` tanpa retry dini.
401/403/404 serta input/response tidak valid tidak diulang otomatis.

Contoh pemakaian: minta client memilih project melalui `list_projects`, resolve
identitasnya dengan `get_project`, lalu panggil `list_issues` dengan target
tersebut dan filter `state=opened`. Saat berpindah project, selalu kirim target
baru pada setiap panggilan.

## Alur penggunaan

1. Panggil `check_connection`, lalu cari target melalui `list_projects`.
   Resolve pilihan dengan `get_project`; gunakan ID/path yang telah ditinjau
   pada setiap panggilan berikutnya.
2. Baca `list_issues` dan metadata yang diperlukan. Contoh permintaan client:
   “Pada project yang dipilih, tampilkan issue opened berlabel backend dan
   ikuti next_page sampai selesai.” Saat berpindah project, kirim target baru.
3. Untuk monitoring, minta `get_progress` pada target tersebut, dengan label,
   milestone ID, atau source_key bila diperlukan. Nilai null berarti N/A;
   periksa `complete` dan `error` sebelum menggunakan hitungan.
4. Untuk migrasi, minta client membaca checklist lokal sebagai **data**, lalu
   mengirim isi ke `preview_checklist_import` dengan source_key stabil.
   Server tidak membaca path file. Tinjau target, kandidat, konflik, status,
   label baru dan milestone pada preview sebelum menyetujui impor.
5. Setelah pengguna menyetujui plan/subset secara eksplisit, client boleh
   memanggil `import_checklist` pada plan yang sama dengan `confirmed=true`.
   Periksa hasil tiap item; jika plan kedaluwarsa/restart, buat preview baru.
6. Untuk perubahan issue, tinjau `get_issue`, nyatakan field yang disetujui,
   lalu gunakan `update_issue`. Contoh: menutup issue hanya mengirim
   `changes={"state":"closed"}`. Verifikasi output `verified` dan hasil aktual;
   jangan retry write yang belum pasti atau menimpa konflik otomatis.

Issue Board GitLab yang sudah tersedia dapat dipakai sebagai tampilan task
dengan label/status yang sama. Server tidak membuat board atau frontend.

## Tool write dan persetujuan

`create_issue` dan `update_issue` membutuhkan `confirmed=true` setelah pengguna
menyetujui target dan perubahan. Default `false`; penolakan dilakukan sebelum
request GitLab. Anotasi MCP menandai keduanya sebagai write. Flag ini pengaman
workflow, bukan bukti bahwa persetujuan manusia benar-benar telah diberikan;
gunakan approval pada MCP Client jika tersedia.

| Tool | Input |
| --- | --- |
| `create_issue` | `project`, `title`, `description?`, `labels?`, `milestone_id?`, `assignee_ids?`, `due_date?`, `confirmed=false` |
| `update_issue` | `project`, `issue_iid`, `changes`, `confirmed=false` |

`changes` menerima hanya `title`, `description`, `labels`, `milestone_id`,
`assignee_ids`, `due_date`, dan `state`. Field yang tidak dikirim tidak dimasukkan
ke PUT. Objek kosong, field lain, ID nonpositif, tanggal selain `YYYY-MM-DD`,
serta title kosong ditolak. Deskripsi maksimal 1.048.576 karakter.

`labels` merupakan penggantian daftar secara eksplisit; hanya label existing
target yang diterima. `labels=[]` menghapus seluruh label. `assignee_ids=[]`
menghapus assignee; ID positif harus anggota project. `milestone_id` harus ID
existing dari metadata milestone project; `null` menghapus milestone pada update.
`due_date=null` dan `description=null` mengosongkan field tersebut pada update.
Title/state/labels/assignee_ids tidak menerima null dalam `changes`.

`changes.state=closed` dipetakan ke `state_event=close`; `opened` ke `reopen`.
Tidak ada tool close/reopen terpisah. Jika seluruh nilai yang diminta sudah sama,
hasil `unchanged` terverifikasi dikembalikan tanpa PUT.

Setiap write memvalidasi project/metadata lalu membaca ulang issue melalui GET.
Snapshot harus lengkap; field yang tidak hadir tidak diasumsikan kosong. Hasil
berisi `project`, `issue` bila terbaca, `issue_iid`, `outcome`, `verified`,
`write_attempted`, `reconciled`, `unverified_fields`, dan `unexpected_changes`.
`verified=true` hanya jika field yang diminta sesuai dan field editable lainnya
tetap sama. Nilai outcome: `created`, `updated`, `unchanged`, `failed`, `partial`,
atau `unknown`. Timestamp dan efek otomatis GitLab tidak diperlakukan sebagai
field yang dikirim pengguna.

POST/PUT dikirim sekali, tanpa retry otomatis, termasuk 429/5xx. Timeout update
direkonsiliasi dengan GET pada project/IID yang sama. Create yang kehilangan
respons sebelum IID diketahui menghasilkan `UNKNOWN_OUTCOME`; jangan membuat
ulang sebelum memeriksa hasil aktual secara read-only. Judul bukan identitas
unik dan tidak dipakai sebagai bukti deduplikasi. Tidak ada jaminan exactly-once
lintas pemanggilan/proses pada Tahap 3.

Jika read-back gagal atau respons create tidak menyediakan identitas yang valid,
hasil tetap `unknown`, bukan dianggap aman diulang. Ketidaksesuaian setelah
respons sukses menghasilkan `partial`; hasil aktual disertakan bila terbaca.
Tidak ada retry atau rollback otomatis yang menimpa perubahan independen.
Validasi dan read-back berbasis snapshot, bukan transaksi atomik terhadap
perubahan bersamaan pada GitLab.

## Checklist import

`preview_checklist_import(project, source_key, markdown_content, milestone_id?,
category_labels?)` menerima isi Markdown dari client. Server tidak membaca path
filesystem atau URL sumber. `source_key` harus stabil saat reimport, meskipun
nama file atau isi checklist berubah. Preview hanya melakukan GET GitLab.

Parser memakai `markdown-it-py` 4.4.0: heading/subheading menjadi kategori,
`[ ]` menjadi opened, `[x]`/`[X]` menjadi closed. Catatan, Markdown lengkap,
tautan/reference link, dan konteks parent task dipertahankan dalam deskripsi.
List non-checklist dan checkbox di code block tidak menjadi issue. Judul panjang
dipendekkan untuk tampilan; teks task lengkap tetap ada pada deskripsi.

Identitas memakai `<!-- task-id: id-stabil -->` jika tersedia, atau SHA-256 dari
heading path dan isi task yang dinormalisasi tanpa status/nomor baris. Marker
server berisi digest sumber dan item pada raw issue description. Marker bukan
bukti otorisasi; input tidak boleh menyisipkan marker `gitlab-task-mcp` sendiri.
ID eksplisit direkomendasikan untuk task yang teks atau kategorinya dapat berubah.

Preview membaca seluruh halaman issue opened dan closed, lalu mengembalikan
`items` berisi identitas, kategori, status, rincian, label/milestone yang dipilih,
dan action `create`, `skip`, atau `conflict`. Jumlah opened/closed berasal dari
checkbox input. Tidak ada penghitungan progres GitLab pada tahap ini.
Reimport identik menjadi skip. Perubahan teks/status existing, marker ganda,
ID input ganda, item sumber hilang, atau perubahan fallback yang ambigu ditandai
konflik; tidak ada overwrite, penutupan issue existing, atau penghapusan otomatis.
Issue lama tanpa marker tidak dianggap sama hanya karena judulnya sama.

Kategori selalu disimpan dalam deskripsi. Mapping opsional `category_labels`
memakai heading path lengkap dipisahkan ` / `; mapping prefix juga berlaku pada
subkategori. Setiap nilai adalah daftar nama label existing atau objek
`{"name": "nama-label", "color": "#112233"}`. Label baru wajib warna eksplisit
dan action create-nya dicantumkan dalam preview. Contoh bentuk mapping:

```json
{"Proyek / Backend": ["existing-label", {"name": "new-label", "color": "#112233"}]}
```

Tidak ada warna, PIC, due date, atau prioritas yang ditebak. Milestone harus
existing; tidak ada pembuatan milestone. Label baru hanya dieksekusi jika
dibutuhkan oleh item yang disetujui dalam plan yang sama.

`import_checklist(plan_id, confirmed=false, approved_item_ids?)` menjalankan plan
yang sudah dipreview dan disetujui pengguna. Tanpa daftar ID, seluruh item dalam
plan dipilih; daftar ID membatasi subset. Setujui pula tindakan label baru yang
terkait dengan subset tersebut. Target, sumber, isi, dan metadata tidak dapat
diganti pada eksekusi. Plan sekali pakai, TTL 15 menit, maksimal 10 plan aktif;
restart proses membutuhkan preview ulang. Input maksimal 1 MiB/500 task.

Eksekusi serial dalam satu proses dan memeriksa marker lagi sebelum create.
Issue baru yang harus closed dibuat opened dahulu, lalu ditutup dan diverifikasi.
Existing issue tidak diselaraskan ulang dengan status Markdown; gunakan
`update_issue` setelah persetujuan terpisah untuk perubahan status existing.
Hasil per item: `created`, `skipped`, `conflict`, `failed`, `partial`, atau `unknown`,
beserta IID/URL/status jika diketahui. Plan tetap terpakai setelah kegagalan;
tinjau hasil sebelum membuat preview baru. Tidak ada rollback atau retry POST buta.

Timeout create direkonsiliasi lewat marker, bukan judul. Jika marker belum
ditemukan atau data belum lengkap, hasil tetap unknown. Dalam proses yang sama,
outcome create yang belum pasti memblokir create baru untuk identitas tersebut
sampai marker ditemukan. Restart bukan bukti aman untuk retry. Impor bersamaan
lintas proses tidak menjamin exactly-once karena GitLab tidak memberi unique
constraint untuk marker. Hindari impor bersamaan pada project/source yang sama.

Pengujian file pengguna melalui preview telah menemukan 74 task (30 opened,
44 closed), dengan 74 kandidat create dan tanpa konflik. **File pengguna ini
belum diimpor.** Fixture sintetis dua task telah diimpor/reimport secara aktual
setelah persetujuan terpisah. Plan verifikasi yang prosesnya ditutup tidak
dapat dipakai lagi; lakukan preview baru sebelum meminta persetujuan impor.

## Progress monitoring

`get_progress(project, labels?, milestone_id?, source_key?, group_by="category")`
membaca seluruh halaman issue opened dan closed. Project wajib eksplisit;
filter opsional digabung dengan AND. Label mengikuti kontrak `list_issues`,
termasuk `["Any"]` dan `["None"]`. `milestone_id` adalah ID numerik positif
(bukan judul); pencocokan dilakukan dari metadata issue, karena parameter
`milestone_id` Issues API memakai nilai timebox. ID yang tidak cocok
menghasilkan scope kosong. `source_key` dicocokkan dengan marker identitas
Tahap 4 dan header sumber yang valid, bukan judul/deskripsi bebas.

Output menyertakan `project`, `scope` kanonik, `total`, `opened`, `closed`,
`progress_percent`, `complete`, `categories`, `excluded_issues`, dan `error`.
Persentase berbobot sama, `closed / total * 100`, dibulatkan satu desimal.
Total nol menghasilkan `null` (N/A). Data parsial/tidak lengkap juga menghasilkan
`null`, termasuk persentase setiap kategori; hitungan yang tersedia tetap
disertakan sebagai hitungan terverifikasi yang teramati, bukan total final.

- `group_by="category"` (default): heading path lengkap dari metadata impor;
  issue biasa masuk `(tanpa heading)`. Label tidak ditebak sebagai heading.
- `group_by="labels"`: setiap nama label menjadi kelompok; issue tanpa label
  masuk `(tanpa label)`. Issue dengan beberapa label dihitung sekali pada tiap
  kelompok, dan sekali pada total. Jangan menjumlahkan total kategori.

Deduplikasi memakai project ID + issue IID, bukan judul atau ID item impor.
Snapshot ganda yang berbeda pada field relevan, project yang tidak cocok, field
yang diperlukan tetapi hilang, atau marker/header sumber ambigu menyebabkan
issue tersebut dikecualikan (`excluded_issues`) dan hasil tidak lengkap.
Ketidakcocokan jumlah issue unik dengan `X-Total` juga meniadakan persentase.
Kegagalan halaman lanjutan mempertahankan hitungan halaman yang telah terbaca
beserta error aman. Tidak ada cache persisten atau database tambahan.

Contoh permintaan client: “Tampilkan progres project yang telah dipilih,
dengan source_key `02-checklist-pengembangan`.” Gunakan `group_by="labels"`
untuk melihat kelompok label. Progres berasal dari status GitLab saat dibaca,
bukan checkbox pada file yang baru dipreview. Koleksi kosong/N/A diverifikasi
pada Tahap 5. Pada uji lanjutan, source_key `mcp-acceptance-a984780a6549`
terverifikasi berisi 2 task, 1 closed, progres 50%, complete=true. Sebanyak
74 kandidat preview file pengguna Tahap 4 belum menjadi issue GitLab.

Snapshot antarhalaman bukan transaksi atomik; perubahan bersamaan dapat
mengubah hasil. `complete=true` menyatakan pembacaan seluruh halaman yang
tersedia bagi credential serta validasi yang berhasil, bukan akses ke issue
yang tidak diizinkan atau jaminan snapshot pada satu waktu.

## Troubleshooting

| Error | Tindakan |
| --- | --- |
| `CONFIG_ERROR` | Periksa nama environment yang disebut dan pemuatan file secret. |
| `AUTH_FAILED` / `FORBIDDEN` | Periksa masa berlaku dan izin credential secara lokal. |
| `NOT_FOUND` / `REDIRECT_REFUSED` | Periksa URL instance dan prefix instalasi. 404 juga dapat berarti akses ditolak. |
| `TIMEOUT` / `CONNECTION_FAILED` | Periksa jaringan, DNS, sertifikat TLS, dan timeout. |
| `RATE_LIMITED` | Ikuti `retry_after_seconds` jika tersedia; jangan retry dini atau berulang tanpa batas. |
| `INVALID_INPUT` | Periksa ID/path, IID, pagination, dan filter sesuai kontrak tool. |
| `INVALID_RESPONSE` / `GITLAB_ERROR` | Periksa layanan API instance; raw response tidak ditampilkan. |
| `INTERNAL_ERROR` | Periksa instalasi dan jalankan pengujian lokal; raw exception tidak ditampilkan. |
| `CONFIRMATION_REQUIRED` | Tinjau target dan perubahan, minta persetujuan pengguna, baru gunakan `confirmed=true`. |
| `CONFLICT` | Baca ulang issue dan tinjau konflik sebelum meminta persetujuan baru. |
| `PARTIAL` / `UNKNOWN_OUTCOME` | Periksa hasil aktual dan field yang belum terverifikasi; jangan retry create/write secara buta. |
| `INCOMPLETE` | Hitungan progres belum lengkap; tinjau metadata/snapshot dan ulangi read setelah penyebab diselesaikan. Persentase tetap N/A. |

Jika server tidak muncul, periksa path absolut executable/project/secret pada
config global, jalankan `uv sync --locked`, lalu restart server melalui client.
Jangan mencetak `.env` untuk diagnosis. Opsi `--offline` hanya dapat digunakan
setelah seluruh dependency tersedia di environment/cache; instalasi bersih
memerlukan akses registry bila cache belum lengkap. Setelah credential diubah,
restart proses MCP agar environment baru terbaca; periksa juga environment
client yang dapat mengalahkan nilai file `.env`.

Menjalankan entry point di terminal tanpa MCP Client dapat menunggu pesan pada
stdin. Gunakan discovery/tools pada client untuk memverifikasi; jangan
menambahkan print ke stdout atau menganggap tidak adanya banner sebagai error.

## Pengujian

```sh
.tools/uv/bin/uv run --locked --offline --cache-dir .uv-cache pytest -q
.tools/uv/bin/uv lock --check --offline --cache-dir .uv-cache
.tools/uv/bin/uv pip check --cache-dir .uv-cache
.tools/uv/bin/uv build --offline --cache-dir .uv-cache
```

Test otomatis menggunakan data sintetis dan mock, termasuk subprocess stdio
untuk entry point paket dan modul pada protokol MCP modern/legacy. Tidak ada test
otomatis yang memanggil GitLab nyata. Verifikasi manual read-only melalui
konfigurasi global Codex telah dilakukan terhadap dua project berbeda.

Bukti preflight, versi dependency, hasil verifikasi Codex, dan pekerjaan terbuka
dicatat pada [laporan bootstrap](docs/04-bootstrap-verification.md) dan
[laporan read-only](docs/05-readonly-verification.md). Pada saat laporan tersebut
dibuat, kedua project belum memiliki issue/milestone. Detail issue dan progres
berisi kemudian diverifikasi aktual melalui tiga issue uji yang disetujui;
milestone nonkosong tetap diuji melalui mock.

Implementasi write, batasan rekonsiliasi, dan rencana persetujuan sandbox dicatat
pada [laporan Tahap 3](docs/06-write-verification.md). Parser, impor, dan hasil
preview file pengguna dicatat pada [laporan Tahap 4](docs/07-import-verification.md).
Agregasi progres, mock, dan perbandingan read-only sandbox dicatat pada
[laporan Tahap 5](docs/08-progress-verification.md).

## Packaging dan status acceptance

`uv build` menghasilkan wheel dan sdist lokal pada `dist/`; ini tidak melakukan
publish/release. Sdist menyertakan lockfile, pin runtime, konfigurasi contoh,
dokumentasi dan test sintetis; wheel memuat runtime/metadata saja.
Pada verifikasi Tahap 6, kedua arsip dipasang pada environment bersih memakai
dependency versi `uv.lock`, lalu masing-masing lulus **442 test**. Suite yang
sama juga lulus pada environment pengembangan (442 test unik, bukan 1.326 test
berbeda). Workflow seluruh 13 tool diuji pada MCP modern/legacy, termasuk
subprocess stdio dengan API mock. Arsip diperiksa tanpa credential, `.env`,
tooling, cache atau salinan checklist pengguna.

| Komponen | Lingkup yang diverifikasi |
| --- | --- |
| Runtime | Python 3.12.16, 3.13.18 dan 3.14.6 pada macOS arm64; matriks Ubuntu 24.04 disiapkan di GitHub Actions. |
| Tooling/client | uv 0.14.0, MCP SDK 2.4.0, Codex CLI 0.179.0-alpha.5.1. |
| Dependency langsung | httpx 0.29.0, Pydantic 2.14.4, markdown-it-py 4.4.0; pytest 9.2.0 hanya untuk pengujian. |
| GitLab aktual | Dua project read-only, ID/path, metadata, preview, progres kosong/berisi; versi instance dicatat dalam laporan final. |
| Write/impor berisi data | Create/update/close/reopen, impor/reimport dan konflik preview aktual pada run production terbatas yang disetujui; metadata berisi/partial failure tetap mock. |

Write-04 dan import-06 selesai: issue uji #1 closed, #2 opened, #3 closed pada
project yang disetujui. Reimport dua skip tanpa duplikasi; proses MCP baru
tetap mendeteksi identitas GitLab, progres sumber 50% dan project 66,7%.
Pengujian metadata berisi, banyak halaman dan partial failure tetap menggunakan
mock; tidak ada fault injection pada production. Tidak ada jaminan exactly-once
impor lintas proses, snapshot atomik, atau pembuktian persetujuan manusia oleh
flag `confirmed` sendiri. Interaksi UI VS Code serta OS/runtime di luar lingkup
verifikasi tersebut belum diuji.
URL internal dan token tidak disertakan dalam laporan.

Matriks FR-01–FR-13/NFR-01–NFR-08, perubahan review, dan bukti akhir tersedia pada
[laporan Tahap 6](docs/09-final-verification.md) dan
[laporan integrasi aktual](docs/11-actual-integration-verification.md).
Tidak ada commit, push, publish, deployment atau perubahan issue existing.
Write aktual dibatasi ke tiga issue sintetis dan update yang telah disetujui;
tidak ada izin umum mengulang run atau mengimpor checklist pengguna.

## GitHub Actions dan release

[CI](.github/workflows/ci.yml) berjalan pada push dan pull request dengan matriks
Python **3.12, 3.13, dan 3.14** di Ubuntu 24.04. Official `astral-sh/setup-uv`
memasang uv 0.14.0 dan memilih interpreter tiap job, mengalahkan pin lokal
`.python-version`. Setiap job memasang dependency dengan `uv sync --locked`,
menjalankan seluruh automated test menggunakan mock, membangun wheel/sdist,
dan memverifikasi instalasi kedua artefak melalui discovery/workflow MCP mock.
Distribusi Python 3.14 disimpan sebagai artifact `ci-dist` selama tujuh hari.

Kedua workflow memasok input `checksum` SHA-256 untuk arsip
`uv-x86_64-unknown-linux-gnu.tar.gz` dari [rilis resmi uv 0.14.0](https://github.com/astral-sh/uv/releases/tag/0.14.0),
karena pin `setup-uv` belum menyertakan checksum versi tersebut.
`require-checksums: true` tetap aktif. Saat versi uv atau arsitektur runner
berubah, sesuaikan checksum dengan arsip target.

[Pemeriksaan distribusi](tests/verify_distribution.py) mencocokkan nama/versi,
Requires-Python, entry point, source runtime dan lockfile. Arsip dengan path
rahasia/cache, traversal, symlink atau credential pada `.env.example` ditolak.
Workflow tidak memuat `.env`, tidak memakai secret GitLab, dan tidak menjalankan
harness integrasi GitLab aktual. Actions dipin ke commit SHA rilis stabil;
tidak ada dependency aplikasi tambahan.

[Release](.github/workflows/release.yml) dipicu hanya oleh push tag `v*`:

1. Perbarui `[project].version` pada `pyproject.toml` dan sinkronkan `uv.lock`
   menggunakan `uv lock`. Review perubahan dan pastikan CI lulus.
2. Tag harus persis `v` diikuti versi package, misalnya `v0.1.0` untuk metadata
   `0.1.0`. Validasi lokal sebelum meminta persetujuan tag:

   ```sh
   uv build --no-sources
   uv run --locked python tests/verify_distribution.py --tag v0.1.0
   ```

3. Setelah commit/push serta pembuatan/push tag disetujui maintainer, buat tag
   pada commit yang hendak dirilis dan push tag tersebut. Menyusun workflow
   ini tidak membuat tag atau mempublikasikan release.
4. Workflow mengulang pengujian dan verifikasi distribusi pada ketiga versi
   Python. Ketidaksesuaian tag dengan metadata project/wheel/sdist menggagalkan
   release. Hanya setelah semua job lulus, job publish mengunduh artifact
   Python 3.14 yang sudah diuji dan mengunggah wheel/sdist ke GitHub Release.

CI dan job verifikasi release hanya memiliki `contents: read`. Hanya job
publish memiliki `contents: write`; job tersebut tidak checkout/menjalankan
source aplikasi. GitHub CLI memakai token otomatis GitHub hanya pada langkah
publikasi, dengan `--verify-tag`, sehingga tag harus sudah ada. Release yang
sudah ada tidak ditimpa otomatis. Tidak ada publish ke PyPI, PAT tambahan,
credential GitLab, atau pengujian terhadap GitLab aktual.

Badge mengikuti hasil eksekusi workflow CI di GitHub. Release/tag belum dibuat
dalam pengerjaan konfigurasi CI ini.

Validasi lokal konfigurasi CI: **460 test lulus pada masing-masing Python
3.12.16, 3.13.18 dan 3.14.6**, termasuk 18 kasus pemeriksaan distribusi. Setiap
runtime juga lulus 13 test MCP setelah pemasangan wheel dan 13 setelah sdist
(subset suite yang sama). Kedua workflow lolos actionlint 1.7.12. Ini bukti
lokal macOS arm64. Run awal GitHub Ubuntu gagal pada pemasangan uv karena
checksum bawaan tidak tersedia, sebelum pengujian Python berjalan. Perbaikan
checksum eksplisit menunggu verifikasi ulang di GitHub; publikasi Release
belum dijalankan.
