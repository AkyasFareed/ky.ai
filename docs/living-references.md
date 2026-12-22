# Living References Viewer — Ky.ai (Implemented in Sprint 4)

## 1. Overview

The **Living References** feature connects verified digital Arabic text and Indonesian translations directly to original scanned book pages with synchronized visual highlight overlays, surrounding passage context, and granular scholarly/licensing provenance.

- **Frontend Route:** `/references/[passageId]` (`frontend/src/app/references/[passageId]/page.tsx`)
- **Backend Read-Only API:** `/api/v1/references/*` (`backend/app/api/v1/references.py`)
- **Database Reuse:** Reuses existing Sprint 2 + Hardening tables (`sources`, `documents`, `books`, `editions`, `volumes`, `pages`, `passages`, `passage_pages`, `page_anchors`) with **zero redundant tables or migrations**.

---

## 2. API Response Structures

- **`GET /api/v1/references/{passage_id}` (`LivingReferenceResponse`):**
  - `original_arabic_text`, verified-only `indonesian_translation` (`null` if unverified), `madhhab`, `content_hash`
  - `bibliographic`: available book, author, publisher, edition, publication year, volume, printed page labels, and document locator (missing fields stay `null`, never fabricated)
  - `verification`: 5 distinct boolean flags (`source_metadata_verified`, `arabic_transcription_verified`, `translation_verified`, `scholarly_attribution_verified`, `license_approved`)
  - `pages`: ordered multi-page list (`page_order`) with licensed `asset` and verified-only `anchors`
  - `previous_passage_id`, `next_passage_id`
- **`GET /api/v1/references/{passage_id}/pages` (`ReferencePagesResponse`):** Ordered pages, assets, and verified anchors.
- **`GET /api/v1/references/{passage_id}/context` (`ReferenceContextResponse`):** `previous_passages`, `current_passage`, `next_passages`.
- **`GET /api/v1/references/pages/{page_id}` (`PublicPageDetailResponse`):** Single licensed page with all publicly verified passages on that page and their anchors.

---

## 3. Page Asset Storage Abstraction (`backend/app/storage/`)

- **`SignedUrlStorageProvider`:** Converts internal object keys (`s3://`, `gs://`, `r2://`, or relative keys) into time-limited HMAC-SHA256 signed HTTPS URLs (`?exp=...&sig=...`) using `ASSET_CDN_BASE_URL` and `ASSET_SIGNING_SECRET`.
- **Cloud-Safe & Credential-Safe:** Local filesystem paths (`file://`, `/...`) and raw private bucket URIs are never exposed to clients. If CDN/signing env vars are unset, `asset.available` is `false` and `asset.url` is `null`.
- **Strict Licensing Gate (`resolve_public_page_asset`):** Assets are resolved **only** when `source.license_status == 'approved'`, `source.verification_status == 'verified'`, and any linked `edition`/`document` also has `license_status == 'approved'`. Restricted, pending, or rejected assets are never exposed.

---

## 4. Highlight Coordinate System & Multi-Page Navigation

- **Normalized Coordinates (`normalized_0_1`):** `x`, `y`, `width`, `height` are floats in `[0, 1]` relative to the page image dimensions (`image_width` x `image_height`), enforced at both PostgreSQL (`CHECK` constraint) and Pydantic layers.
- **Aspect-Ratio & Zoom/Pan Sync:** The scan image and its highlight overlays render inside a single shared `aspect-ratio` transform container (`translate(x, y) scale(zoom)`), guaranteeing overlays stay aligned during zoom and pan.
- **Honest Missing-Anchor Behavior:** Unverified anchors are filtered out at the API layer. When a page has no verified anchors, the UI displays an explicit notice rather than fabricating a highlight.
- **Multi-Page Navigation:** Passages spanning multiple pages via `passage_pages` expose `Previous Page` / `Next Page` controls ordered by `page_order`.

---

## 5. Responsive Layout & Visual Direction

- **Desktop (`lg` and up):** Coordinated two-panel layout — Left: scanned page viewer (zoom, pan, highlight overlays, page navigation); Right: RTL Arabic digital text + context + translation toggle + bibliographic/verification panel.
- **Mobile (`< lg`):** Compact 3-tab segmented interface (`Scan` | `Digital Text` | `Details`) avoiding cramped side-by-side panels.
- **Typography:** Classical serif Arabic font stack (`dir="rtl" lang="ar"`) on warm paper-inspired neutral surfaces.

---

## 6. Known Limitations

- **PDF page rendering:** `PublicPageAsset` supports `asset_type="pdf_page"` metadata, while the current browser viewer renders image scans (`image/webp`, `image/png`, `image/jpeg`); client-side PDF canvas rendering is deferred.
- **Polygon overlay rendering:** Bounding-box overlays (`x, y, width, height`) are rendered interactively; arbitrary multi-vertex SVG polygon rendering can be layered onto the same transform canvas when polygon anchors are curated.
- **Signed URL CDN verification:** HMAC signing logic is unit-tested, while live CDN/object-storage edge signature verification depends on the chosen cloud storage provider in deployment.
