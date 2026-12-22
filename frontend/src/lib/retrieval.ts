import { SUPPORTED_MADHHABS, appConfig } from "@/lib/config";
import type { VerificationBreakdown } from "@/lib/references";

export type RetrievalMadhhabFilter = "shafii" | "hanafi" | "maliki" | "hanbali" | "all";
export type LanguagePreference = "auto" | "ar" | "id";
export type EvidenceStatus = "sufficient" | "low_confidence" | "insufficient_evidence";

export interface RetrievalSearchRequest {
  query: string;
  madhhab?: RetrievalMadhhabFilter | null;
  include_all_madhhabs?: boolean;
  language_preference?: LanguagePreference;
  limit?: number;
  use_semantic?: boolean;
}

export interface RetrievalQueryInfo {
  raw_query: string;
  detected_language: string;
  is_exact_phrase: boolean;
}

export interface RetrievalResultItem {
  passage_id: string;
  final_score: number;
  rrf_score: number;
  lexical_score: number | null;
  semantic_similarity: number | null;
  retrieval_methods: string[];
  lexical_match_types: string[];
  original_arabic_text: string;
  indonesian_translation: string | null;
  verification: VerificationBreakdown;
  madhhab: string | null;
  source_name: string | null;
  source_type: string | null;
  book_title_arabic: string | null;
  book_title_latin: string | null;
  edition_identifier: string | null;
  volume_number: number | null;
  printed_page_labels: string[];
  locator_type: string | null;
  locator_value: string | null;
  previous_passage_id: string | null;
  next_passage_id: string | null;
  living_reference_path: string;
}

export interface RetrievalSearchResponse {
  query: RetrievalQueryInfo;
  madhhab_filter: string | null;
  include_all_madhhabs: boolean;
  evidence_status: EvidenceStatus;
  config_version: string;
  total_returned: number;
  no_evidence_message: string | null;
  stage_timings_ms: Record<string, number>;
  results: RetrievalResultItem[];
}

export class RetrievalApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "RetrievalApiError";
    this.status = status;
  }
}

export const MADHHAB_FILTER_OPTIONS: ReadonlyArray<{
  id: RetrievalMadhhabFilter;
  label: string;
}> = [
  ...SUPPORTED_MADHHABS,
  { id: "all", label: "All Madhhabs" },
];

export const LANGUAGE_PREFERENCE_OPTIONS: ReadonlyArray<{
  id: LanguagePreference;
  label: string;
}> = [
  { id: "auto", label: "Auto" },
  { id: "id", label: "Indonesian" },
  { id: "ar", label: "Arabic" },
];

const ARABIC_SCRIPT_REGEX = /[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]/;

export function containsArabicScript(text: string): boolean {
  return ARABIC_SCRIPT_REGEX.test(text);
}

export function formatMadhhabLabel(madhhab: string | null | undefined): string {
  if (!madhhab) {
    return "Unspecified Madhhab";
  }
  const match = MADHHAB_FILTER_OPTIONS.find((item) => item.id === madhhab.toLowerCase());
  if (match) {
    return match.label;
  }
  return madhhab.charAt(0).toUpperCase() + madhhab.slice(1);
}

export async function searchEvidence(
  request: RetrievalSearchRequest,
  baseUrl: string = appConfig.apiBaseUrl,
  signal?: AbortSignal,
): Promise<RetrievalSearchResponse> {
  const normalizedBase = baseUrl.replace(/\/+$/, "");
  const response = await fetch(`${normalizedBase}/api/v1/retrieval/search`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(request),
    cache: "no-store",
    signal,
  });

  if (!response.ok) {
    let detail = `Search request failed with status ${response.status}.`;
    try {
      const errorPayload = (await response.json()) as { detail?: string; message?: string };
      if (typeof errorPayload.detail === "string" && errorPayload.detail.trim()) {
        detail = errorPayload.detail;
      } else if (typeof errorPayload.message === "string" && errorPayload.message.trim()) {
        detail = errorPayload.message;
      }
    } catch {
      // Fall back to default status message when error body is not JSON.
    }
    throw new RetrievalApiError(detail, response.status);
  }

  return (await response.json()) as RetrievalSearchResponse;
}
