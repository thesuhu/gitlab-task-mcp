# Requirements — gitlab-task-mcp

Status: Acuan implementasi MVP; hasil acceptance dan batas verifikasi pada [laporan final](09-final-verification.md)  
Versi: 0.2  
Tanggal: 19 Desember 2026  
Acuan: AGENTS.md

## 1. Tujuan dan Ruang Lingkup

Menyediakan MCP Server profesional, lokal, dan reusable yang memungkinkan AI agent membuat, membaca, memperbarui, mengimpor, dan memonitor GitLab Issues pada beberapa project GitLab Self-Managed melalui REST API tanpa input manual satu per satu. Tidak membutuhkan akses administrator atau MCP Server bawaan GitLab.

Contoh penggunaan awal: mengimpor checklist Markdown pengembangan SIPP 2.0, mempertahankan status tiap item, dan memonitor penyelesaian pada GitLab. GitLab Issues menjadi sumber utama status task setelah migrasi; Issue Board sebagai tampilan monitoring.

### MVP

- MCP stdio dan konfigurasi global Codex Extension; tidak terikat pada satu AI agent atau model.
- Koneksi ke instance GitLab terkonfigurasi, dengan pemilihan project berdasarkan ID atau path lengkap.
- Membaca project, issue, label, milestone, dan anggota project yang dapat diakses.
- Membuat dan memperbarui issue, termasuk menutup/membuka kembali task.
- Preview dan impor checklist Markdown secara massal, pencegahan duplikasi, hasil per item.
- Monitoring progres menurut project, kategori, milestone, atau sumber impor.

### Di luar MVP

Frontend/dashboard tersendiri, database, CLI terpisah, tutorial/Hello World, tool demonstrasi, penghapusan issue, pengelolaan repository code/merge request/pipeline/deployment, sinkronisasi otomatis dua arah, HTTP transport, dan service bersama multi-user.

## 2. Kebutuhan Fungsional

| ID | Kebutuhan | Kriteria penerimaan |
| --- | --- | --- |
| FR-01 | Koneksi MCP | Codex dapat memulai server melalui stdio, menemukan tools produksi, dan memanggil check_connection. Tidak perlu tool demo terpisah. |
| FR-02 | Koneksi GitLab | Pemeriksaan autentikasi ke instance terkonfigurasi berhasil atau mengembalikan error yang aman dan jelas. |
| FR-03 | Pemilihan project | Dapat mencari dan memilih project berdasarkan ID numerik atau namespace/path lengkap; identitas kanonik dikembalikan, bukan nama pendek saja. |
| FR-04 | Pembacaan issue | Daftar/detail issue per project dengan filter status, label, milestone, pencarian sesuai dukungan API, serta pagination. |
| FR-05 | Pembacaan metadata | Membaca label, milestone dan anggota project untuk kategori, milestone dan PIC sesuai izin. |
| FR-06 | Pembuatan issue | Membuat issue pada target terverifikasi dengan judul/deskripsi dan metadata opsional; menghasilkan project, IID, URL dan status. |
| FR-07 | Pembaruan issue | Memperbarui hanya field yang dikirim, termasuk label, milestone, PIC dan deadline apabila didukung; field lain tetap utuh. |
| FR-08 | Penyelesaian task | Menutup atau membuka kembali issue melalui update_issue berdasarkan project dan IID setelah konfirmasi eksplisit. |
| FR-09 | Preview impor | Menerima isi Markdown, mengidentifikasi kategori/status, menampilkan kandidat dan konflik tanpa mutasi GitLab. |
| FR-10 | Eksekusi impor | Membuat issue sesuai preview yang disetujui dengan status awal yang benar; melaporkan hasil aktual tiap item. |
| FR-11 | Pencegahan duplikasi | Reimport sumber/item yang sama pada project yang sama tidak membuat duplikasi yang diketahui; perbedaan atau hasil tidak pasti direkonsiliasi. |
| FR-12 | Progres | Menyajikan total, opened, closed, persentase dan ruang lingkup yang dipilih, termasuk indikator kelengkapan data. |
| FR-13 | Penanganan error | Input, konfigurasi, izin, rate limit, timeout, dan kegagalan sebagian dilaporkan tanpa credential atau klaim palsu. |

## 3. Tools Produksi

| Tool | Akses |
| --- | --- |
| check_connection | Read-only |
| list_projects, get_project | Read-only |
| list_issues, get_issue | Read-only |
| list_labels, list_milestones, list_project_members | Read-only |
| create_issue, update_issue | Write |
| preview_checklist_import | Read-only |
| import_checklist | Write |
| get_progress | Read-only |

Close/reopen merupakan perubahan status melalui update_issue, bukan dua tools tambahan. Tools dan parameter final mengikuti dokumen arsitektur. Seluruh write memerlukan persetujuan; operasi massal memerlukan preview yang mengikat target/rencana tindakan.

