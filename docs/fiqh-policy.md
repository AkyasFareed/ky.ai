# Fiqh & Madhhab Policy — Ky.ai

> **Fokus saat ini (2026-12-27): madzhab Syafi'i dalam tradisi keilmuan Nahdlatul Ulama.**
> Kode tetap mendukung empat madzhab (pemisahan dan filter madzhab tidak diubah), tetapi korpus
> dan prioritas pengambilan sumber saat ini difokuskan pada kitab-kitab Syafi'i yang lazim
> di pesantren NU serta keputusan Bahtsul Masail. Pertanyaan tentang madzhab lain dijawab
> hanya bila rujukannya ada; jika tidak, Ky.ai menyatakan rujukannya belum tersedia.
>
> **Afiliasi:** Ky.ai *merujuk tradisi keilmuan NU* dan **tidak** mengklaim sebagai layanan resmi NU.
> Sebuah posisi hanya boleh disebut "keputusan NU" bila sumbernya adalah keputusan resmi
> (Muktamar, Munas, Konbes, atau LBM) yang tercatat dengan nomor/forum dan tahunnya.
>
> **Hierarki sumber** (usulan, ditetapkan final oleh Dewan Reviewer): lihat
> [BLUEPRINT_PLATFORM_TERPERCAYA.md](BLUEPRINT_PLATFORM_TERPERCAYA.md) §2.3.
>
> **Aturan dua orang (berlaku sejak migrasi `20261227_0010`):** pemeriksaan teks Arab dan
> pemeriksaan isi hukum/penisbatan wajib dilakukan dua orang berbeda; hanya reviewer ilmiah
> (`scholar_reviewer`) yang boleh menyatakan isi hukum benar; penyetuju penerbitan harus
> berbeda dari pemeriksa teks Arab; mengubah terjemahan/metadata membatalkan centang terkait.

## 1. Supported Legal Schools (Madhhabs)

Islamic AI is architected to support the four recognized Sunni schools of jurisprudence:

- **Shafi'i** (**Default madhhab**)
- **Hanafi**
- **Maliki**
- **Hanbali**

This list and the Shafi'i default are enforced centrally in backend configuration (`app/core/config.py`) and mirrored in frontend configuration (`frontend/src/lib/config.ts`).

## 2. Core Fiqh Representation Rules (For Future Sprints)

1. **Explicit Madhhab Attribution:** Every fiqh ruling or explanation must explicitly state which madhhab it represents. Unattributed rulings are not permitted.
2. **Default Behavior (Shafi'i):** When a general-public user does not specify a madhhab, responses default to the **relied-upon (*mu'tamad*) position of the Shafi'i school**, clearly labeled as Shafi'i.
3. **No Silent Mixing (*Talfiq*):** The platform must never silently blend opinions from different schools into a single synthetic ruling. When multiple madhhabs are presented, each school's position must be clearly separated and cited.
4. **Respect for Valid Scholarly Disagreement (*Ikhtilaf*):** Differences among the four schools are presented neutrally, accurately, and respectfully without disparaging any recognized madhhab.
5. **No Independent *Ijtihad* or Personalized *Fatwa*:** The AI does not derive novel rulings directly from raw scriptural texts nor issue personalized fatwas for complex real-world cases.

## 3. Distinguishing Consensus, Majority, and School-Specific Positions

In future knowledge schemas and response templates, rulings will distinguish between:
- Established consensus (*ijma'*) where documented in verified sources
- The relied-upon (*mu'tamad*) position of the user's selected madhhab
- Notable differences across the other three schools when relevant and explicitly requested

## 4. Escalation to Qualified Scholars

For sensitive, context-dependent, or high-impact matters (e.g., divorce, inheritance division, financial contracts, medical-ethical dilemmas, or disputes), the platform must explicitly advise consulting a qualified scholar or local mufti.
