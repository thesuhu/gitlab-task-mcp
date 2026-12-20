# AGENTS.md

## Tujuan Project

`gitlab-task-mcp` is a lightweight MCP server for GitLab issue management, Markdown checklist imports, and project progress tracking. Target mencakup GitLab.com dan GitLab Self-Managed; bedakan dukungan konfigurasi dari kompatibilitas yang sudah diverifikasi langsung. Gunakan GitLab Issues sebagai sumber utama status task dan Issue Board sebagai tampilan monitoring. Tidak memerlukan frontend, database, atau akses administrator GitLab.

Tech stack: Python 3.12+, uv, official MCP Python SDK, httpx, Pydantic, markdown-it-py, pytest, dan transport stdio. Codex Extension di VS Code menjadi client pengujian awal, tetapi server tidak terikat pada client atau model tertentu.

Project ini adalah produk yang siap dipakai, bukan project tutorial. Jangan menambahkan Hello World, tool demonstrasi, playground, atau fitur di luar requirement.

## Dokumentasi Acuan

Baca dokumen yang relevan sebelum implementasi:

- `docs/01-requirements.md`: kebutuhan dan batasan.
- `docs/02-architecture.md`: desain teknis dan keputusan arsitektur.
- `docs/configuration.md`: instalasi, konfigurasi, dan kompatibilitas.
- `docs/usage.md`: kontrak tools, impor, dan progres.
- `docs/development.md`: pengembangan, pengujian, dan packaging.
- `README.md`: instalasi, konfigurasi, dan penggunaan.

Jangan menganggap file yang belum tersedia sebagai keputusan. Jika ada konflik, jelaskan dan minta konfirmasi; jangan menambah requirement sendiri.

## Cara Kerja Agent

- Gunakan bahasa Indonesia untuk komunikasi dan bahasa Inggris untuk dokumentasi publik serta deskripsi produk; pertahankan terminologi teknis yang sesuai.
- Baca konteks dan kondisi repository sebelum melakukan perubahan. Untuk pekerjaan kompleks, sampaikan rencana singkat dan ruang lingkup.
- Pada tahap diskusi/desain, jangan coding sebelum diizinkan. Kerjakan satu tahap yang disetujui; jangan melanjutkan tahap lain otomatis.
- Minta konfirmasi untuk keputusan berdampak pada requirement, arsitektur, dependency, keamanan, data, atau kompatibilitas.
- Saat troubleshooting interaktif, berikan satu tindakan/perintah dan tunggu hasilnya.
- Jangan mengubah pekerjaan pengguna yang tidak relevan.

## Standar Implementasi

- Sederhana, modular, testable, dan mudah dipelihara. Buat abstraction atau dependency hanya jika diperlukan. Hindari scaffolding berlebihan, duplikasi, over-engineering, dan fitur belajar.
- Pisahkan konfigurasi, MCP tools, GitLab API Client, parsing Markdown, impor, dan penghitungan progres sesuai rancangan.
- Gunakan type hints, validasi input, output tool terstruktur, error yang jelas, dan dokumentasi resmi sesuai versi SDK/API.
- Setiap operasi terkait project harus menerima target project eksplisit; jangan hardcode project atau bergantung pada workspace aktif.
- Pada stdio, stdout khusus pesan MCP; logging melalui stderr.
- Gunakan lockfile dan verifikasi kompatibilitas versi aktual sebelum mengandalkan fitur API.

## Keamanan dan Integritas Data

- Jangan meminta, memasukkan, mencetak, atau mengirim token melalui chat, source code, log, output tool, fixture, atau Git.
- Simpan credential melalui environment/secret yang diizinkan; gunakan placeholder pada `.env.example` dan abaikan file rahasia melalui `.gitignore`.
- Terapkan hak akses minimum, TLS verification, timeout, dan target GitLab yang telah dikonfigurasi; hormati izin pengguna. Jangan mengirim data internal ke layanan yang tidak disetujui.
- Operasi tulis memerlukan persetujuan pengguna. Untuk impor massal, wajib preview terlebih dahulu; pastikan target dan tindakan sama saat eksekusi.
- Impor harus dapat diulang tanpa duplikasi yang diketahui; cocokkan identitas sumber/item, bukan sekadar judul. Jangan menimpa konflik atau status existing tanpa konfirmasi.
- Pertahankan status checklist: [x] selesai, [ ] belum selesai. Jangan mengasumsikan PIC, deadline, prioritas, atau status lain.
- Tangani pagination, rate limit, error otorisasi, timeout, dan kegagalan parsial. Rekonsiliasi sebelum retry write yang hasilnya tidak pasti.
- Jangan melakukan commit, push, merge, release, deployment, atau perubahan GitLab nyata tanpa instruksi eksplisit.

## Pengujian dan Pelaporan

- Uji setiap perubahan perilaku dengan unit test/mocks dan data sintetis; pengujian integrasi write hanya pada sandbox dengan persetujuan terpisah.
- Validasi koneksi MCP melalui discovery dan tools yang benar-benar digunakan, bukan tool demonstrasi. Uji pemilihan minimal dua project.
- Jalankan pemeriksaan relevan dan jangan mengklaim sukses tanpa bukti. Perbarui checklist hanya setelah kriteria selesai terpenuhi; bedakan rancangan, implementasi, dan verifikasi.
- Selaraskan dokumentasi dengan implementasi. Laporkan ringkas perubahan, file, hasil test, batasan, dan langkah berikutnya.
