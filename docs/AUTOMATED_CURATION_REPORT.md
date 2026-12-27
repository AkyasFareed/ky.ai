# Automated Curation — Risk-Based Checks

Code: `backend/app/acquisition/curation.py`, `service.py::_ingest_item`, `services/importer_service.py::import_auto_checked`.

## Independent checks per staged record (stored in `acquisition_record_checks.checks`)
| Check | Fails when (reason shown in Indonesian) | Blocking |
| :-- | :-- | :-- |
| `provenance` | Shamela id not `book:page`, missing `book_id`/`page_id`, the tool is not one of the official Shamela tools, or there is no shamela.ws URL | yes → quarantine |
| `integrity` | empty text, fewer than 80 Arabic letters, Arabic ratio below 60%, mojibake (`Ø§Ù„`, U+FFFD), control characters, page truncated (`next_cursor`) | yes → quarantine |
| `bibliographic` | missing title, author, printed page, or source book id (never filled in by guessing) | yes → quarantine |
| `license` | book licence not `approved` | → `awaiting_license` / `license_restricted` |
| `risk` | never fails; sets `high` for high-risk subjects (talak, waris) or Arabic wording such as الطلاق/الميراث/الحدود/القصاص/الحضانة | flag only |

Outcomes: `quarantined` (never public; reasons via `GET /admin/acquisition/quarantine`), `awaiting_license`, `license_restricted`, `imported`, `superseded` (a newer version of the same page arrived and the old auto passage is hidden).

## Licensing (book-level)
- Default policy **`classical_public_domain`** (owner decision "Klasik otomatis", 2026-12-27). A book is approved automatically only if (a) the source supplied a death year ≤ 1350 H, or (b) Shamela's catalog date filter attests a bound ≤ 1350 H and `ACQUISITION_PD_TRUST_SHAMELA_DATE_FILTER=true`. The evidence text records the rule, the year or bound, and its source. If the death year is unknown, the book stays in the manual queue.
- `manual`: nothing is auto-approved. The owner decides once per book with `POST /admin/acquisition/books/{id}/license`, and the decision applies to all of that book's present and future passages.
- Human decisions are never overridden by the policy. Restricting or rejecting a book flips its auto-path `Source`/`Edition` licence to `restricted`, so its passages disappear from public results. Re-approving restores them.
- Seed-only/copyrighted sources (PISS-KTB) are never published (see the acquisition report).

## Import & public visibility
Passages that pass every check and have an approved licence are imported with `review_level="auto_checked"`, `auto_checks_passed=true` and an `auto_check_report`. **Human flags stay False**, and no `*_verified_by` field is set by a machine. Auto imports get their own `Source` (`"<title> [shamela:<book_id>]"`, `verification_status=pending`), so they never mix with human-path sources. The human import path is unchanged, still runs the four-eyes check, and now sets `review_level="scholar_reviewed"` when both human flags are true.

`retrieval/eligibility.py`: public = (existing human rule, unchanged) **OR** (`review_level='auto_checked'` AND `auto_checks_passed` AND source licence approved AND edition licence approved AND document licences approved AND `PUBLIC_AUTO_CHECKED_ENABLED`). Retrieval items now carry `review_level` and `risk_level` (see the follow-up in the acquisition report for the API mapping).
