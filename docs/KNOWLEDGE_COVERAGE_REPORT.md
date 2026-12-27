# Knowledge Coverage

`GET /api/v1/admin/acquisition/coverage` reports, per subject (27 seeded in `app/acquisition/subjects.py`): `public_passages`, `total_passages` (staged, excluding superseded), `books`, `last_acquired_at`, and `status`:
- **kosong**: 0 public passages
- **tipis**: 1 to `ACQUISITION_COVERAGE_ENOUGH_MIN - 1` (default threshold 20)
- **cukup**: ≥ 20

Subjects: thaharah, wudhu, tayammum, ghusl, najis, haid, shalat, shalat_jamaah, jumat, jenazah, puasa, zakat, haji_umrah, qurban_aqiqah, muamalah, riba, nikah, talak (high risk), waris (high risk), makanan, aqidah (cat. 1), akhlak (cat. 23), usul_fiqh (cat. 11), qawaid_fiqhiyyah (cat. 12), ulumul_quran (cat. 4), ulumul_hadits (cat. 10), istilah (cat. 11, 12). Fiqh subjects use `ACQUISITION_FIQH_CATEGORY_IDS` (default `[16]`, Shafi'i). The Arabic keywords are search phrases, not claims about any ruling.

## State as of 2026-12-27
- **Production:** not run yet (0 public passages). Every subject is **kosong** until the owner deploys migration 0011 and configures the cron.
- **Local live test DB** (now removed): `talak` was **tipis** (9 public, 8 books); in an earlier run `wudhu` was **tipis** (7 public, 6 books). All other subjects were **kosong**.

At the default budget (300 MCP calls/day, about 4 pages per call), the hourly GitHub workflow plus the daily Vercel cron can stage on the order of hundreds of pages a day. Real throughput depends on Shamela `busy` responses and on the 45 s run budget.
