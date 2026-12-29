"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";

import { AnswerCard } from "@/components/chat/AnswerCard";
import { EXAMPLE_QUESTIONS } from "@/components/chat/examples";
import {
  answerToHistoryText,
  askGroundedQuestion,
  buildHistoryPayload,
  type AskQuestionRequest,
  type AskQuestionResponse,
  type ConversationHistoryTurn,
} from "@/lib/answers";
import { appConfig } from "@/lib/config";
import { containsArabicScript, formatMadhhabLabel, type RetrievalMadhhabFilter } from "@/lib/retrieval";

export const CHAT_STORAGE_KEY = "kyai.percakapan.v1";


type ChatMessage =
  | { id: string; role: "user"; content: string }
  | { id: string; role: "assistant"; response: AskQuestionResponse };

interface FailedRequest {
  question: string;
  message: string;
}

interface AskPanelProps {
  defaultMadhhab?: RetrievalMadhhabFilter;
  apiBaseUrl?: string;
  /** Question passed from the home page (?q=…); sent automatically once. */
  initialQuestion?: string;
}

function makeId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function loadStoredMessages(): ChatMessage[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.sessionStorage.getItem(CHAT_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    return Array.isArray(parsed) ? (parsed as ChatMessage[]) : [];
  } catch {
    return [];
  }
}

function toHistory(messages: ChatMessage[]): ConversationHistoryTurn[] {
  return buildHistoryPayload(
    messages.map((m) =>
      m.role === "user"
        ? { role: "user" as const, content: m.content }
        : { role: "assistant" as const, content: answerToHistoryText(m.response) },
    ),
  );
}

function friendlyError(err: unknown): string {
  if (err instanceof TypeError) {
    return "Tidak bisa terhubung ke server Ky.ai. Periksa koneksi internet Anda.";
  }
  if (err instanceof Error && err.message.trim()) {
    return err.message;
  }
  return "Terjadi kendala. Silakan coba lagi.";
}

