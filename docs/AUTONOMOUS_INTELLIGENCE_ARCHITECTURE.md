# Arsitektur Kecerdasan Otonom — Ky.ai

> **Tanggal:** 2026-12-27. Menjelaskan implementasi **nyata** di repo (bukan rencana). Detail per bagian ada di laporan yang ditautkan.

## Ringkasan

Ky.ai menggabungkan kecerdasan bawaan Gemini dengan perpustakaan kitab yang terisi otomatis. Bahasa dan konsep berasal dari Gemini; hukum dan dalil berasal dari kitab. Gemini adalah satu-satunya penyedia LLM dan embedding saat runtime.

```mermaid
flowchart LR
    subgraph C["Lapisan C — Akuisisi otomatis"]
        CRON[Vercel Cron harian + GitHub Actions per jam] --> RUN[/cron/acquisition]
        RUN --> Q[(acquisition_jobs: antrean tahan-gangguan)]
        Q --> SH[Konektor Syamilah MCP]
        Q --> PK[Konektor PISS-KTB: penunjuk saja]
        PK -- rujukan kitab --> Q
        SH --> CUR[Kurasi berbasis risiko]
        CUR -- lolos + lisensi OK --> PUB[(passages: auto_checked)]
        CUR -- gagal --> QU[Karantina + alasan]
        PUB --> EMB[Embedding Gemini]
    end
    subgraph B["Lapisan B — Retrieval"]
        EMB --> HY[Hybrid FTS + pgvector + RRF]
    end
    subgraph AD["Lapisan A + D — Jawaban"]
        U[Pertanyaan + riwayat] --> RW[Tulis ulang pertanyaan lanjutan]
        RW --> CL[Klasifikasi: konsep / hukum / berat]
        CL -- hukum --> HY
        CL -- konsep --> HY
        HY -- bukti cukup --> MB[Mode B: jawaban dari kitab + penjaga kutipan]
        HY -- konsep, tanpa bukti --> MA[Mode A: penjelasan umum berlabel]
        HY -- hukum, tanpa bukti --> AB[Tidak menjawab + konteks konsep saja]
        CL -- berat --> ES[Eskalasi ke kyai]
    end
    H[Reviewer manusia: aturan dua orang] --> PUB2[(passages: scholar_reviewed)]
    PUB2 --> HY
```

## Komponen

| Lapisan | Implementasi | Laporan |
| :--- | :--- | :--- |
| A — Kecerdasan dasar | `app/llm/` (provider Gemini, versi prompt, pencatatan token, cache DB), `app/answers/{classifier,conversation,guards,labels}.py` | [GEMINI_INTEGRATION_REPORT.md](GEMINI_INTEGRATION_REPORT.md), [ISLAMIC_REASONING_REPORT.md](ISLAMIC_REASONING_REPORT.md) |
| B — Retrieval | `app/retrieval/` (sudah ada) + `review_level`/`risk_level` pada hasil | [retrieval-engine.md](retrieval-engine.md), [ARABIC_CAPABILITIES_REPORT.md](ARABIC_CAPABILITIES_REPORT.md) |
| C — Akuisisi | `app/acquisition/` (jobs, registry konektor, 27 topik, kurasi, kuota, jeda darurat), `app/integrations/piss_ktb/`, `mcp_servers/piss_ktb/` | [KNOWLEDGE_ACQUISITION_REPORT.md](KNOWLEDGE_ACQUISITION_REPORT.md), [SHAMELA_AUTOMATION_REPORT.md](SHAMELA_AUTOMATION_REPORT.md), [AUTOMATED_CURATION_REPORT.md](AUTOMATED_CURATION_REPORT.md), [KNOWLEDGE_COVERAGE_REPORT.md](KNOWLEDGE_COVERAGE_REPORT.md) |
| D — Verifikasi jawaban | Penjaga kutipan (sudah ada), penjaga Mode A anti-kutipan palsu, eskalasi `risk_level=high`, label bukti | [GEMINI_INTEGRATION_REPORT.md](GEMINI_INTEGRATION_REPORT.md) |
| Tata kelola manusia | Akun reviewer bernama, login email + kata sandi, aturan dua orang di server, reset centang saat isi diubah | [fiqh-policy.md](fiqh-policy.md), [BLUEPRINT_PLATFORM_TERPERCAYA.md](BLUEPRINT_PLATFORM_TERPERCAYA.md) |

## Tiga tingkat label bukti (selalu tampil ke pengguna)

