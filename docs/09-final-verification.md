# Verifikasi Tahap 6 — Packaging dan Final Verification

Tanggal: 19 Desember 2026. Review/packaging selesai; pengujian integrasi lanjutan
yang disetujui juga berhasil. **Write-04 dan import-06 selesai; paket siap
digunakan lokal pada konfigurasi/lingkup yang diverifikasi.**

Pada akhir Tahap 6 awal, write masih ditunda. Setelahnya pengguna secara
eksplisit mengganti batasan sandbox dan menyetujui rencana terbatas pada
SIPP/production ID 489. Rencana dan hasil tercatat pada
[rencana integrasi](10-integration-test-plan.md) dan
[laporan aktual](11-actual-integration-verification.md). Tidak ada klaim bahwa
uji write dilakukan pada sandbox atau bahwa izin run ini berlaku umum.

Hasil lanjutan: #1 create/update/close/reopen dan closed final; #2 opened dan
#3 closed dari impor sintetis. Reimport dua skip tanpa issue tambahan;
source_key `mcp-acceptance-a984780a6549` menghasilkan 2 task, 1 closed, 50%,
complete=true. Progres project 66,7% dari 3 task. Postflight proses MCP baru
mengonfirmasi state, marker dan dua skip, tanpa write tambahan. Sebanyak 150
test terkait lulus sebelum eksekusi, sebagai subset dari 442 test sebelumnya.

## Review source dan perubahan

Seluruh modul konfigurasi, client API, model, issue service, registrasi MCP,
parser, importer dan progress service dibaca terhadap AGENTS, requirement,
arsitektur serta checklist. Pemisahan tanggung jawab, target project eksplisit,
stdio, struktur output, approval, marker identitas dan rekonsiliasi dipertahankan.
Tidak ada fitur, database, persistent cache atau dependency baru.

| Berkas | Hasil review/perubahan |
| --- | --- |
| `src/gitlab_task_mcp/gitlab_client.py` | Periksa X-Total antarhalaman dan jumlah hasil akhir pada list_all; ketidaksesuaian menjadi INCOMPLETE. Pemindaian credential mencakup key dictionary. |
| `src/gitlab_task_mcp/markdown_parser.py` | Selaraskan LF/CRLF/CR dengan line map CommonMark; separator Unicode pada rincian tidak lagi memecah indeks baris. |
| `src/gitlab_task_mcp/checklist_import.py` | Hapus import PositiveId yang terbukti tidak terpakai. |
| `tests/test_gitlab_client.py` | Regresi total kosong/kurang/lebih/berubah, total konsisten, dan credential pada key payload. |
| `tests/test_markdown_parser.py` | Sembilan kombinasi line ending dan separator Unicode menjaga body/baris/status. |
| `tests/test_checklist_import.py` | Snapshot terpotong tidak menghasilkan plan atau write. |
| `tests/test_acceptance.py` | Baru: workflow seluruh 13 tool melalui MCP modern/legacy, memory dan subprocess stdio; API sepenuhnya mock. |
| `pyproject.toml` | Sdist memuat lockfile, pin runtime, konfigurasi contoh/ignore, AGENTS, docs dan tests; secret/environment/cache/tooling/Git dikecualikan. |
| `README.md`, `docs/01-requirements.md`, `docs/02-architecture.md`, `docs/03-development-checklist.md` | Panduan lengkap, status implementasi/acceptance, batasan dan bukti final diselaraskan. |
| `docs/09-final-verification.md` | Laporan dan matriks acceptance ini. |

Dua cacat direproduksi sebelum perbaikan: koleksi kosong dengan X-Total=1
sebelumnya dianggap lengkap; rincian task dengan separator Unicode sebelumnya
terpotong. Keduanya kini memiliki regresi otomatis. Kontrol total koleksi
bersifat konservatif: duplikasi/pertambahan/pengurangan jumlah selama pagination
dapat menandai hasil tidak lengkap; importer tidak membuat asumsi data kosong.
Tanpa header total, server mengandalkan pagination yang tersedia, bukan menebak
jumlah. Offset pagination tetap bukan snapshot atomik.

Tidak ditemukan dependency langsung atau abstraction lain yang terbukti dapat
dihapus tanpa menghilangkan kebutuhan MVP. httpx untuk GitLab, Pydantic untuk
validasi, SDK MCP resmi untuk protokol, dan markdown-it-py untuk CommonMark
semuanya dipakai. Dependency transitif SDK dipertahankan sesuai lockfile;
pytest tetap development-only. Tidak ada penghapusan pekerjaan pengguna,
history laporan, tooling global atau konfigurasi credential.

