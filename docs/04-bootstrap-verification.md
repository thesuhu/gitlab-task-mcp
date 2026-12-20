# Verifikasi Bootstrap dan MCP Connectivity

Tanggal: 19 Desember 2026. Ruang lingkup: Tahap 1 saja.

Dokumen ini menyimpan hasil historis bootstrap. Progres implementasi berikutnya
dicatat pada [verifikasi Tahap 2](05-readonly-verification.md) dan checklist utama.

## Preflight

- Seluruh AGENTS.md, requirement, arsitektur, dan checklist revisi 0.2 dibaca.
- Kondisi awal hanya berisi empat dokumen tersebut. README dan kode belum ada.
- Direktori belum merupakan Git repository (`git status` gagal karena `.git`
  tidak tersedia). Tidak dilakukan `git init`, commit, atau push.
- Python sistem `/usr/bin/python3` adalah 3.9.6 sehingga tidak dipakai.
  Runtime yang dipakai adalah Python 3.14.6 dari Homebrew pada macOS arm64.
- uv awalnya tidak tersedia. uv dipasang terisolasi pada `.tools/uv`, tanpa
  mengubah Python global atau PATH shell. Cache dependency berada di `.uv-cache`.
- VS Code 1.150.0 tersedia; Codex CLI bawaan extension adalah
  `0.179.0-alpha.5.1`. Versi Codex existing tidak diubah.
- `GITLAB_BASE_URL` dan `GITLAB_TOKEN` belum tersedia. Pengguna menginstruksikan
  melanjutkan implementasi dan mock, serta membiarkan integrasi nyata terbuka.
- File `.env` muncul setelah preflight. Isinya tidak dibaca, dimuat, atau diubah;
  permission dibatasi menjadi `0600` sesuai arsitektur. Pengujian tetap memakai
  environment proses dan data sintetis, tanpa memuat file tersebut.

## Verifikasi dependency

Metadata PyPI diperiksa sebelum instalasi: versi berikut adalah rilis stabil,
tidak ditarik (yanked), dan batas Python-nya mencakup runtime 3.14.6.

| Dependency | Versi | Penggunaan |
| --- | --- | --- |
| uv | 0.14.0 | Bootstrap, resolver, installer, lockfile, build. |
| uv_build | 0.14.0 | Build backend resmi uv untuk paket `src` dan entry point. |
| mcp | 2.4.0 | Official SDK v2, `MCPServer`, stdio, schema dan client pengujian. |
| httpx | 0.29.0 | Request GitLab HTTPS dan mock transport. |
| Pydantic | 2.14.4 | Konfigurasi dan output terstruktur. |
| pytest | 9.2.0 | Dependency development untuk pengujian. |
| markdown-it-py | 4.4.0 | Ketersediaan diverifikasi; belum ditambahkan karena parser masuk Tahap 4. |

Versi runtime terpasang dan dependency transitif dikunci dalam `uv.lock`.
Rentang kompatibilitas pada `pyproject.toml` membatasi major MCP ke v2;
instalasi memakai `--locked`. Kompatibilitas minimum Python 3.12 diselesaikan
resolver; eksekusi test saat ini hanya dilakukan pada Python 3.14.6.