| Label | Arti | Sumber |
| :--- | :--- | :--- |
| 🟢 Dari kitab, sudah diperiksa ulama | Semua kutipan melewati pemeriksaan dua orang | `review_level = scholar_reviewed` |
| 🟡 Dari kitab, dicek otomatis (belum diperiksa ulama) | Teks Arab asli dari Syamilah, lolos cek integritas & lisensi | `review_level = auto_checked` |
| 🔵 Penjelasan umum dari AI | Hanya untuk pertanyaan konsep; dilarang menyebut kitab/halaman | Mode A |
| ⚪ Belum ada rujukan | Pertanyaan hukum tanpa bukti → tidak dijawab | Abstain |

## Uji ujung-ke-ujung nyata (2026-12-27, PostgreSQL 16 lokal, bukan produksi)

- Enam kali `POST /admin/acquisition/run` (kuota lokal: 40 panggilan MCP, 60 embedding) menghasilkan **42 kitab ditemukan, 89 halaman disimpan, 80 tampil publik (auto_checked), 9 dikarantina** (semuanya "teks terlalu pendek"), 60 ber-embedding. Run terakhir berhenti dengan alasan `quota`, sesuai rancangan.
- Cakupan: shalat 29, thaharah 23, wudhu 20 (cukup); puasa 8 (tipis).
- "apa saja syarat sah wudhu menurut madzhab syafii?" → Mode B, `citation_coverage = 1.0`, 4 kutipan nyata (Fathul Qarib hal. 31, al-Muqaddimah al-Hadhramiyyah hal. 27, Matn Abi Syuja' hal. 3, Raudhatut Thalibin hal. 47), Arab verbatim dari DB, label 🟡, ±20 detik.
- "apa itu thaharah?" → karena bukti tersedia, sistem memilih Mode B (Fathul Qarib hal. 24, at-Tadzkirah hal. 9) dan bukan Mode A.
- Ini **uji integrasi**, bukan ukuran akurasi keagamaan; belum ada kutipan yang diperiksa ulama.

## Pencarian langsung saat ditanya (2026-12-29)

Ky.ai kini bekerja seperti asisten chat: user cukup bertanya, dan sumbernya dicari saat itu juga.

1. Gemini (flash-lite, saat klasifikasi) mengusulkan **frasa pencarian Arab** (mis. `فروض الوضوء`) dan **kata kunci Indonesia**. Ini hanya kata pencarian, bukan bukti.
2. Pencarian ke korpus lokal memakai kata-kata user; jika tidak ada hit yang jelas sesuai topik (cocok kata, atau kemiripan makna ≥ 0,68), pencarian diulang dengan frasa Arab.
3. Jika korpus belum punya bukti kuat, Ky.ai **mencari di Syamilah MCP saat itu** (maks. 4 halaman, ±16 detik). Halaman melewati aturan yang sama dengan pengambilan terjadwal: lisensi klasik (≤ 1350 H), cek integritas/provenance, karantina, kuota harian, jeda darurat. Yang lolos langsung di-embedding lalu dipakai menjawab, berlabel 🟡 "dicek otomatis".
4. Bersamaan, Ky.ai mencari **PISS-KTB** lewat feed resmi Blogger dan menampilkan **penunjuk saja** (judul, tautan, tahun, label, nama kitab yang dirujuk). Isi tanya-jawabnya tidak disimpan, dikutip, atau diringkas sampai ada izin tertulis. Kitab yang dirujuk PISS-KTB dimasukkan antrean untuk dicari di Syamilah.
5. Jawaban disusun Gemini 3.5 Flash (*thinking* minimal, ±16 detik). Jika Flash sibuk, satu percobaan ulang memakai Gemini Flash-Lite; model yang benar-benar dipakai tercatat di `model_info.answer_model`.
6. Penjaga kutipan tetap berlaku: jika jawaban tidak didukung kutipan, Ky.ai tidak menjawab.

Uji nyata (PostgreSQL lokal, bukan produksi): "apa saja yang membatalkan puasa?" dan "apakah menyentuh lawan jenis membatalkan wudhu?" terjawab dari halaman Syamilah yang diambil saat itu, beserta 3 tautan PISS-KTB yang relevan; "hukum shalat jumat bagi musafir" tetap tidak dijawab karena halaman yang ditemukan tidak mendukung jawaban. Total waktu 25–47 detik per pertanyaan baru; pertanyaan berikutnya pada topik yang sama jauh lebih cepat.
