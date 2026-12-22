# Source & Curation Policy — Ky.ai

## 1. Core Mandate

Ky.ai operates on **curated and verified sources only**. The platform must never rely on unverified web scraping, arbitrary internet blogs, or unlicensed copyrighted books.

## 2. Prohibited Practices

- **No web scraping** of Islamic Q&A portals, forums, or general websites.
- **No bulk-downloading or redistribution of restricted copyrighted material** (including via MCP connectors).
- **No automatic publication** of external MCP search results into the public knowledge base.
- **No unverified AI-generated religious text** stored back into the knowledge base.
- **No fabricated bibliographic metadata or anonymous citations.**

## 3. Licensing & Source Access Rules (Enforced in Sprint 3)

- Public accessibility of a PDF or availability via `https://mcp.shamela.ws` does **not** grant permission to republish full book content.
- Unknown licenses default to `license_status='pending'` (or `restricted`).
- Restricted copyrighted works may be tracked as `metadata_only=True` in staging and are strictly blocked from full-passage import into the public knowledge base.

## 4. Distinct, Non-Interchangeable Curation Verification Gates

Every staged record tracks five independent verification states that are never conflated:

1. **`source_metadata_verified`:** Authoritative edition, publisher, volume, and locator verified.
2. **`text_transcription_verified`:** Exact Arabic text verified against the source without overwriting `original_arabic_text`.
3. **`translation_verified`:** Separate Indonesian translation independently verified.
4. **`scholarly_attribution_verified`:** Qualified scholarly attribution/ruling accuracy verified (a verified transcription does **not** automatically mean a religious ruling is scholar-validated).
5. **`license_status == 'approved'`:** Explicit licensing evidence reviewed and approved.

## 5. Handling Knowledge Gaps

If a user's question cannot be answered from verified, curated sources in the database, the system must **refuse to fabricate** an answer and instead state clearly that verified source coverage is unavailable and recommend consulting a qualified local scholar.