Sumber verifikasi: [MCP PyPI](https://pypi.org/pypi/mcp/json),
[uv PyPI](https://pypi.org/pypi/uv/json),
[uv_build PyPI](https://pypi.org/pypi/uv_build/json),
[httpx PyPI](https://pypi.org/pypi/httpx/json),
[Pydantic PyPI](https://pypi.org/pypi/pydantic/json),
[pytest PyPI](https://pypi.org/pypi/pytest/json), dan
[markdown-it-py PyPI](https://pypi.org/pypi/markdown-it-py/json).
API digunakan sesuai [dokumentasi SDK v2](https://py.sdk.modelcontextprotocol.io/v2/)
dan diperiksa terhadap source SDK 2.4.0 yang terpasang. Autentikasi mengikuti
[GitLab Users API: current user](https://docs.gitlab.com/api/users/#retrieve-the-current-user).

## Implementasi dan bukti pengujian

Berkas yang dibuat:

| Kelompok | Berkas |
| --- | --- |
| Paket dan konfigurasi | `pyproject.toml`, `uv.lock`, `.python-version`, `.gitignore`, `.env.example` |
| Implementasi | `src/gitlab_task_mcp/__init__.py`, `__main__.py`, `config.py`, `models.py`, `gitlab_client.py`, `server.py` |
| Pengujian | `tests/conftest.py`, `test_config.py`, `test_connection.py`, `test_server.py` |
| Dokumentasi | `README.md`, `docs/04-bootstrap-verification.md` |

Berkas existing yang diperbarui: `docs/03-development-checklist.md` dan entri
global `~/.codex/config.toml`. Pada `.env` hanya permission yang diubah; isinya
dipertahankan. Tooling `.tools/uv`, cache, environment, dan hasil build diabaikan Git.

- Paket minimal dengan entry point `gitlab-task-mcp` dan
  `python -m gitlab_task_mcp`; hanya tool produksi `check_connection`.
- Konfigurasi tervalidasi dari environment, prefix instance dipertahankan,
  timeout positif/finite, credential tidak masuk representasi/serialisasi setting.
- `GET /user`, TLS verification aktif, redirect ditolak, tanpa retry otomatis.
  Akun dibatasi pada ID, username, dan nama. Respons/error mentah tidak diteruskan.
- Logging stderr dengan redaksi credential, termasuk traceback. stdout khusus MCP.
- 77 test lulus: validasi input, autentikasi/izin, rate limit, timeout, TLS failure
  melalui mock, respons tidak valid, penolakan redirect, redaksi, schema/annotations,
  discovery, serta pemanggilan tool melalui stdio modern dan legacy.
- `uv lock --check --offline`: lulus. `uv pip check`: dependency kompatibel.
- `uv build --offline`: wheel dan sdist berhasil dibuat. Isi arsip diperiksa;
  environment, cache, tooling, dan secret tidak ikut terpaket. uv memberi warning
  karena cache berada dalam direktori project; pemeriksaan arsip memastikan cache
  tidak masuk distribusi.

## Konfigurasi dan verifikasi Codex

Entri `[mcp_servers.gitlab_task_mcp]` ditambahkan pada
`/Users/thesuhu/.codex/config.toml`, dengan path absolut dan `env_vars` tanpa
credential. Konfigurasi existing dipertahankan. `codex mcp get gitlab_task_mcp
--json` mengenali entri stdio tersebut.

Verifikasi dilakukan melalui app-server dari binary Codex bawaan extension,
tanpa menjalankan model atau turn agent. Schema RPC diambil dari binary yang
terpasang. `mcpServerStatus/list` menemukan `check_connection`; pemanggilan
`mcpServer/tool/call` melalui thread sementara menghasilkan error terstruktur
`CONFIG_ERROR` untuk `GITLAB_BASE_URL` dan `GITLAB_TOKEN`, sesuai environment
yang belum dikonfigurasi, dengan MCP `isError=true`. Server dijalankan dari `/tmp`
memakai konfigurasi global.
Pemeriksaan ini memerlukan izin sandbox tambahan untuk database state Codex.

Ini merupakan hasil bootstrap awal, sebelum `.env` dimuat. Hasil verifikasi
aktual berikutnya dicatat di bawah. Restart/discovery pada UI VS Code belum diuji.
Referensi konfigurasi:
[MCP Codex](https://learn.chatgpt.com/docs/extend/mcp?surface=cli).

## Verifikasi aktual menggunakan .env

Pengguna meminta verifikasi aktual dan kemudian secara eksplisit menyetujui
HTTP pada 19 Desember 2026. Validasi ditambah opt-in `GITLAB_ALLOW_HTTP`, default
`false`; `.env` lokal diberi opt-in `true` tanpa mengubah URL atau credential.
Permission file tetap `0600`. HTTP tidak mengenkripsi credential selama transit.
Pengecualian ini dicatat pada requirement dan arsitektur.

Entri global Codex kini memuat `.env` melalui `--env-file` dengan path absolut
dan meneruskan nama environment opt-in. Nilai credential dan URL internal tidak
disimpan pada konfigurasi global atau laporan.

Percobaan awal sebelum port diperbarui:

| Pemeriksaan | Hasil |
| --- | --- |
| Konfigurasi `.env` setelah opt-in yang disetujui | Valid. |
| Test otomatis | 83 lulus, termasuk HTTP ditolak tanpa opt-in dan redirect tetap ditolak setelah opt-in. |
| Discovery melalui runtime Codex | Berhasil menemukan `check_connection` melalui konfigurasi global. |
| Pemanggilan tool melalui MCP stdio | Berjalan; hasil `authenticated=false`, `isError=true`, `CONNECTION_FAILED`. |
| DNS target | Berhasil. |
| Koneksi TCP ke port HTTP default | Ditolak: `ConnectionRefusedError`, errno 61. |
| Autentikasi GitLab aktual | Belum berhasil karena koneksi tidak terbentuk. |
| Versi GitLab aktual | Belum diketahui; pemeriksaan versi belum dilanjutkan karena koneksi gagal. |

Pengulangan setelah pengguna memperbarui port HTTP pada `.env`:

- Entri global Codex tetap aktif, memakai stdio dan path `.env` absolut yang
  benar; permission file tetap `0600`.
- Discovery melalui runtime Codex kembali menemukan `check_connection`.
- Pemanggilan melalui MCP stdio ke endpoint aktual menghasilkan
  `authenticated=false`, `isError=true`, `REDIRECT_REFUSED`.
- Pemeriksaan read-only menunjukkan `GET /user` merespons HTTP 302 menuju
  halaman login. Host, skema, dan port redirect sama; target bukan endpoint
  pemeriksaan akun. Redirect tidak diikuti dan credential tidak dikirim ke
  halaman login.
- Konfigurasi memuat prefix path, tanpa suffix `/api/v4`. Prefix tidak dihapus
  otomatis karena mungkin merupakan bagian instalasi yang sah. Root instance
  dan prefix instalasi perlu dikonfirmasi secara lokal sebelum mencoba lagi.
- Versi GitLab dan keberhasilan autentikasi masih belum terverifikasi.
  Hasil test otomatis terakhir tetap 83 lulus; pengulangan ini tidak mengubah kode.

### Hasil akhir setelah path project dikoreksi

Pengguna mengonfirmasi bahwa URL pada `.env` merupakan alamat project dan
mengizinkan penghapusan path project. Hanya path pada `GITLAB_BASE_URL` yang
dikoreksi ke root instance; host, port, credential, dan opt-in HTTP dipertahankan.
Permission `.env` tetap `0600`.

| Pemeriksaan aktual | Hasil akhir |
| --- | --- |
| Registrasi global Codex | Aktif; command dan path `.env` absolut, transport stdio. |
| Discovery melalui runtime Codex | Berhasil menemukan tool produksi `check_connection`. |
| Pemanggilan `check_connection` melalui MCP stdio | Berhasil: `authenticated=true`, `isError=false`, `error=null`. |
| Kontrak akun | Field `id`, `username`, `name` valid; nilainya tidak dicetak dalam laporan. |
| Versi GitLab melalui `GET /version` | HTTP 200, GitLab **19.2.0**. |
| Checklist Tahap 1 | Setup-01–05 selesai berdasarkan bukti aktual. |

Verifikasi memakai runtime Codex dari binary bawaan extension, dimulai dari
`/tmp` dengan konfigurasi global. Tidak memakai mock untuk autentikasi aktual
dan tidak menjalankan turn model/agent tambahan. Nomor versi diperiksa melalui
request read-only terpisah pada instance yang sama; tidak menambah tool produksi.
Pengulangan akhir hanya mengoreksi konfigurasi lokal dan dokumentasi, tanpa
perubahan kode atau dependency. Hasil pengujian kode terakhir adalah 83 test lulus.

Verifikasi tidak menggunakan mock untuk koneksi aktual. Respons akun, URL
internal, credential, dan raw exception tidak dicetak. Hanya diagnostik status
yang dilaporkan. Tidak ada operasi tulis GitLab atau implementasi Tahap 2.

## Status dan batas verifikasi

- `setup-05` dan kriteria penerimaan akhir Tahap 1 selesai.
- Interaksi/restart melalui UI VS Code belum diuji secara manual; discovery dan
  pemanggilan telah terbukti melalui runtime Codex bawaan extension.
- HTTP digunakan sesuai persetujuan dan opt-in pengguna; tidak ada klaim bahwa
  koneksi aktual memakai TLS. Verifikasi konfigurasi TLS untuk HTTPS tetap
  tercakup pada test otomatis sebelumnya.
- Tahap 2–6 belum diimplementasikan dan checklist-nya tidak diubah.

Tidak ada perubahan data GitLab. Implementasi client bersama, pagination, retry,
dan pengujian dua project tetap berada pada Tahap 2.
