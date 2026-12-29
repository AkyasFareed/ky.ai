# Known Limitations & Open Risks — Ky.ai

## 2026-12-29 — Pencarian langsung

- **Model jawaban: Gemini 3.5 Flash-Lite** (keputusan pemilik, 2026-12-29). API key Ky.ai masih paket gratis, dan di paket itu Gemini 3.5 Flash hanya boleh 20 permintaan per hari (HTTP 429 setelahnya). Flash-Lite kuotanya jauh lebih besar dan lebih cepat, tetapi penalarannya lebih sederhana. Penjaga kutipan tetap sama. Jika Flash-Lite gagal, ada satu percobaan dengan Flash yang dilaporkan di `model_info.answer_model`. Untuk kembali ke Flash: aktifkan billing, lalu set `GEMINI_GROUNDED_MODEL=` (kosong).
- Jika halaman kitab yang ditemukan tidak membahas pertanyaannya (contoh: "apa saja yang membatalkan puasa?" hanya menemukan pembuka Kitab ash-Shiyam), Ky.ai tidak menjawab. Ini perilaku yang benar, tetapi pesannya masih terdengar seperti kerusakan.

- Pertanyaan pada topik yang belum ada di korpus butuh 25–47 detik (pencarian Syamilah + penyusunan jawaban). Batas Vercel 60 detik; jika Gemini atau Syamilah sedang sibuk, Ky.ai berterus terang tidak menjawab dan pertanyaan berikutnya mencoba lagi.
- Peringatan "perkara sensitif" muncul untuk seluruh jawaban bila salah satu halaman yang dikutip menyebut perkara berat (mis. talak) di bagian mana pun halamannya. Ini sengaja konservatif, tetapi bisa terasa berlebihan pada soal ringan.
- Hasil PISS-KTB disaring berdasarkan judul/label; pencarian Blogger tidak sempurna, jadi kadang ada tautan yang kurang tepat atau tidak ada tautan sama sekali.


## Pembaruan 2026-12-27 (fitur otonom & Fase 1)

1. **Korpus otomatis belum diperiksa ulama.** Semua kutipan hasil akuisisi berlabel `auto_checked` ("dicek otomatis, belum diperiksa ulama"). Jalur untuk menaikkan kutipan auto_checked menjadi `scholar_reviewed` lewat review manusia belum dibuat (rencana Fase 3).
2. **Tahun wafat pengarang tidak disediakan Syamilah.** Kebijakan "klasik otomatis" memakai filter `date_to` Syamilah sebagai batas atas tahun wafat. Perilaku ini teruji tetapi tidak didokumentasikan resmi oleh Syamilah. Bisa dimatikan dengan `ACQUISITION_PD_TRUST_SHAMELA_DATE_FILTER=false`.
3. **Edisi & penerbit** tidak diberikan Syamilah, jadi kolomnya tetap kosong (tidak dikarang).
4. **Mode A** hanya memblokir vonis hukum eksplisit. Kata normatif halus masih bisa muncul, sedangkan `general_context` memblokir semua kosakata hukum.
5. **Latensi Gemini:** `gemini-3.5-flash` di Mode B memakan ±20 detik di uji lokal, dan di uji lain kadang jauh lebih lama. Fungsi Vercel dibatasi 60 detik, dan sistem punya tenggat LLM 50 detik yang berakhir dengan abstain jujur. Mode A dan klasifikasi memakai `gemini-3.5-flash-lite` (0,9–4,5 detik).
6. **Kuota harian** dihitung tanpa penguncian atomik antar-instance serverless, jadi bisa sedikit terlampaui. Panggilan embedding dokumen dari pipeline akuisisi belum ikut tercatat di dasbor biaya.
7. **Biaya Gemini** tampil "belum diatur" sampai harga per token diisi di env.
8. **PISS-KTB** hanya berupa penunjuk (judul + tautan + rujukan kitab), tanpa teks penuh, sampai ada izin tertulis. Ekstraksi rujukan kitab bersifat heuristik: judul yang salah eja bisa terpotong, dan kitab yang ditulis dalam kurung tanpa nomor halaman bisa ikut tersamarkan seperti nama orang.
9. **Laporan kesalahan (🚩) dari publik** masih placeholder jujur; belum disimpan ke server (Fase 3).
10. **Rate limit login** memakai limiter global (30 tulis/menit per klien); belum ada penguncian per akun.

## Catatan lama (2026-12-23)

This document tracks all honest technical, operational, and domain limitations as of 2026-12-23.

1. **Zero Persistent Real Curated Passages in Production DB:**
   - The live E2E test successfully acquired, reviewed, imported, embedded, and answered against a real classical Shamela passage (*المنهاج القويم شرح المقدمة الحضرمية*, `book_id=9973`, `page_id=33`) in an ephemeral Podman PG16 container, which was cleaned up on exit.
   - Real curated kitab/fatwa passages must be reviewed and imported into the persistent production database by human reviewers before public launch.
2. **Provisional Synthetic IR Benchmark Only:**
   - `backend/app/retrieval/evaluation.py` has been verified on a 10-category **provisional synthetic** suite (`Recall@5=1.0`, `MRR@10=1.0`, `nDCG@10=1.0`). Real-world classical fiqh retrieval metrics await a scholar-curated evaluation dataset.
3. **Live `gemini-3.5-flash` Answer Latency (~27 seconds):**
   - Live grounded JSON generation took `26.91s` during E2E testing. Default `GEMINI_ANSWER_TIMEOUT_SEC` has been raised to `45.0s`. For faster interactive beta UX, operators can switch `GEMINI_ANSWER_MODEL` to `gemini-3.5-flash-lite` via environment variable.
4. **Cloud Infrastructure Not Yet Live-Provisioned:**
   - Neon (Managed PG16 + `pgvector`), Render (`render.yaml`), Vercel (`frontend/vercel.json`), Cloudflare R2 private bucket, and production OIDC IdP (`RS256` JWKS) require project owner accounts and credentials.
5. **Cloudflare R2 & Telegram Notifier Not Live-Tested Against Real Cloud Accounts:**
   - `r2_provider.py` (AWS SigV4 presigned URLs) and `telegram.py` (optional non-authoritative alerts) are unit-tested locally but not yet verified against live Cloudflare R2 or Telegram Bot credentials.
6. **Missing Page Scans for Shamela-Only Imports:**
   - Shamela MCP provides digital Arabic text and bibliographic pointers, not scanned page images. The Living References Viewer (`/references/[passageId]`) handles missing scans honestly until licensed scans are uploaded to R2 and linked via `pages` + `page_anchors`.
7. **Deferred Features & Low-Priority Polish:**
   - Interactive PDF canvas rendering and polygon anchor overlays (current viewer supports normalized rectangular `page_anchors`).
   - Automated OCR pipelines (excluded by design without human verification).
   - Low-priority DB schema polish: removing 3 duplicate unique indexes (`ix_*` vs `uq_*`), `JSON -> JSONB`, `updated_at` DB triggers, and automated PostgreSQL CI job alongside SQLite `pytest`.
