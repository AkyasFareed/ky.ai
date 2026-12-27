# Blueprint Ky.ai — Platform AI Keislaman yang Handal, Kredibel & Tanpa Manipulasi

> **Tanggal:** 2026-12-27
> **Lingkup:** Breakdown konsep, ide, dan alur kerja Ky.ai: kondisi sekarang, arah yang dituju, dan langkah menuju ke sana.
> **Fokus fiqh tahap ini:** Madzhab Syafi'i menurut tradisi Nahdlatul Ulama (NU).
> **Dokumen terkait:** [architecture.md](architecture.md), [fiqh-policy.md](fiqh-policy.md), [source-policy.md](source-policy.md), [safety-policy.md](safety-policy.md), [PROGRESS_SUMMARY.md](PROGRESS_SUMMARY.md)

---

## 0. Ringkasan dalam Satu Halaman

**Ky.ai adalah pustakawan, bukan mufti.** Ky.ai tidak "berpendapat" sendiri. Tugasnya adalah:

1. **Mencari** dalil dan ibarat (kutipan kitab) dari sumber yang sudah diperiksa manusia.
2. **Menyusun** jawaban yang hanya merangkum sumber-sumber tersebut, dengan kutipan Arab asli dan lokasi halamannya.
3. **Diam** (tidak menjawab) jika sumbernya tidak ada, lalu mengarahkan penanya ke kyai.
4. **Belajar** dari koreksi reviewer (kyai/asatidz) secara terbuka, tercatat, dan bisa dibatalkan. Ky.ai tidak pernah belajar diam-diam.

Tiga janji yang tidak boleh dilanggar:

| Janji | Artinya bagi pengguna awam |
| :--- | :--- |
| **Bersumber** | Setiap kalimat hukum menunjuk ke kitab, juz, dan halaman yang bisa dicek. |
| **Diperiksa manusia** | Tidak ada teks yang tampil ke publik sebelum dicek reviewer manusia. |
| **Jujur & terbuka** | Bila tidak tahu, Ky.ai bilang tidak tahu. Setiap perubahan tercatat dan bisa dilihat. |

---

## 1. Apa yang Sudah Ada Sekarang (Kondisi per Sprint 8)

Fondasi teknisnya sudah kuat. Hampir semua prinsip "anti-halusinasi" sudah ditanam di kode:

| Komponen | Sudah ada | Lokasi |
| :--- | :--- | :--- |
| Koneksi ke Maktabah Syamilah (MCP) | Ya, live `mcp.shamela.ws`, 4 tools read-only | `backend/app/integrations/shamela/` |
| Karantina data (staging) sebelum publik | Ya, hasil Syamilah tidak pernah langsung tampil | `ingestion_staging_records`, `curation_service.py` |
| 5 gerbang verifikasi terpisah | Ya (metadata, teks Arab, terjemahan, atribusi ulama, lisensi) | `source-policy.md` §4 |
| Teks Arab asli tidak bisa diubah | Ya (`extra="forbid"` + cek di service) | `schemas/ingestion.py` |
| Pencarian hybrid (kata kunci + makna) | Ya (PostgreSQL FTS + pgvector + RRF) | `backend/app/retrieval/` |
| Jawaban "cari dulu, baru tulis" | Ya, abstain tanpa memanggil AI jika bukti kosong | `answers/service.py` |
| Penjaga kutipan (citation guard) | Ya, ID kutipan palsu dibuang, kartu kutipan 100% dari DB | `answers/verifier.py` |
| Eskalasi topik berat (talak, waris, dll.) | Ya | `answers/policy.py` |
| Living References (scan halaman kitab) | Ya, viewer siap; scan belum ada | `/references/[passageId]` |
| Jejak audit (audit trail) | Ya, `audit_events` append-only | `models/system.py` |
| Reviewer: Approve / Minta Koreksi / Tolak | Ya | `/admin/review` |

### Celah yang Ditemukan (Gap Analysis)

| # | Celah | Dampak | Prioritas |
| :--- | :--- | :--- | :--- |
| G1 | **Belum ada konsep "hierarki kitab mu'tabarah NU"**. Semua kitab Syafi'i dianggap setara. | Jawaban bisa mengutip pendapat *marjuh* (lemah) sejajar dengan *mu'tamad*. | Tinggi |
| G2 | **Belum ada entitas "Kyai/Ulama" (scholar registry)**. `scholarly_attribution_verified` hanya boolean, tanpa *siapa* yang memverifikasi. | Klaim "sudah dicek ulama" tidak bisa dipertanggungjawabkan. | Tinggi |
| G3 | **Keputusan Bahtsul Masail (LBM NU) belum punya alur khusus**. `SourceType.BAHTSUL_MASAIL` ada, tetapi tanpa metadata muktamar/munas, nomor keputusan, dan *ibarat* rujukannya. | Sumber paling otoritatif bagi warga NU belum termanfaatkan. | Tinggi |
| G4 | **Review masih bisa dilakukan satu orang** (tidak ada aturan "empat mata"). | Rentan kesalahan atau manipulasi oleh satu reviewer. | Tinggi |
| G5 | **Koreksi reviewer hanya pada data staging**, belum pada *jawaban AI* yang sudah tampil. | AI tidak bisa "belajar" dari jawaban yang salah. | Tinggi |
| G6 | **Belum ada siklus belajar (feedback loop)** dan versi "kecerdasan" (prompt, bobot ranking, glosarium). | Kualitas stagnan; perbaikan tidak terukur. | Sedang |
| G7 | **UI berbahasa Inggris dan penuh istilah teknis** ("Bearer JWT", "Stage results", "Shamela MCP", "Grounded Answer"). | Kyai/reviewer non-IT kesulitan; pengguna awam bingung. | Tinggi |
| G8 | **Audit log belum anti-rusak (tamper-evident)** dan belum ada halaman transparansi publik. | Klaim "tanpa manipulasi" belum bisa dibuktikan ke publik. | Sedang |
| G9 | **Default 4 madzhab** di `fiqh-policy.md`, padahal fokus saat ini hanya Syafi'i (NU). | Ekspektasi pengguna tidak sesuai isi korpus. | Rendah |
| G10 | **Korpus nyata masih 0 passage** di database produksi. | Semua jawaban publik saat ini abstain. | Tinggi (operasional) |