## Pengujian otomatis dan packaging

Baseline: 422 test lulus. Setelah perbaikan dan acceptance test ditambahkan:
**442 test unik lulus**, terdiri dari baseline dan 20 kasus baru.

| Environment | Hasil |
| --- | --- |
| Development, dependency uv.lock | 442 passed. |
| Instalasi wheel pada venv bersih, dependency uv.lock | 442 passed. |
| Instalasi sdist pada venv bersih, dependency uv.lock | 442 passed. |

Jumlah unik tetap 442, bukan 1.326 kasus berbeda. Empat acceptance test baru
menjalankan seluruh 13 tool secara sukses pada dua mode protokol dan dua
transport test. Workflow mencakup pemilihan project, metadata, create/get/update
status, preview, import/reimport tanpa duplikasi, dan progres project A–B–A.
Semua operasi tulis tersebut hanya pada mock in-memory.

Suite juga mencakup validasi input sebelum request; perubahan hanya field yang
diminta; izin, timeout, retry read terbatas dan write tanpa retry; hasil
partial/unknown; marker/plan/conflict; pagination; dua project; progres N/A;
stderr/redaksi traceback dan stdout MCP pada entry point modul/console.

Pemeriksaan utama:

```sh
.tools/uv/bin/uv run --locked --offline --cache-dir .uv-cache pytest -q --tb=short
.tools/uv/bin/uv lock --check --offline --cache-dir .uv-cache
.tools/uv/bin/uv pip check --cache-dir .uv-cache
.tools/uv/bin/uv build --offline --cache-dir .uv-cache
```

Wheel dan sdist dibangun lokal tanpa publish. Requirement production diekspor
dari uv.lock (`--no-dev --no-emit-project`), dipasang dengan `--require-hashes`
pada dua venv baru, lalu masing-masing arsip dipasang tanpa resolusi dependency
ulang. Dependency pengujian dari lock yang sama kemudian ditambahkan ke venv
sementara untuk menjalankan suite. Lokasi import paket dipastikan berada pada
site-packages venv tujuan, bukan checkout editable.

Cache awal belum mencukupi cffi, pydantic-core dan rpds-py untuk instalasi bersih
offline. Artefak versi terkunci diunduh tanpa upgrade dependency, dengan hash
diverifikasi. Instalasi sdist berikutnya memakai cache offline yang sudah
lengkap. Cache/environment utama tidak dihapus. Warning uv tentang cache di
dalam source saat build ditinjau melalui isi arsip; tidak ada cache terkemas.

Sdist menyertakan uv.lock, `.python-version`, `.env.example`, `.gitignore`,
AGENTS, dokumentasi dan test sintetis agar source dapat disiapkan ulang. Wheel
hanya runtime dan metadata. Pemindaian arsip memeriksa credential aktual dan
path rahasia/environment/cache/tooling/Git; tidak ada kebocoran ditemukan.
Checklist pengguna tidak disalin ke source atau fixture.

## Environment dan dependency

| Komponen | Versi terverifikasi |
| --- | --- |
| Python / platform | 3.14.6 / macOS arm64. |
| uv / build backend | 0.14.0 / uv_build 0.14.0. |
| MCP SDK | 2.4.0, API MCPServer v2. |
| HTTPX | 0.29.0. |
| Pydantic | 2.14.4. |
| markdown-it-py | 4.4.0. |
| pytest | 9.2.0, hanya pengujian. |
| Codex runtime | 0.179.0-alpha.5.1. |
| GitLab aktual | 19.2.0, diperiksa ulang melalui GET /version. |

Halaman rilis dependency langsung dan dokumentasi SDK/backend/API ditinjau
kembali. Tidak ada pergantian versi atau dependency baru; uv.lock valid dan
pip check lulus. Syntax source sesuai grammar Python 3.12. Runtime 3.12 dan
OS selain macOS belum diuji. Pemeriksaan dependency ini adalah review pemakaian,
versi, hash dan kompatibilitas, bukan audit seluruh advisory transitif.

## Keamanan dan integritas

- Credential hanya dari environment/secret lokal. `.env` tetap 0600 dan
  gitignored. Konfigurasi global memakai path absolut tanpa inline token;
  isinya tidak diubah. Pemindaian file source/test/dokumentasi yang tidak
  diabaikan Git serta kedua arsip tidak menemukan credential aktual.
- HTTPS default, TLS verification aktif. HTTP aktual tetap opt-in yang telah
  disetujui sebelumnya; credential pada HTTP tidak terenkripsi saat transit.
  Verifikasi final tidak mengganti endpoint atau menonaktifkan TLS.
