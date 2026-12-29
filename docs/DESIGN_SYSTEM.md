# Sistem Desain Ky.ai — "Malam Pesantren"

> 2026-12-29. Tema gelap ala ruang kerja kreatif (sidebar kiri, kotak tanya besar, peluncur topik), dengan identitas NU: hijau, emas bintang, dan pola bintang segi delapan. Logo final menyusul; sementara memakai tanda "Ky" di dalam bintang segi delapan (`KyMark` di `frontend/src/components/layout/icons.tsx`).

## Dasar analisis

Dihasilkan dengan skill `ui-ux-pro-max` (`--design-system` dan `--domain color|style|typography`):

- **Gaya:** "AI-Native UI" (sedikit hiasan, kotak tanya menonjol, kartu konteks) + "Accessible & Ethical" (kontras 4.5:1, fokus terlihat, target sentuh 44px, menghormati *reduced motion*).
- **Warna:** database skill **tidak punya** palet Islam/NU. Palet "Religious Organization" yang ada berbasis ungu + emas; palet gelap hijau + emas (#15803D / #D97706 di latar #0F172A) paling dekat. Palet di bawah adalah racikan sendiri dari arah itu, disesuaikan dengan hijau dan emas lambang NU.
- **Huruf:** pasangan "Arabic Elegant" (Noto Naskh Arabic) untuk teks Arab, dengan cadangan Amiri / Scheherazade. Teks latin memakai Inter / font sistem.

## Palet

| Token | Nilai | Dipakai untuk |
| :--- | :--- | :--- |
| `--surface-bg` | `#0A110F` | Latar halaman (hijau-hitam) |
| `--surface-sidebar` | `#0D1613` | Sidebar |
| `--surface-card` | `#121F1B` | Kartu, kotak isian |
| `--surface-subtle` | `#182A24` | Hover, latar sekunder |
| `--surface-border` | `#24392F` | Garis tepi |
| `--ink-primary` | `#ECF3EF` | Teks utama |
| `--ink-secondary` | `#A9BBB2` | Teks pendukung |
| `--accent-primary` | `#34C07A` | Hijau NU di layar gelap: tautan, tombol utama (teks `--on-accent` `#03130B`) |
| `--accent-deep` | `#0E8A44` | Hijau NU pekat: lingkaran logo |
| `--gold` | `#D9AE3A` | Emas bintang: tombol "Tanya", "Pertanyaan baru", judul prinsip, cincin fokus (teks `--on-gold` `#1A1405`) |

Warna status (amber/emerald/red/sky/stone) dipetakan ulang di `@theme` (`globals.css`) supaya "-50" menjadi latar gelap berwarna dan "-900" menjadi teks terang. Dengan begitu label bukti 🟢🟡🔵⚪ tetap konsisten di tema gelap.

## Ciri khas Ky.ai

- Salam **السَّلَامُ عَلَيْكُمْ** berwarna emas di atas judul beranda.
- Pola kisi bintang segi delapan (khatam) yang sangat samar di latar, plus cahaya hijau/emas lembut.
- Peluncur topik fiqih (Thaharah, Shalat, Puasa, Zakat, Haji, Nikah, Cari Kitab), bukan alat kreatif.
- Strip "Rujukan Ky.ai berasal dari": Maktabah Syamilah dan reviewer kyai/ustadz.
- Pita "Beta publik" yang menjelaskan bahwa setiap jawaban diberi label asal rujukannya.
