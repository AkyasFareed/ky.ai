import { appConfig } from "@/lib/config";
import type { LanguagePreference, RetrievalMadhhabFilter, ReviewLevel } from "@/lib/retrieval";

export type AnswerStatus = "answered" | "abstained" | "low_confidence";
export type ConfidenceLevel = "high" | "medium" | "low" | "none";
export type AnswerMode = "general_explanation" | "evidence_grounded" | "abstained";
export type QuestionType = "general_concept" | "ruling" | "high_stakes" | "out_of_scope";
export type EvidenceLevel =
  | "kitab_diperiksa_ulama"
  | "kitab_cek_otomatis"
  | "penjelasan_umum"
  | "tidak_ada_rujukan";

export interface ConversationHistoryTurn {
  role: "user" | "assistant";
  content: string;
}

export interface EvidenceLabel {
  level: EvidenceLevel;
  text: string;
}

export interface AnswerModelInfo {
  answer_model: string;
  prompt_version: string;
  cached: boolean;
}

/** Max number of previous turns sent with a follow-up question. */
export const MAX_HISTORY_TURNS = 10;
/** Max characters per history turn. */
export const MAX_HISTORY_TURN_CHARS = 2000;

export interface AskQuestionRequest {
  question: string;
  madhhab?: RetrievalMadhhabFilter | null;
  include_all_madhhabs?: boolean;
  language_preference?: LanguagePreference;
  max_sources?: number;
  use_semantic?: boolean;
  /** Previous conversation turns (oldest first), ≤10 turns, each ≤2000 chars. */
  history?: ConversationHistoryTurn[];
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
  /** New (optional): human-review depth of this passage. */
  review_level?: ReviewLevel | null;
  /** New (optional): e.g. classical_book, bahtsul_masail, institutional_fatwa, community_qa. */
  source_type?: string | null;
}

/** Pointer to a related bahtsul masail / Q&A discussion (title + link only, never its text). */
export interface RelatedDiscussion {
  source: "piss_ktb";
  title: string;
  url: string;
  published_at: string | null;
  labels: string[];
  cited_kitab: string[];
}

/** What the question-time source lookup did. */
export interface LiveLookupInfo {
  shamela_searched: boolean;
  shamela_pages_found: number;
  shamela_pages_added: number;
  shamela_status: string;
  piss_ktb_status: string;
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
  // --- New optional fields (absent on older backends) ---
  answer_mode?: AnswerMode | null;
  question_type?: QuestionType | null;
  evidence_label?: EvidenceLabel | null;
  general_context?: string | null;
  standalone_question?: string | null;
  model_info?: AnswerModelInfo | null;
  related_discussions?: RelatedDiscussion[];
  live_lookup?: LiveLookupInfo | null;
}

function truncate(text: string, maxChars: number): string {
  return text.length > maxChars ? text.slice(0, maxChars) : text;
}

/**
 * Normalises conversation history for the API: drops empty turns, keeps the
 * most recent MAX_HISTORY_TURNS, and truncates each turn's content.
 */
export function buildHistoryPayload(
  turns: ReadonlyArray<ConversationHistoryTurn>,
): ConversationHistoryTurn[] {
  return turns
    .filter((turn) => turn.content.trim().length > 0)
    .slice(-MAX_HISTORY_TURNS)
    .map((turn) => ({ role: turn.role, content: truncate(turn.content.trim(), MAX_HISTORY_TURN_CHARS) }));
}

/** Plain text of an assistant answer, used as conversation history. */
export function answerToHistoryText(response: AskQuestionResponse): string {
  return (
    response.answer_indonesian ||
    response.answer_arabic ||
    response.general_context ||
    response.abstention_reason ||
    ""
  );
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
    let detail = `Permintaan gagal (kode ${response.status}).`;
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