---

## 2. Konsep Inti

### 2.1 Pustakawan, Bukan Mufti

Ky.ai **tidak melakukan ijtihad** dan **tidak mengeluarkan fatwa pribadi**. Posisinya seperti santri senior yang ditanya, lalu menjawab: *"Dalam kitab Fathul Mu'in, bab sekian, disebutkan begini... Untuk kasus Anda yang spesifik, silakan sowan ke kyai."*

### 2.2 Metode Istinbath ala NU sebagai "Mesin Berpikir"

NU memiliki sistem pengambilan hukum yang baku (Keputusan Munas Alim Ulama NU, Bandar Lampung 1992). Ky.ai meniru **urutan kehati-hatiannya**, bukan kewenangannya:

```mermaid
flowchart TD
    Q[Pertanyaan pengguna] --> A{Ada keputusan<br/>Bahtsul Masail NU<br/>yang terverifikasi?}
    A -- Ya --> R1[Tampilkan keputusan LBM<br/>+ ibarat kitab rujukannya]
    A -- Tidak --> B{Ada qaul/wajah<br/>eksplisit di kitab<br/>mu'tabarah Syafi'i?<br/>Metode QAULI}
    B -- Ya, satu pendapat --> R2[Tampilkan qaul + ibarat]
    B -- Ya, beberapa pendapat --> T[Tampilkan semuanya,<br/>tandai mana yang mu'tamad<br/>menurut hierarki NU]
    B -- Tidak --> C[ILHAQI dan MANHAJI<br/>= wilayah ijtihad kolektif]
    C --> X[Ky.ai TIDAK menjawab sendiri.<br/>Abstain + rujuk ke kyai/LBM]
```

> **Penting:** Ky.ai hanya berjalan di jalur **qauli** (mengutip pendapat yang sudah tertulis). *Ilhaqul masail bi nadhairiha* (analogi kasus) dan *manhaji* adalah wewenang forum ulama. AI tidak boleh melakukannya walaupun secara teknis mampu.

### 2.3 Hierarki Sumber (Tingkat Kepercayaan)

Setiap sumber diberi **tingkat (tier)** yang ditetapkan oleh Dewan Reviewer, bukan oleh AI atau programmer:

| Tier | Jenis Sumber | Contoh | Perlakuan di Jawaban |
| :---: | :--- | :--- | :--- |
| **1** | Keputusan resmi forum ulama NU | Ahkamul Fuqaha (Keputusan Muktamar, Munas, Konbes NU), keputusan LBM PBNU/PWNU | Ditampilkan pertama, label "Keputusan Bahtsul Masail NU" |
| **2** | Kitab *mu'tamad* tingkat utama madzhab Syafi'i | Karya Imam an-Nawawi dan ar-Rafi'i; Tuhfatul Muhtaj (Ibn Hajar), Nihayatul Muhtaj (ar-Ramli) | Label "Pendapat yang dipegang (mu'tamad)" |
| **3** | Kitab *mu'tabarah* yang lazim di pesantren NU | Fathul Mu'in, I'anatut Thalibin, Fathul Qarib, Hasyiyah al-Bajuri, al-Minhaj al-Qawim, Bughyatul Mustarsyidin | Label "Kitab rujukan pesantren" |
| **4** | Pendapat kyai/ulama NU yang terdokumentasi | Pernyataan tertulis yang ditandatangani, ceramah yang ditranskrip dan disetujui kyai yang bersangkutan | Label "Penjelasan Kyai [nama]", selalu disertai ibarat kitab yang beliau rujuk |
| **5** | Al-Qur'an & Hadits (sebagai dalil) | Ayat & hadits **yang dikutip di dalam kitab Tier 1–3** | Hanya ditampilkan sebagai dalil yang dikutip ulama, **bukan** diolah sendiri oleh AI |

