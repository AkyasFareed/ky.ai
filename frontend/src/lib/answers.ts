import { appConfig } from "@/lib/config";
import type { LanguagePreference, RetrievalMadhhabFilter } from "@/lib/retrieval";

export type AnswerStatus = "answered" | "abstained" | "low_confidence";
export type ConfidenceLevel = "high" | "medium" | "low" | "none";

export interface AskQuestionRequest {
  question: string;
  madhhab?: RetrievalMadhhabFilter | null;
  include_all_madhhabs?: boolean;
  language_preference?: LanguagePreference;
  max_sources?: number;
  use_semantic?: boolean;
}

export interface AnswerClaim {
  statement: string;
  cited_passage_ids: string[];
  madhhab: string | null;
  verified: boolean;
}

export interface AnswerCitation {
  passage_id: string;
  original_arabic_text: string;
  indonesian_translation: string | null;
  translation_verified: boolean;
  madhhab: string | null;
  source_name: string | null;
  book_title_arabic: string | null;
  book_title_latin: string | null;
  edition_identifier: string | null;
  volume_number: number | null;
  printed_page_labels: string[];
  locator_value: string | null;
  living_reference_path: string;
}

export interface AskQuestionResponse {
  question: string;
  detected_language: string;
  madhhab_filter: string | null;
  include_all_madhhabs: boolean;
  status: AnswerStatus;
  confidence_level: ConfidenceLevel;
  answer_indonesian: string | null;
  answer_arabic: string | null;
  claims: AnswerClaim[];
  citations: AnswerCitation[];
  ikhtilaf_detected: boolean;
  madhhabs_represented: string[];
  citation_coverage: number;
  requires_scholar_escalation: boolean;
  escalation_notice: string | null;
  disclaimer: string;
  abstention_reason: string | null;
  stage_timings_ms: Record<string, number>;
}

export class AnswersApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "AnswersApiError";
    this.status = status;
  }
}

export async function askGroundedQuestion(
  request: AskQuestionRequest,
  baseUrl: string = appConfig.apiBaseUrl,
  signal?: AbortSignal,
): Promise<AskQuestionResponse> {
  const normalizedBase = baseUrl.replace(/\/+$/, "");
  const response = await fetch(`${normalizedBase}/api/v1/answers/ask`, {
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
    let detail = `Answer request failed with status ${response.status}.`;
    try {
      const payload = (await response.json()) as { detail?: string; message?: string };
      if (typeof payload.detail === "string" && payload.detail.trim()) {
        detail = payload.detail;
      } else if (typeof payload.message === "string" && payload.message.trim()) {
        detail = payload.message;
      }
    } catch {
      // Keep status fallback when error response is not JSON.
    }
    throw new AnswersApiError(detail, response.status);
  }

  return (await response.json()) as AskQuestionResponse;
}
