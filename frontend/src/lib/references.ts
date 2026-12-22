import { appConfig } from "@/lib/config";

export interface VerificationBreakdown {
  source_metadata_verified: boolean;
  arabic_transcription_verified: boolean;
  translation_verified: boolean;
  scholarly_attribution_verified: boolean;
  license_approved: boolean;
}

export interface PublicPageAsset {
  asset_type: "image" | "pdf_page";
  url: string | null;
  expires_at: string | null;
  mime_type: string | null;
  width: number | null;
  height: number | null;
  checksum_sha256: string | null;
  available: boolean;
}

export interface PublicAnchor {
  id: string;
  passage_page_id: string;
  page_id: string;
  passage_id: string;
  coordinate_system: "normalized_0_1" | "pixel";
  x: number;
  y: number;
  width: number;
  height: number;
  polygon_coordinates: number[][] | null;
}

export interface PublicReferencePage {
  id: string;
  edition_id: string;
  volume_id: string;
  page_number: number;
  printed_page_label: string | null;
  page_order: number;
  sequence_on_page: number;
  asset: PublicPageAsset | null;
  anchors: PublicAnchor[];
}

export interface BibliographicMetadata {
  source_id: string;
  source_name: string;
  source_type: string;
  institution_or_publisher: string | null;
  madhhab: string | null;
  book_id: string | null;
  title_arabic: string | null;
  title_latin: string | null;
  author_arabic: string | null;
  author_latin: string | null;
  edition_id: string | null;
  edition_identifier: string | null;
  publisher: string | null;
  publication_year: number | null;
  volume_id: string | null;
  volume_number: number | null;
  printed_page_labels: string[];
  locator_type: string | null;
  locator_value: string | null;
}

export interface PublicPassageSnippet {
  id: string;
  original_arabic_text: string;
  indonesian_translation: string | null;
  translation_verified: boolean;
  language: string;
  madhhab: string | null;
  page_id: string | null;
  printed_page_label: string | null;
  sequence_on_page: number | null;
  relation: "previous" | "current" | "next";
}

export interface LivingReferenceData {
  passage_id: string;
  original_arabic_text: string;
  indonesian_translation: string | null;
  language: string;
  madhhab: string | null;
  content_hash: string;
  bibliographic: BibliographicMetadata;
  verification: VerificationBreakdown;
  pages: PublicReferencePage[];
  previous_passage_id: string | null;
  next_passage_id: string | null;
}

export interface ReferenceContextData {
  passage_id: string;
  previous_passages: PublicPassageSnippet[];
  current_passage: PublicPassageSnippet;
  next_passages: PublicPassageSnippet[];
}

async function fetchJson<T>(url: string): Promise<T | null> {
  try {
    const response = await fetch(url, {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
    });
    if (!response.ok) {
      return null;
    }
    return (await response.json()) as T;
  } catch {
    return null;
  }
}

export async function fetchLivingReferenceBundle(
  passageId: string,
  baseUrl: string = appConfig.internalApiBaseUrl,
): Promise<{ reference: LivingReferenceData | null; context: ReferenceContextData | null }> {
  const normalized = baseUrl.replace(/\/+$/, "");
  const [reference, context] = await Promise.all([
    fetchJson<LivingReferenceData>(`${normalized}/api/v1/references/${encodeURIComponent(passageId)}`),
    fetchJson<ReferenceContextData>(
      `${normalized}/api/v1/references/${encodeURIComponent(passageId)}/context`,
    ),
  ]);
  return { reference, context };
}