> **Catatan desain:** Al-Qur'an dan Hadits diletakkan sebagai dalil yang *dibawa oleh kitab*, bukan sumber yang ditafsirkan langsung oleh AI. Ini sesuai larangan ijtihad mandiri di `fiqh-policy.md` §2.5. Daftar kitab dan urutan tarjih di atas **adalah usulan awal**. Penetapan finalnya wajib oleh Dewan Reviewer dan dicatat sebagai keputusan yang ber-versi (lihat §4.3).

### 2.4 Kyai sebagai Sumber: Aturan Ketat

Pendapat kyai **sangat berharga sekaligus paling rawan disalahgunakan** (dicatut namanya). Aturannya:

1. **Hanya kyai yang terdaftar** di *Scholar Registry* (nama, pesantren/lembaga, bidang keahlian, sanad keilmuan bila ada, kontak verifikasi).
2. **Hanya pernyataan yang disetujui langsung oleh kyai yang bersangkutan** (persetujuan tercatat, bisa berupa tanda tangan digital atau konfirmasi via akun reviewer beliau sendiri).
3. **AI tidak boleh merangkai "pendapat kyai" sendiri.** Yang tampil adalah kutipan verbatim pernyataan beliau.
4. **Kyai bisa mencabut** pernyataannya kapan saja. Status pernyataan menjadi "ditarik", dan riwayatnya tetap tersimpan.
5. **Pendapat kyai tidak menggantikan ibarat.** Setiap pernyataan wajib menyertakan kitab yang beliau jadikan rujukan, kecuali secara eksplisit berupa nasihat/tausiyah (dilabeli berbeda).

### 2.5 Definisi "Tanpa Manipulasi"

"Tanpa manipulasi" harus bisa **dibuktikan**, bukan sekadar diklaim. Ky.ai mendefinisikannya sebagai 8 jaminan teknis:

| # | Jaminan | Cara Membuktikannya |
| :---: | :--- | :--- |
| M1 | Teks Arab asli tidak pernah diubah | Hash SHA-256 per passage ditampilkan; bisa dicocokkan dengan Syamilah |
| M2 | Tidak ada kutipan karangan AI | Kartu kutipan dibangun 100% dari database, bukan dari teks AI (sudah ada) |
| M3 | Tidak ada pendapat yang disembunyikan | Jika ada khilaf di sumber terverifikasi, semua pendapat wajib tampil (lihat §3.4) |
| M4 | Tidak ada keputusan satu orang | Minimal 2 reviewer berbeda untuk setiap publikasi (aturan "empat mata") |
| M5 | Semua perubahan tercatat & tidak bisa dihapus | Audit log berantai hash (hash chain); halaman "Riwayat Perubahan" publik |
| M6 | Tidak ada instruksi tersembunyi | System prompt dan aturan ranking dipublikasikan dan ber-versi |
| M7 | Tidak ada konten berbayar/titipan | Kebijakan tertulis: tidak ada sponsor yang memengaruhi urutan sumber; deklarasi konflik kepentingan reviewer |
| M8 | Setiap jawaban bisa ditelusuri | Setiap jawaban punya "kartu identitas": versi model, versi prompt, ID sumber, waktu |

---

## 3. Alur Kerja (Workflow) End-to-End

### 3.1 Gambaran Besar

```mermaid
flowchart LR
    subgraph AKUISISI["① Akuisisi"]
        S[Maktabah Syamilah MCP] --> ST[(Karantina / Staging)]
        BM[Dokumen Bahtsul Masail NU] --> ST
        KY[Pernyataan Kyai] --> ST
    end
    subgraph VERIFIKASI["② Verifikasi Manusia"]
        ST --> R1[Reviewer 1:<br/>cek teks & metadata]
        R1 --> R2[Reviewer 2 / Kyai:<br/>cek atribusi & hukum]
        R2 --> PUB[(Perpustakaan<br/>Terverifikasi)]
    end
    subgraph MENJAWAB["③ Menjawab"]
        U[Pengguna bertanya] --> CARI[Cari di Perpustakaan<br/>Terverifikasi]
        CARI --> CUKUP{Bukti cukup?}
        CUKUP -- Tidak --> DIAM[Tidak menjawab +<br/>rujuk ke kyai]
        CUKUP -- Ya --> AI[AI merangkum<br/>HANYA dari bukti]
        AI --> JAGA[Penjaga Kutipan]
        JAGA --> TAMPIL[Jawaban + kutipan Arab<br/>+ halaman kitab]
    end
    subgraph BELAJAR["④ Belajar dari Koreksi"]
        TAMPIL --> LAPOR[Pengguna: 'Laporkan'<br/>Reviewer: 'Koreksi']
        LAPOR --> ANTRE[(Antrean Koreksi)]
        ANTRE --> PUTUS[Dewan Reviewer<br/>memutuskan]
        PUTUS --> PERBAIKI[Perbaikan ber-versi]
        PERBAIKI --> PUB
        PERBAIKI --> AI
    end
    PUB --> CARI
```

### 3.2 Alur ① Akuisisi Sumber