export function AskPanel({
  defaultMadhhab = appConfig.defaultMadhhab,
  apiBaseUrl = appConfig.apiBaseUrl,
  initialQuestion,
}: AskPanelProps) {
  const baseMadhhab: RetrievalMadhhabFilter = defaultMadhhab === "all" ? "shafii" : defaultMadhhab;
  const [question, setQuestion] = useState("");
  const [compareAll, setCompareAll] = useState(defaultMadhhab === "all");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState<FailedRequest | null>(null);
  const [restored, setRestored] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const autoSentRef = useRef(false);

  const isInputRtl = containsArabicScript(question);

  // Restore this tab's conversation (sessionStorage only — cleared when the tab closes).
  useEffect(() => {
    setMessages(loadStoredMessages());
    setRestored(true);
  }, []);

  useEffect(() => {
    if (!restored) return;
    try {
      if (messages.length === 0) {
        window.sessionStorage.removeItem(CHAT_STORAGE_KEY);
      } else {
        window.sessionStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify(messages));
      }
    } catch {
      // Storage may be unavailable (private mode); the chat still works in memory.
    }
  }, [messages, restored]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView?.({ behavior: "smooth", block: "end" });
  }, [messages.length, loading]);

  const sendQuestion = useCallback(
    async (text: string, opts: { retry?: boolean } = {}) => {
      const trimmed = text.trim();
      if (!trimmed || loading) return;

      // On retry the user's message is already in the list.
      const prior = opts.retry
        ? messages.slice(0, Math.max(0, messages.length - 1))
        : messages;
      if (!opts.retry) {
        setMessages((prev) => [...prev, { id: makeId(), role: "user", content: trimmed }]);
        setQuestion("");
      }
      setLoading(true);
      setFailed(null);

      const madhhab: RetrievalMadhhabFilter = compareAll ? "all" : baseMadhhab;
      const request: AskQuestionRequest = {
        question: trimmed,
        madhhab,
        include_all_madhhabs: compareAll,
        language_preference: "auto",
      };
      const history = toHistory(prior);
      if (history.length > 0) {
        request.history = history;
      }

      try {
        const response = await askGroundedQuestion(request, apiBaseUrl);
        setMessages((prev) => [...prev, { id: makeId(), role: "assistant", response }]);
      } catch (err) {
        setFailed({ question: trimmed, message: friendlyError(err) });
      } finally {
        setLoading(false);
        inputRef.current?.focus();
      }
    },
    [apiBaseUrl, baseMadhhab, compareAll, loading, messages],
  );

  // Auto-send a question that came from the home page, once, after restore.
  useEffect(() => {
    if (!restored || autoSentRef.current) return;
    autoSentRef.current = true;
    const q = initialQuestion?.trim();
    if (!q) return;
    try {
      window.history.replaceState(window.history.state, "", window.location.pathname);
    } catch {
      // ignore
    }
    void sendQuestion(q);
  }, [restored, initialQuestion, sendQuestion]);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void sendQuestion(question);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void sendQuestion(question);
    }
  }

  function startNewConversation() {
    setMessages([]);
    setFailed(null);
    setQuestion("");
    inputRef.current?.focus();
  }

  const lastUserIsPending =
    messages.length > 0 && messages[messages.length - 1].role === "user";
  let answerCount = 0;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-[var(--ink-secondary)]">
          Madzhab: <strong className="text-[var(--ink-primary)]">{compareAll ? "4 madzhab (dibandingkan)" : formatMadhhabLabel(baseMadhhab)}</strong>
        </p>
        {messages.length > 0 && (
          <button
            type="button"
            onClick={startNewConversation}
            className="min-h-10 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] px-3 py-2 text-sm font-medium text-[var(--ink-primary)] hover:bg-[var(--surface-subtle)]"
          >
            Percakapan baru
          </button>
        )}
      </div>

      {/* Message list */}
      <section
        role="log"
        aria-live="polite"
        aria-relevant="additions"
        aria-label="Percakapan"
        className="flex flex-col gap-4"
      >
        {messages.length === 0 && !loading && (
          <div className="rounded-2xl border border-dashed border-[var(--surface-border)] bg-[var(--surface-paper)] p-5">
            <p className="text-base font-medium text-[var(--ink-primary)]">
              Tulis pertanyaan Anda tentang fiqih dalam bahasa Indonesia atau Arab.
            </p>
            <p className="mt-1 text-sm leading-relaxed text-[var(--ink-secondary)]">
              Ky.ai mencari jawabannya di kitab dan menampilkan kutipannya. Jika rujukannya
              belum ada, Ky.ai akan berterus terang.
            </p>
            <p className="mt-4 text-sm font-semibold text-[var(--ink-primary)]">Contoh pertanyaan:</p>
            <ul className="mt-2 flex flex-wrap gap-2" aria-label="Contoh pertanyaan">
              {EXAMPLE_QUESTIONS.map((example) => {
                const arabic = containsArabicScript(example);
                return (
                  <li key={example}>
                    <button
                      type="button"
                      onClick={() => void sendQuestion(example)}
                      dir={arabic ? "rtl" : undefined}
                      lang={arabic ? "ar" : undefined}
                      className={`min-h-10 rounded-full border border-[var(--accent-primary)]/40 bg-[var(--surface-card)] px-3.5 py-2 text-left text-[var(--accent-primary)] hover:bg-[var(--accent-subtle)] ${
                        arabic ? "font-arabic text-[22px] leading-snug" : "text-sm font-medium"
                      }`}
                    >
                      {example}
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        )}

        {messages.map((message) => {
          if (message.role === "user") {
            const arabic = containsArabicScript(message.content);
            return (
              <div key={message.id} className="flex justify-end">
                <p
                  data-testid="user-message"
                  dir={arabic ? "rtl" : undefined}
                  lang={arabic ? "ar" : undefined}
                  className={`max-w-[85%] whitespace-pre-line rounded-2xl rounded-br-sm bg-[var(--accent-primary)] px-4 py-2.5 text-[var(--on-accent)] ${
                    arabic ? "font-arabic arabic-text text-right" : "text-base"
                  }`}
                >
                  <span className="sr-only">Anda: </span>
                  {message.content}
                </p>
              </div>
            );
          }
          answerCount += 1;
          return <AnswerCard key={message.id} response={message.response} turnNumber={answerCount} />;
        })}

        {loading && (
          <div
            role="status"
            className="flex items-center gap-2 self-start rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] px-4 py-3 text-base text-[var(--ink-secondary)]"
          >
            <span aria-hidden="true" className="inline-block h-2.5 w-2.5 animate-pulse rounded-full bg-[var(--accent-primary)]" />
            Mencari rujukan di kitab…
          </div>
        )}

        {failed && !loading && (
          <div role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-4 text-red-950">
            <p className="text-base font-semibold">Maaf, jawaban belum bisa ditampilkan.</p>
            <p className="mt-1 text-sm">{failed.message}</p>
            <button
              type="button"
              onClick={() => void sendQuestion(failed.question, { retry: lastUserIsPending })}
              className="mt-3 min-h-10 rounded-lg border border-red-300 bg-[var(--surface-card)] px-4 py-2 text-sm font-semibold text-red-900 hover:bg-red-100"
            >
              Coba lagi
            </button>
          </div>
        )}
        <div ref={bottomRef} />
      </section>

      {/* Sticky input */}
      <form
        onSubmit={handleSubmit}
        aria-label="Tulis pertanyaan"
        className="sticky bottom-0 z-10 -mx-4 border-t border-[var(--surface-border)] bg-[var(--surface-bg)]/95 px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 backdrop-blur sm:mx-0 sm:rounded-2xl sm:border sm:bg-[var(--surface-card)] sm:px-4"
      >
        <label htmlFor="ask-question-input" className="sr-only">
          Pertanyaan Anda
        </label>
        <div className="flex items-end gap-2">
          <textarea
            id="ask-question-input"
            ref={inputRef}
            rows={2}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={handleKeyDown}
            dir={isInputRtl ? "rtl" : "ltr"}
            lang={isInputRtl ? "ar" : undefined}
            aria-describedby="ask-input-hint"
            placeholder={messages.length > 0 ? "Tulis pertanyaan lanjutan…" : "Tulis pertanyaan Anda…"}
            className={`max-h-48 min-h-12 w-full flex-1 resize-y rounded-xl border border-[var(--surface-border)] bg-[var(--surface-card)] px-3.5 py-2.5 text-[var(--ink-primary)] placeholder:text-[var(--ink-secondary)]/70 focus:border-[var(--accent-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-primary)]/20 ${
              isInputRtl ? "font-arabic text-right text-[22px]" : "text-base"
            }`}
          />
          <button
            type="submit"
            disabled={loading || question.trim().length === 0}
            className="min-h-12 shrink-0 rounded-xl bg-[var(--accent-primary)] px-5 py-2.5 text-base font-semibold text-[var(--on-accent)] transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Tanya
          </button>
        </div>
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
          <label className="inline-flex min-h-10 cursor-pointer items-center gap-2 text-sm font-medium text-[var(--ink-primary)]">
            <input
              type="checkbox"
              role="switch"
              checked={compareAll}
              onChange={(e) => setCompareAll(e.target.checked)}
              className="h-5 w-5 accent-[var(--accent-primary)]"
            />
            Bandingkan 4 madzhab
          </label>
          <p id="ask-input-hint" className="text-xs text-[var(--ink-secondary)]">
            Enter untuk kirim · Shift+Enter untuk baris baru
          </p>
        </div>
        <p className="mt-1 text-xs text-[var(--ink-secondary)]">
          Riwayat percakapan hanya disimpan sementara di peramban ini dan hilang saat tab ditutup.
          Jangan menulis data pribadi.
        </p>
      </form>
    </div>
  );
}
