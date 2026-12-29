# Tindakan Pemilik Proyek — Ky.ai

> **Diperbarui:** 2026-12-27. Hanya berisi hal yang **tidak bisa** dikerjakan otomatis (kredensial, keputusan hukum, dan keputusan keilmuan). Semua yang lain sudah otomatis.

## A. Keamanan (segera)

1. **Rotasi `GEMINI_API_KEY`.** Saat pengujian lokal, sebagian kunci sempat tercetak di output terminal lokal agent (tidak terkirim ke layanan luar). Buat kunci baru di Google AI Studio, lalu ganti di `.env` lokal dan di Environment Variables proyek Vercel backend.
2. **Jangan commit `docs/Neon.txt`.** File ini (perubahan lokal Anda yang belum di-commit) berisi kredensial database. Versi yang sudah di-commit tidak berisi kredensial. Disarankan: `git rm --cached docs/Neon.txt`, tambahkan ke `.gitignore`, lalu simpan kredensial hanya di pengelola rahasia / env Vercel.

## B. Deploy (kredensial Anda)

3. Jalankan migrasi produksi `20261227_0010 → 0011 → 0012` (dari `backend/`: `alembic upgrade head` dengan `DATABASE_URL` Neon). Ambil backup Neon dulu.
4. Set env backend di Vercel:
   - `JWT_SECRET_KEY` (acak ≥ 32 karakter) dan `JWT_ALGORITHMS=HS256` → mengaktifkan login reviewer email + kata sandi.
   - `ACQUISITION_CRON_SECRET` (acak) dan `CRON_SECRET` dengan nilai **sama** (dipakai Vercel Cron harian).
   - Opsional: harga per 1 juta token Gemini (lihat `docs/GEMINI_INTEGRATION_REPORT.md`) agar biaya tampil di dasbor; tanpa ini biaya tampil "belum diatur".
5. GitHub → Settings → Secrets: `KYAI_BACKEND_URL` (**sudah diatur** 2026-12-29) dan `ACQUISITION_CRON_SECRET` (nilai sama dengan di Vercel; isi dengan `gh secret set ACQUISITION_CRON_SECRET --repo AkyasFareed/ky.ai` lalu tempel nilainya). Workflow `.github/workflows/acquisition-cron.yml` lalu berjalan tiap 30 menit dan menyambung hingga 6 putaran selama antrean belum habis, jadi tombol "Jalankan sekarang" tidak perlu ditekan berulang. Selama secret ini belum ada, workflow sengaja gagal (merah) supaya terlihat.
6. Buat akun admin pertama: `cd backend && .venv/bin/python -m app.scripts.create_reviewer --email <email> --name "<nama>" --role admin` (kata sandi diminta interaktif). Akun lain (kurator, kyai/ustadz) dibuat dari halaman `/admin/reviewers`.
7. Deploy frontend & backend (Vercel), lalu buka `/admin` → tekan **Jalankan sekarang** sekali untuk memastikan pengambilan otomatis berjalan.

## C. Keputusan hukum & sumber

8. **Kebijakan lisensi Syamilah (sudah Anda pilih: "Klasik otomatis").** Syamilah **tidak** menyediakan tahun wafat secara eksplisit; sistem memakai filter `date_to` Syamilah sebagai batas atas tahun wafat (≤ 1350 H). Perilaku ini teruji langsung pada beberapa pengarang, tetapi tidak didokumentasikan resmi oleh Syamilah. Jika Anda tidak menerima ini sebagai bukti, set `ACQUISITION_PD_TRUST_SHAMELA_DATE_FILTER=false` (semua kitab lalu menunggu persetujuan per kitab di dasbor).
9. **PISS-KTB:** kirim permintaan izin tertulis ke admin PISS-KTB untuk mengindeks dan menampilkan tanya-jawab dengan atribusi. Sampai ada izin, sistem hanya menyimpan judul + tautan dan memakai rujukan kitabnya untuk mencari di Syamilah (sesuai pilihan Anda).

## D. Keputusan keilmuan (Dewan Reviewer)

10. Tetapkan anggota awal Dewan Reviewer dan daftarkan akun **Reviewer Ilmiah** untuk kyai/ustadz.
11. Tetapkan Daftar Kitab Mu'tabarah & tier final dan urutan tarjih (Blueprint §2.3 dan §8). Ini adalah syarat Fase 2.
12. Tinjau sampel jawaban berlabel "dicek otomatis" secara berkala; laporkan yang keliru (fitur laporan publik dijadwalkan di Fase 3).

## E. Yang TIDAK perlu Anda lakukan

Mengunggah kitab, mengetik teks Arab, membuat pasangan tanya-jawab, melatih model, membuat embedding, atau menyetujui kutipan satu per satu. Semua berjalan otomatis dan bisa dijeda dari `/admin`.