| Langkah | Siapa | Apa yang terjadi | Status saat ini |
| :--- | :--- | :--- | :--- |
| 1 | Kurator | Mencari kitab di Syamilah lewat kata kunci Arab | ✅ Ada |
| 2 | Sistem | Hasil masuk **karantina**, tidak bisa dilihat publik | ✅ Ada |
| 3 | Sistem | Deteksi duplikat (`dedup_key`), hitung hash teks | ✅ Ada |
| 4 | Sistem | Menandai **tier kitab** otomatis dari *Daftar Kitab Mu'tabarah* (G1) | 🔲 Baru |
| 5 | Kurator | Mengunggah dokumen Bahtsul Masail (PDF/scan) + mengisi metadata forum, tahun, nomor keputusan (G3) | 🔲 Baru |
| 6 | Kyai | Mengirim pernyataan melalui formulir sederhana (teks/rekaman suara yang ditranskrip) (G2) | 🔲 Baru |

### 3.3 Alur ② Verifikasi Manusia (Diperketat)

```mermaid
stateDiagram-v2
    [*] --> Karantina
    Karantina --> CekTeks: Reviewer A mengambil
    CekTeks --> CekHukum: Teks Arab, metadata & terjemahan OK
    CekTeks --> MintaKoreksi: Ada salah
    CekHukum --> Disetujui: Reviewer B (orang berbeda,<br/>peran scholar_reviewer) setuju
    CekHukum --> MintaKoreksi: Atribusi/hukum keliru
    CekHukum --> Sengketa: Reviewer A & B tidak sepakat
    Sengketa --> DewanReviewer: Diputuskan musyawarah (≥3 orang)
    DewanReviewer --> Disetujui
    DewanReviewer --> Ditolak
    MintaKoreksi --> Karantina
    Disetujui --> Terbit: Lisensi OK
    Terbit --> [*]
    Ditolak --> [*]
```

**Aturan baru:**

- **Empat mata (G4):** Gerbang `text_transcription_verified` dan `scholarly_attribution_verified` **tidak boleh** dicentang oleh akun yang sama. Diterapkan di backend (bukan hanya di UI).
- **Siapa yang memverifikasi tercatat (G2):** boolean diganti/didampingi kolom `*_verified_by` (ID reviewer) + `*_verified_at`.
- **Gerbang atribusi hukum** hanya bisa dicentang oleh peran `scholar_reviewer` (kyai/ustadz terdaftar), bukan `curator`.
- **Dissent tercatat:** Reviewer yang tidak setuju bisa menulis catatan beda pendapat. Catatan ini disimpan dan tidak dihapus walau keputusan akhir berbeda.

### 3.4 Alur ③ Menjawab Pertanyaan

| Tahap | Proses | Aturan anti-manipulasi |
| :--- | :--- | :--- |
| 1. Pahami | Deteksi bahasa, istilah fiqh, topik berat | Topik berat (talak, waris, hak asuh, dll.) → **selalu** tampil saran sowan ke kyai |
| 2. Cari | Hybrid search hanya di Perpustakaan Terverifikasi, dengan **bobot tier** (Tier 1 paling atas) | Bobot tier adalah konfigurasi publik ber-versi, bukan angka tersembunyi |
| 3. Timbang | Cek kecukupan bukti (`sufficient` / `low_confidence` / `insufficient_evidence`) | Bukti tidak cukup → **tidak memanggil AI sama sekali** (sudah ada) |
| 4. Kelompokkan | Kelompokkan passage per pendapat. Jika ada lebih dari satu pendapat → **mode khilaf** | AI **dilarang memilih** pendapat; yang menandai *mu'tamad* adalah metadata hasil review manusia |
| 5. Rangkum | AI merangkum dalam bahasa Indonesia sederhana, setiap kalimat wajib punya ID kutipan | Instruksi AI dipublikasikan (M6) |
| 6. Jaga | Penjaga Kutipan membuang klaim tanpa sumber dan ID palsu; jika cakupan kutipan < ambang → abstain | Sudah ada; ambang ditampilkan di halaman transparansi |
| 7. Tampilkan | Jawaban + kutipan Arab verbatim + terjemahan terverifikasi + link halaman kitab + "kartu identitas jawaban" | Label jelas: mana kutipan kitab, mana rangkuman AI |

**Format jawaban standar (untuk pengguna awam):**

```
┌─────────────────────────────────────────────────────────┐
│ 🟢 Jawaban berdasarkan 3 rujukan yang sudah diperiksa   │
│                                                         │
│ RINGKASAN (disusun AI dari rujukan di bawah)            │
│ Menurut madzhab Syafi'i, syarat sah wudhu ada ... [1][2]│
│                                                         │
│ 📖 RUJUKAN KITAB                                        │
│ [1] Fathul Mu'in, Juz 1, hal. 32  — Kitab pesantren     │
│     «النص العربي الأصلي...»                             │
│     Terjemah: "..."  ✓ diperiksa Ust. A & Kyai B        │
│     [Lihat halaman kitab]                               │
│ [2] Keputusan Munas NU 19xx No. xx — Bahtsul Masail     │
│                                                         │
│ ⚖️ Ada perbedaan pendapat?  Tidak ditemukan.            │
│ ⚠️ Ini informasi, bukan fatwa. Untuk kasus Anda,        │
│    silakan bertanya kepada kyai setempat.               │
│                                                         │
│ [👍 Bermanfaat]  [🚩 Laporkan kesalahan]  [ℹ️ Detail]   │
└─────────────────────────────────────────────────────────┘
```