## 4. Aturan Bisnis Impor

| Markdown | GitLab |
| --- | --- |
| Heading/subheading | Kategori (label yang disetujui dan/atau deskripsi). |
| `- [ ]` | Issue opened. |
| `- [x]`, `- [X]` | Issue closed. |
| Rincian/catatan/link | Deskripsi issue; pertahankan konteks sumber. |

- Abaikan contoh di code block dan list non-checklist. Teks item panjang disimpan lengkap pada deskripsi; gunakan judul yang jelas.
- Jangan menebak PIC, prioritas, deadline, atau status lain dari checkbox.
- Milestone opsional dipilih dari yang tersedia; tidak membuat milestone baru pada MVP. Label baru hanya jika secara eksplisit tercantum dalam preview dan disetujui; jika tidak, pertahankan kategori dalam deskripsi.
- Import menerima teks Markdown dari MCP Client, tidak membaca sembarang path/URL.
- Rekam identitas sumber dan item pada GitLab tanpa database tambahan. Gunakan ID eksplisit bila tersedia dan fallback deterministik; konflik atas perubahan judul/kategori, marker ganda, atau status existing tidak ditimpa otomatis.
- Reimport yang sesuai dilewati; hasil partial/uncertain direkonsiliasi sebelum retry. Tidak menghapus issue saat item hilang dari Markdown.
- Setelah migrasi, status GitLab tidak dibatalkan otomatis oleh perubahan checklist.

## 5. Progres

Progress = closed / total × 100%, bobot sama untuk setiap issue. Filter berdasarkan project, label, milestone, atau sumber impor. Total nol menghasilkan N/A; data tidak lengkap juga tidak boleh menampilkan persentase seolah lengkap.

Kategori yang tumpang tindih jangan dijumlahkan sebagai total project. Hitungan harus mencakup semua halaman hasil yang relevan. Contoh uji checklist SIPP 2.0 per 17 Desember 2026: 58 item, 34 closed, 24 opened, progres 58,6%; ini bukan hasil sinkronisasi aktual GitLab.

## 6. Kebutuhan Nonfungsional

| ID | Kebutuhan |
| --- | --- |
| NFR-01 | Credential aman, hak akses minimum, verifikasi TLS untuk HTTPS. HTTP hanya dengan persetujuan eksplisit dan opt-in environment sesuai arsitektur. |
| NFR-02 | Otorisasi GitLab dihormati; target instance/project eksplisit. |
| NFR-03 | Kompatibel dengan MCP Client yang mendukung stdio; verifikasi endpoint terhadap versi GitLab aktual. |
| NFR-04 | Timeout, pagination, rate limiting, partial failure dan rekonsiliasi write. |
| NFR-05 | Diagnostik aman pada stderr, stdout untuk protokol MCP. |
| NFR-06 | Modular dan minimal; dependency seperlunya, dokumentasi penggunaan jelas. |
| NFR-07 | Unit test, mock API, pengujian integrasi pada sandbox dengan persetujuan; uji minimal dua project. |
| NFR-08 | Dapat digunakan di MacBook dan lintas workspace Codex; dokumentasikan kompatibilitas yang telah diuji. |

## 7. Kriteria Penerimaan MVP

1. Codex menemukan tools produksi, panggilan check_connection berhasil.
2. Dua project dapat diakses dari instalasi server yang sama tanpa tertukar.
3. Membaca dan memfilter issue/metadata dengan pagination yang benar.
4. Preview checklist menghitung kategori dan status tanpa mutasi GitLab.
5. Impor dengan persetujuan pada sandbox menghasilkan status yang tepat; reimport tidak membuat duplikasi yang diketahui.
6. Update issue hanya mengubah field yang disetujui, termasuk close/reopen.
7. Ringkasan progres cocok dengan hasil GitLab; data kosong/partial ditangani.
8. Gagal koneksi/otorisasi tidak membocorkan token; penggunaan dan troubleshooting terdokumentasi.

## 8. Hal yang Perlu Diverifikasi

Versi GitLab aktual, izin token, kompatibilitas SDK, serta perilaku endpoint pada sandbox. Kontrak tool, kebijakan impor dan struktur teknis dijelaskan pada docs/02-architecture.md. Dokumen ini bukan persetujuan melakukan perubahan data GitLab nyata.

Review final mencakup seluruh FR/NFR. Implementasi dan mocks tersedia untuk
seluruh 13 tool; read-only terverifikasi pada dua project/lintas workspace.
Write-04 dan import-06 kemudian diselesaikan melalui run production terbatas
setelah pengguna mengganti batasan sandbox dan menyetujui rencana secara
eksplisit. Pengecualian ini khusus untuk run tersebut, bukan perubahan default
pengujian sandbox atau izin write berikutnya. Bukti aktual dan batas skenario
yang hanya diuji melalui mock ada pada matriks final serta
[laporan integrasi](11-actual-integration-verification.md).