- Target dibatasi instance/API prefix; redirect tidak diikuti, Link pagination
  divalidasi dan tidak diikuti sebagai URL bebas. Tidak ada fetching tautan
  Markdown, filesystem arbitrary dari tool, atau endpoint administrator.
- Input project/IID/metadata/tanggal/field update divalidasi; project tidak
  mengikuti cwd. Output membatasi data akun dan memeriksa kebocoran credential.
  Raw response/exception tidak masuk error tool; diagnostik aman pada stderr.
- Create/update/impor memerlukan persetujuan. `confirmed` adalah guard workflow,
  bukan bukti identitas manusia; client tetap bertanggung jawab meminta approval.
  Plan impor mengikat target, sumber dan tindakan, berumur terbatas/sekali pakai.
- Write tidak retry buta; read-back/marker dipakai untuk rekonsiliasi. Tidak ada
  rollback yang menimpa konflik, penghapusan issue atau jaminan exactly-once
  lintas proses. Restart bukan bukti aman mengulang outcome unknown.

Izin minimum didokumentasikan (`read_api` untuk read-only, `api` dan role yang
sesuai untuk write). Scope/role credential aktual tidak diaudit atau diubah;
keberhasilan read hanya membuktikan izin endpoint read yang dipanggil.

## Integrasi read-only global Codex sebelum uji write

Dua app-server lokal dijalankan dari dua direktori workspace sementara yang
berbeda, memakai konfigurasi global yang sama dan path instalasi/secret absolut.
Tidak ada konfigurasi server per-workspace, turn model, atau agent tambahan.
Data internal hanya diproses secara lokal; laporan tidak memuat URL/token,
nama project, isi issue, atau identitas akun.

| Pemeriksaan | Hasil |
| --- | --- |
| Workspace | workspace-a dan workspace-b. |
| Discovery pada masing-masing | Tepat 13 tool produksi dan schema tersedia. |
| Tool dipanggil pada masing-masing | Semua 13; tiga write tool hanya confirmed=false. |
| Autentikasi | authenticated=true pada keduanya. |
| Multi-project | ID 489 → 612 → 489, resolve ID/path cocok, hasil tidak tertukar. |
| Issue aktual | Kedua project kosong, masing-masing 1 halaman. |
| get_issue aktual | NOT_FOUND pada IID yang tidak ada; detail sukses dibuktikan dengan mock. |
| Label | 60 pada masing-masing project. |
| Milestone | 0 pada keduanya. |
| Anggota project | 8 dan 5; detail akun tidak dicetak. |
| Preview sintetis | 2 task (1 opened, 1 closed), complete=true pada setiap workspace. |
| Progres | total/opened/closed=0, complete=true, progress_percent=null. |
| create/update/import tanpa persetujuan | CONFIRMATION_REQUIRED, tidak mengeksekusi write. |
| Sandbox sebelum/sesudah urutan A–B–A | Snapshot issue sama. |
| Operasi tulis GitLab aktual | 0. |

Panggilan global runtime membuktikan portability konfigurasi lintas cwd.
Restart/interaksi UI VS Code belum diuji manual. Preview bukan impor aktual;
plan sementara verifikasi tidak dapat dipakai setelah proses ditutup.

## Acceptance functional requirements

Lulus terbatas berarti fungsi tersedia dan mocks lulus, tetapi bentuk data
aktual yang disebut masih terbatas. Status berikut telah diperbarui dengan
bukti write/impor production yang disetujui; rincian aktual tidak digantikan
oleh klaim hasil mock.

| ID | Status | Bukti dan batas |
| --- | --- | --- |
| FR-01 | Lulus | Stdio/discovery 13 tool dan check_connection melalui Codex dari dua workspace; modern/legacy pada test. |
| FR-02 | Lulus | Autentikasi aktual berhasil; kegagalan aman pada mock. |
| FR-03 | Lulus | Dua project aktual dengan ID/path dan urutan A–B–A; input invalid ditolak pada test. |
| FR-04 | Lulus pada lingkup uji | List dan GET #1/#2/#3 berisi serta opened/closed aktual; filter/pagination banyak halaman tetap diperluas melalui mock. |
| FR-05 | Lulus terbatas | Label/anggota aktual berisi, milestone kosong; milestone berisi pada mock. |
| FR-06 | Lulus pada lingkup uji | Create manual #1 dan dua issue impor aktual, hasil GET terverifikasi; variasi metadata berisi melalui mock. |
| FR-07 | Lulus pada lingkup uji | Judul/deskripsi #1 diubah dan field lain tetap; status-only juga mempertahankan field lain. Perubahan metadata berisi tetap mock. |
| FR-08 | Lulus | #1 closed → opened → closed melalui update_issue dengan persetujuan dan GET tambahan. |
| FR-09 | Lulus | Preview sintetis melalui MCP aktual pada dua workspace; file pengguna pada Tahap 4, tanpa write. |
| FR-10 | Lulus | Dua item created aktual, #2 opened dan #3 closed, body/status sesuai preview dan hasil per item lengkap. |
| FR-11 | Lulus pada lingkup uji | Marker round-trip dan reimport dua skip, tanpa duplikasi; proses MCP baru tetap dua skip. Konflik perubahan judul dipreview tanpa overwrite; unknown/concurrency tetap mock/batas desain. |
| FR-12 | Lulus pada lingkup uji | Aktual: sumber 50%, kategori API 0%/Dokumentasi 100%, project 66,7%, complete=true; 34/58, overlap, banyak halaman/partial melalui mock. |
| FR-13 | Lulus pada lingkup uji | Input, izin, rate limit, timeout, incomplete/partial/unknown dan redaksi pada mock; guard/NOT_FOUND aktual. |