### 3.5 Alur ④ Belajar dari Koreksi ("Training Sendiri" yang Aman)

#### Klarifikasi Penting: "Belajar Sendiri" ≠ "Mengubah Diri Diam-Diam"

Jika AI mengubah pengetahuannya sendiri tanpa diperiksa, itu **bertentangan langsung** dengan janji "tanpa manipulasi". Kesalahan satu kali bisa menyebar ke ribuan jawaban tanpa ada yang tahu. Karena itu, Ky.ai memakai model **"belajar terawasi" (supervised self-improvement)**:

> **AI boleh mengusulkan perbaikan untuk dirinya sendiri secara otomatis, tetapi hanya manusia yang boleh menyetujuinya. Setiap perbaikan ber-versi, diuji dulu, dan bisa dibatalkan.**

#### Apa Saja yang Bisa "Dipelajari"

| Lapisan Belajar | Contoh | Cara Belajar | Risiko | Kapan |
| :--- | :--- | :--- | :--- | :--- |
| **L1. Isi perpustakaan** | Passage salah terjemah, salah atribusi | Koreksi → versi passage baru (yang lama diarsipkan, tidak dihapus) | Rendah | Fase 1 |
| **L2. Glosarium istilah** | "wudhu" = "الوضوء", "batal" = "نواقض" | Sistem mencatat pertanyaan yang gagal dijawab → mengusulkan sinonim → reviewer menyetujui | Rendah | Fase 1 |
| **L3. Bank soal uji (evaluation set)** | Pertanyaan + jawaban benar + passage yang seharusnya muncul | Setiap jawaban yang dikoreksi reviewer otomatis menjadi soal uji baru | Rendah | Fase 1 |
| **L4. Bobot pencarian** | Kitab Tier 2 harus lebih atas daripada Tier 3 | Kalibrasi otomatis terhadap bank soal (L3) → usulan bobot baru → disetujui admin | Sedang | Fase 2 |
| **L5. Contoh jawaban teladan (few-shot)** | Jawaban yang sudah disetujui kyai menjadi contoh gaya bagi AI | Kurasi manual dari jawaban berperingkat "teladan" | Sedang | Fase 2 |
| **L6. Fine-tuning model** | Melatih ulang model bahasa | **Ditunda.** Hanya jika L1–L5 sudah matang, hanya dari data yang disetujui, dan wajib lolos bank soal | Tinggi | Fase 4 (opsional) |

> **Mengapa L6 ditunda:** Fine-tuning membuat "pengetahuan" tersimpan di dalam bobot model yang **tidak bisa diaudit per kalimat**. Pendekatan retrieval (L1–L5) jauh lebih transparan: setiap perubahan bisa ditunjuk barisnya, siapa yang menyetujui, dan kapan. Untuk platform keagamaan, transparansi lebih penting daripada sedikit peningkatan kelancaran bahasa.

#### Siklus Belajar

```mermaid
flowchart TD
    A[Jawaban tampil ke publik] --> B{Umpan balik}
    B -- Pengguna: 🚩 Laporkan --> C[Antrean Koreksi]
    B -- Reviewer: ✏️ Koreksi --> C
    B -- Sistem: pertanyaan gagal dijawab --> D[Antrean Celah Pengetahuan]
    C --> E[Reviewer menilai:<br/>salah sumber? salah rangkuman?<br/>salah terjemah? kurang lengkap?]
    D --> F[Kurator mencari kitab<br/>yang relevan di Syamilah]
    E --> G[Usulan Perbaikan<br/>ber-versi]
    F --> G
    G --> H[Uji otomatis terhadap Bank Soal<br/>apakah ada yang jadi lebih buruk?]
    H -- Ada regresi --> E
    H -- Lolos --> I[Persetujuan 2 reviewer]
    I --> J[Terbit sebagai versi baru<br/>+ tercatat di Riwayat Perubahan publik]
    J --> K[(Bank Soal bertambah)]
    K --> H
    J --> A
```

**Kategori koreksi** (dipilih reviewer dengan tombol, bukan ketik bebas):

1. **Sumber salah/kurang tepat**: passage yang dikutip tidak relevan.
2. **Rangkuman AI keliru**: sumbernya benar tetapi AI salah merangkum.
3. **Terjemahan keliru**: terjemah Indonesia tidak sesuai teks Arab.
4. **Pendapat tidak lengkap**: ada pendapat lain yang seharusnya ditampilkan.
5. **Bukan pendapat mu'tamad**: yang ditampilkan pendapat lemah.
6. **Seharusnya tidak dijawab**: topik harus langsung dirujuk ke kyai.
7. **Jawaban sudah benar**: dijadikan contoh teladan (L5).

---

## 4. Desain Data Baru (Ringkas)

Tambahan skema untuk menutup celah G1–G8. Semua tabel lama tetap dipakai.

