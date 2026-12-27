# Public Beta Readiness Report — Ky.ai

> **Assessment Date:** 2026-12-27 (menggantikan penilaian 2026-12-23)
> **Status:** Perangkat lunak untuk pengisian korpus otomatis, dua mode jawaban, login reviewer, dan aturan dua orang **sudah selesai dan teruji secara lokal**. Versi ini **belum di-deploy** dan database produksi **belum terisi**. Beta publik **terbatas** layak dibuka setelah langkah B di [OWNER_ACTIONS.md](OWNER_ACTIONS.md) selesai, dengan label 🟡 "dicek otomatis, belum diperiksa ulama" tampil pada semua jawaban dari kitab.

| Gate | Status | Bukti nyata / yang memblokir |
| :---: | :---: | :--- |
| **A. Perangkat lunak, tes, build** | **LULUS** | `pytest` 224/224, `ruff` 0, `vitest` 47/47, `tsc` 0, `next build` 11 rute; satu head Alembic `20261227_0012` |
| **B. DB & pipeline (teknis)** | **LULUS (lokal)** | PG16 + pgvector lokal: migrasi `0001→0012` berhasil; akuisisi nyata Syamilah → 80 kutipan publik; embedding Gemini nyata; jawaban Mode B nyata dengan cakupan kutipan 1.0 |
| **C. Keamanan keagamaan** | **LULUS (dengan catatan)** | Jawaban hukum tanpa bukti → abstain; Mode A dilarang menyebut kitab atau halaman (uji adversarial); topik berat → eskalasi; pertanyaan berisi upaya prompt injection → abstain. Catatan: Mode A masih bisa memuat kata normatif halus (lihat KNOWN_LIMITATIONS) |
| **D. Deploy cloud** | **BELUM** | Backend/frontend versi lama sudah ada di Vercel, tetapi migrasi `0010–0012` dan env baru (`JWT_SECRET_KEY`, `ACQUISITION_CRON_SECRET`) belum terpasang. Lihat OWNER_ACTIONS §B |
| **E. Korpus produksi** | **BELUM (otomatis setelah D)** | Produksi masih 0 kutipan. Setelah deploy, cron mengisi korpus otomatis dalam batas kuota harian (default 300 panggilan MCP, 500 embedding per hari) |
| **F. Pemeriksaan ulama** | **BELUM** | Belum ada kutipan `scholar_reviewed`. Belum ada akun kyai/ustadz terdaftar maupun Dewan Reviewer |

**Tidak boleh diklaim:** beta untuk publik tanpa batasan, "fatwa", "resmi NU", atau akurasi keagamaan terukur. Metrik akurasi nyata menunggu bank soal yang ditinjau ulama.