## Acceptance nonfunctional requirements

| ID | Status | Bukti dan batas |
| --- | --- | --- |
| NFR-01 | Lulus bersyarat | Secret/env/arsip/redaksi dan TLS default teruji; HTTP aktual opt-in disetujui. Least privilege dituntun di README, scope aktual tidak diaudit. |
| NFR-02 | Lulus | Target eksplisit, pembatasan origin/API, izin API dihormati dan dua project aktual; tidak ada endpoint admin. |
| NFR-03 | Lulus pada lingkup uji | MCP modern/legacy, Codex stdio, API read serta create/update/import aktual pada GitLab 19.2.0. |
| NFR-04 | Lulus terbatas | Pagination/retry/timeout/rate limit/rekonsiliasi lulus mock; kegagalan write aktual belum diuji. |
| NFR-05 | Lulus | stdout MCP, logging stderr dan redaksi traceback pada subprocess/tests. |
| NFR-06 | Lulus | Modul sesuai arsitektur, empat dependency runtime langsung, tanpa frontend/database/custom CLI. README lengkap. |
| NFR-07 | Lulus dengan pengecualian lingkungan | 442 test, instalasi wheel/sdist, dua project read-only dan write/impor aktual; sandbox tidak tersedia, production run terbatas disetujui eksplisit. |
| NFR-08 | Lulus pada lingkup uji | macOS arm64 dan dua cwd via global Codex; OS/runtime lain serta UI VS Code manual belum diuji. |

Release-01–04 menyatakan pekerjaan review/packaging selesai. Write-04 dan
import-06 kini juga selesai berdasarkan bukti aktual dengan pengecualian
production yang disetujui. Default pengujian write tetap sandbox; persetujuan
khusus ini tidak mengubah aturan approval pada operasi berikutnya.

## Pekerjaan terbuka dan kesiapan

1. Milestone/label/assignee/due date berisi, banyak halaman issue dan kegagalan
   timeout/partial/unknown aktual tidak dipaksakan pada production; variasi itu
   tetap dibuktikan melalui mock. Runtime/OS lain dan UI VS Code manual belum diuji.
2. File pengguna 74 task belum diimpor. Setiap impor berikutnya membutuhkan
   preview baru, tinjauan target/tindakan dan persetujuan terpisah.
3. Tiga issue sintetis tetap tersimpan sesuai rencana: #1 closed, #2 opened,
   #3 closed. Tidak ada instruksi untuk menghapus atau menutup #2 lebih lanjut.

Paket siap digunakan lokal untuk konektivitas, read-only, preview, write/impor
yang disetujui dan monitoring dalam lingkup tersebut. Tidak ada perubahan
source produk/dependency selama uji lanjutan, commit, push, release/publish,
deployment, atau perubahan issue existing. Perubahan GitLab hanya tiga issue
sintetis dan update yang telah disetujui pada laporan integrasi aktual.

Referensi: [MCP SDK v2](https://py.sdk.modelcontextprotocol.io/v2/),
[GitLab Issues API](https://docs.gitlab.com/api/issues/),
[scope token](https://docs.gitlab.com/security/tokens/access_token_scopes/),
[uv build backend](https://docs.astral.sh/uv/concepts/build-backend/),
serta halaman rilis PyPI
[mcp](https://pypi.org/project/mcp/2.4.0/),
[httpx](https://pypi.org/project/httpx/0.29.0/),
[pydantic](https://pypi.org/project/pydantic/2.14.4/), dan
[markdown-it-py](https://pypi.org/project/markdown-it-py/4.4.0/).