```mermaid
erDiagram
    scholars ||--o{ scholar_statements : "menyatakan"
    scholars ||--o{ review_actions : "melakukan"
    sources ||--o{ source_tiers : "diberi tier"
    bahtsul_masail_decisions ||--o{ decision_references : "merujuk"
    passages ||--o{ decision_references : "dirujuk"
    passages ||--o{ passage_versions : "riwayat"
    answer_logs ||--o{ answer_feedback : "menerima"
    answer_feedback ||--o{ correction_proposals : "menghasilkan"
    correction_proposals ||--o{ review_actions : "disetujui lewat"
    knowledge_config_versions ||--o{ answer_logs : "dipakai oleh"
    eval_cases }o--o{ passages : "mengharapkan"
```

| Tabel Baru | Isi Utama | Menutup Celah |
| :--- | :--- | :--- |
| `scholars` | Nama, lembaga/pesantren, bidang, sanad, status verifikasi identitas, deklarasi konflik kepentingan | G2 |
| `scholar_statements` | Teks verbatim, kitab rujukan, status (`draft`/`disetujui_kyai`/`ditarik`), bukti persetujuan | G2 |
| `source_tiers` | `source_id`/`book_id` → tier 1–5, alasan, disetujui oleh siapa, versi | G1 |
| `bahtsul_masail_decisions` | Forum (Muktamar/Munas/Konbes/LBM PWNU), tahun, tempat, nomor, soal (*su'al*), jawaban (*jawab*), status | G3 |
| `decision_references` | Keputusan → passage ibarat kitab yang dirujuk | G3 |
| `review_actions` | Siapa, kapan, gerbang apa, keputusan, catatan, catatan beda pendapat | G2, G4 |
| `passage_versions` | Snapshot passage setiap kali dikoreksi (tidak pernah ditimpa) | G5, M5 |
| `answer_logs` | Pertanyaan (tanpa data pribadi), passage yang dipakai, teks jawaban, versi konfigurasi, versi model | G5, M8 |
| `answer_feedback` | Laporan pengguna/reviewer + kategori koreksi | G5 |
| `correction_proposals` | Usulan perbaikan (passage/glosarium/bobot/teladan), status, hasil uji regresi | G6 |
| `knowledge_config_versions` | System prompt, bobot ranking per tier, ambang abstain, glosarium, versi (semver), status aktif | G6, M6 |
| `eval_cases` | Bank soal: pertanyaan, passage yang diharapkan, harus-abstain?, sumber kasus | G6 |
| `audit_events` (diperluas) | Tambah kolom `prev_hash` + `event_hash` (hash berantai) | G8 |

---

## 5. Peran & Hak Akses

| Peran | Siapa | Boleh | Tidak Boleh |
| :--- | :--- | :--- | :--- |
| **Pengguna Umum** | Masyarakat | Bertanya, membaca rujukan, melaporkan kesalahan | Mengubah apa pun |
| **Kurator** | Santri/mahasiswa terlatih | Mencari di Syamilah, mengisi metadata, mengecek teks Arab & terjemah | Menyetujui atribusi hukum; menerbitkan sendirian |
| **Reviewer Ilmiah** (`scholar_reviewer`) | Ustadz/kyai terdaftar | Semua tugas kurator + menyetujui atribusi hukum + menandai *mu'tamad* + menilai jawaban AI | Menyetujui hasil kerjanya sendiri (empat mata) |
| **Kyai Narasumber** | Kyai yang pendapatnya dikutip | Mengirim, menyetujui, dan mencabut pernyataannya sendiri | Mengubah pernyataan kyai lain |
| **Dewan Reviewer** | Kelompok ≥ 3 reviewer ilmiah | Memutus sengketa, menetapkan Daftar Kitab & tier, menyetujui perubahan konfigurasi AI | Menghapus riwayat |
| **Admin Teknis** | Tim IT | Operasional server, deploy | Mengubah isi keagamaan, gerbang verifikasi, atau tier |

> **Pemisahan kunci:** Admin teknis (orang IT) **tidak punya hak** mengubah konten keagamaan. Ini mencegah manipulasi dari sisi teknis.

---

## 6. Desain UI untuk Orang Non-IT

### 6.1 Prinsip

1. **Bahasa Indonesia sehari-hari**, istilah pesantren boleh, istilah IT dilarang. Contoh: "Stage results" → "Simpan ke antrean periksa"; "Grounded Answer" → "Jawaban dari kitab"; "Abstained" → "Belum ada rujukan".
2. **Satu layar, satu tugas.** Reviewer tidak melihat 20 tombol sekaligus.
3. **Warna seperti lampu lalu lintas**: 🟢 rujukan kuat, 🟡 rujukan terbatas, ⚪ belum ada rujukan.
4. **Huruf besar & kontras tinggi.** Banyak kyai membaca dari HP dengan ukuran huruf besar. Teks Arab minimal 22px dengan harakat jelas.
5. **Login tanpa token.** Tidak ada lagi "tempel Bearer JWT". Gunakan login Google atau kode OTP WhatsApp/email; peran diatur admin.
6. **Bisa dipakai di HP.** Reviewer diasumsikan memakai HP terlebih dahulu.

### 6.2 Penggantian Istilah (Wajib di Seluruh UI)

| Sekarang (UI) | Diganti Menjadi |
| :--- | :--- |
| Ask Ky.ai / Grounded Answer | Tanya Ky.ai / Jawaban dari Kitab |
| Abstained / Insufficient evidence | Belum ditemukan rujukan yang cukup |
| Low Confidence | Rujukan masih terbatas |
| Show Verbatim Arabic | Lihat teks Arab asli |
| Search Shamela MCP | Cari di Maktabah Syamilah |
| Stage results | Simpan untuk diperiksa |
| Staging review queue | Daftar yang perlu diperiksa |
| Source metadata verified | ✔ Judul, pengarang & halaman sudah benar |
| Arabic transcription verified | ✔ Teks Arab sama persis dengan kitab |
| Translation verified | ✔ Terjemahan sudah benar |
| Scholarly attribution verified | ✔ Isi hukum & penisbatan sudah diperiksa ulama |
| License approved | ✔ Boleh ditampilkan ke publik |
| Approve / Request Correction / Reject | Setujui / Minta Perbaikan / Tolak |
| Bearer JWT Token / Admin API Key | *(dihapus, diganti tombol "Masuk")* |
| Audit History | Riwayat pemeriksaan |

### 6.3 Layar Utama

**A. Layar Pengguna Umum (`/tanya`)**

```
┌──────────────────────────────────────┐
│  Ky.ai — Tanya Fiqih dari Kitab      │
│  Madzhab Syafi'i · Rujukan NU        │
│ ┌──────────────────────────────────┐ │
│ │ Tulis pertanyaan Anda...         │ │
│ └──────────────────────────────────┘ │
│            [  🔍 Tanya  ]            │
│                                      │
│  Contoh: • Apa saja yang membatalkan │
│            wudhu?                    │
│          • Bagaimana cara qadha      │
│            shalat?                   │
│                                      │
│  ℹ️ Ky.ai mengutip kitab, bukan      │
│     berfatwa. [Bagaimana Ky.ai       │
│     bekerja?]                        │
└──────────────────────────────────────┘
```

**B. Layar Reviewer: Mode Wizard (`/periksa`)**

Setiap item diperiksa dalam **3 langkah** dengan pertanyaan ya/tidak:

```
┌──────────────────────────────────────┐
│ Periksa Kutipan  (Langkah 1 dari 3)  │
│ ━━━━━━━━━━○○○○○○○○○○                 │
│                                      │
│ 📖 Fathul Mu'in · Juz 1 · Hal. 32    │
│                                      │
│   «  النص العربي الكامل هنا ...  »   │
│        [🔍 Buka di Syamilah]          │
│                                      │
│ Apakah teks Arab ini SAMA PERSIS     │
│ dengan kitab aslinya?                │
│                                      │
│  [ ✅ Ya, sama ]  [ ❌ Ada yang beda ]│
│                                      │
│  Langkah 2: Judul & halaman benar?   │
│  Langkah 3: Terjemahan benar?        │
└──────────────────────────────────────┘
```

Jika menekan "❌ Ada yang beda", muncul kotak catatan suara/teks. Reviewer cukup **bicara**: "Di baris kedua ada kata yang kurang." Sistem mentranskripsi dan menyimpan rekaman aslinya.

**C. Layar Kyai: Menilai Jawaban AI (`/nilai-jawaban`)**

```
┌──────────────────────────────────────┐
│ Pertanyaan: "Hukum tayamum karena    │
│ cuaca dingin?"                       │
│                                      │
│ Jawaban Ky.ai: ...                   │
│ Rujukan: [1] [2]                     │
│                                      │
│ Menurut Panjenengan, jawaban ini:    │
│  [ ✅ Sudah benar ]                   │
│  [ ✏️ Perlu diperbaiki ] → pilih:     │
│     ○ Kitabnya kurang tepat          │
│     ○ Ringkasannya keliru            │
│     ○ Terjemahannya keliru           │
│     ○ Ada pendapat lain yang kurang  │
│     ○ Bukan pendapat mu'tamad        │
│     ○ Sebaiknya tidak dijawab AI     │
│  [ ⭐ Jadikan contoh teladan ]        │
└──────────────────────────────────────┘
```

**D. Halaman Transparansi Publik (`/transparansi`)**

- Daftar kitab di perpustakaan + tier-nya + siapa yang menetapkan.
- Daftar reviewer & kyai narasumber (dengan izin mereka).
- Instruksi AI (system prompt) versi aktif + riwayat versinya.
- Riwayat koreksi: "Tanggal X, terjemahan Fathul Mu'in hal. 32 diperbaiki oleh Ust. A, disetujui Kyai B, alasan: ..."
- Statistik jujur: berapa pertanyaan dijawab, berapa yang tidak dijawab, berapa laporan kesalahan, dan berapa yang sudah diperbaiki.

---

## 7. Peta Jalan (Roadmap)

| Fase | Nama | Isi Utama | Menutup | Hasil yang Terlihat |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **Ramah Non-IT & Empat Mata** | Terjemah seluruh UI ke Bahasa Indonesia sederhana; login tanpa token; wizard reviewer 3 langkah; tabel `scholars` + `review_actions`; aturan empat mata di backend; ubah default kebijakan menjadi Syafi'i-NU | G2, G4, G7, G9 | Kyai bisa langsung memeriksa dari HP |
| **2** | **Hierarki NU & Bahtsul Masail** | Daftar Kitab Mu'tabarah + tier (ditetapkan Dewan); bobot tier di pencarian; modul input Keputusan Bahtsul Masail; mode khilaf di jawaban; `scholar_statements` | G1, G3 | Jawaban memprioritaskan keputusan NU & kitab mu'tamad |
| **3** | **Belajar dari Koreksi** | `answer_logs`, tombol 🚩 Laporkan & ✏️ Koreksi; antrean koreksi; `passage_versions`; glosarium istilah; bank soal otomatis dari koreksi; uji regresi sebelum terbit | G5, G6 (L1–L3) | Kesalahan yang dilaporkan benar-benar diperbaiki & tidak terulang |
| **4** | **Transparansi Penuh** | Audit log berantai hash; halaman `/transparansi`; `knowledge_config_versions` (prompt & bobot ber-versi, bisa rollback); kalibrasi bobot otomatis (L4); contoh teladan (L5) | G6 (L4–L5), G8 | Publik bisa memverifikasi sendiri bahwa tidak ada manipulasi |
| **5** | **Isi Korpus** *(berjalan paralel sejak Fase 1)* | Target awal: kitab-kitab dasar fiqh ibadah (thaharah, shalat, puasa, zakat) dari Tier 2–3 + kumpulan Ahkamul Fuqaha | G10 | Ky.ai mulai bisa menjawab pertanyaan sehari-hari |
| **6** | *(Opsional)* **Fine-tuning** | Hanya jika bank soal ≥ ratusan kasus tervalidasi dan Dewan menyetujui | L6 | Bahasa jawaban lebih luwes |

**Urutan yang disarankan:** Fase 1 → Fase 2 → Fase 3 → Fase 4. Fase 5 dikerjakan oleh tim kurator sejak awal karena **tanpa korpus, semua fitur di atas tidak berguna**.

---

## 8. Hal yang Harus Diputuskan oleh Manusia (Bukan oleh AI/Programmer)

Daftar ini **sengaja tidak diisi oleh sistem**. Keputusan-keputusan berikut wajib dari Dewan Reviewer atau pemilik proyek:

1. **Daftar Kitab Mu'tabarah final** dan tier masing-masing (§2.3 baru usulan).
2. **Urutan tarjih** ketika kitab Tier 2 berbeda pendapat (misalnya Tuhfah vs Nihayah). Apakah mengikuti kebiasaan pesantren tertentu atau keputusan LBM?
3. **Siapa anggota Dewan Reviewer awal** dan bagaimana anggota baru ditambahkan.
4. **Status hukum lisensi** dokumen Ahkamul Fuqaha dan kitab cetakan modern (penerbit tertentu memegang hak cipta tahqiq).
5. **Daftar topik yang selalu dirujuk ke kyai** (perluasan dari daftar di `policy.py`).
6. **Kebijakan bila kyai narasumber wafat:** apakah pernyataannya tetap tampil dengan label "almarhum"?
7. **Apakah Ky.ai akan menyebut diri berafiliasi dengan NU.** Ini memerlukan izin resmi lembaga terkait. Sebelum ada izin, gunakan frasa "merujuk tradisi keilmuan NU", **bukan** "resmi NU".

---

## 9. Kriteria Keberhasilan (Terukur & Jujur)

| Metrik | Target | Cara Ukur |
| :--- | :--- | :--- |
| Kutipan palsu di jawaban | **0** | Penjaga Kutipan + audit sampling mingguan oleh reviewer |
| Ketepatan sumber (Recall@5 pada bank soal nyata) | ≥ 0,85 | `retrieval/evaluation.py` dengan bank soal hasil review (bukan sintetis) |
| Ketepatan abstain (tidak menjawab bila memang tidak ada rujukan) | ≥ 0,95 | Kasus "harus abstain" di bank soal |
| Laporan kesalahan yang ditindaklanjuti ≤ 7 hari | ≥ 90% | `answer_feedback` → `correction_proposals` |
| Regresi setelah perbaikan | 0 kasus bank soal yang memburuk | Uji regresi otomatis sebelum setiap terbit |
| Reviewer non-IT bisa memeriksa 1 item tanpa bantuan | ≤ 3 menit, tanpa pelatihan teknis | Uji kegunaan dengan 5 ustadz/kyai |

> Semua angka ini akan ditampilkan apa adanya di halaman `/transparansi`, termasuk saat angkanya buruk.

---

## 10. Keterbatasan yang Diakui Sejak Awal

- Ky.ai **tidak akan pernah** setara dengan kyai. Ky.ai hanya membantu menemukan ibarat lebih cepat.
- Teks Syamilah adalah teks digital, bukan scan cetakan. Bisa ada salah ketik dari sumbernya, sehingga verifikasi manusia tetap wajib.
- Model AI (Gemini) adalah layanan pihak ketiga; perilakunya bisa berubah saat versi model diperbarui. Karena itu versi model dicatat di setiap jawaban dan diuji ulang dengan bank soal setiap kali model diganti.
- Fokus saat ini hanya madzhab Syafi'i. Pertanyaan di luar cakupan akan dijawab: "Ky.ai saat ini hanya memuat rujukan madzhab Syafi'i."
