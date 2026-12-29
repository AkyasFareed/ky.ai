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
import { KyMark } from "@/components/layout/icons";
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
  const isEmpty = messages.length === 0 && !loading && !failed;
  let answerCount = 0;

  const composer = (
    <form
      onSubmit={handleSubmit}
      aria-label="Tulis pertanyaan"
      className={
        isEmpty
          ? "w-full"
          : "sticky bottom-0 z-10 -mx-4 bg-gradient-to-t from-[var(--surface-bg)] from-70% to-transparent px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-6 sm:mx-0 sm:px-0"
      }
    >
      <label htmlFor="ask-question-input" className="sr-only">
        Pertanyaan Anda
      </label>
      <div className="rounded-3xl border border-[var(--surface-border)] bg-[var(--surface-card)] p-2 shadow-[0_20px_60px_-30px_rgba(52,192,122,0.35)] focus-within:border-[var(--accent-primary)]">
        <textarea
          id="ask-question-input"
          ref={inputRef}
          rows={isEmpty ? 3 : 1}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={handleKeyDown}
          dir={isInputRtl ? "rtl" : "ltr"}
          lang={isInputRtl ? "ar" : undefined}
          aria-describedby="ask-input-hint"
          placeholder={
            messages.length > 0
              ? "Tulis pertanyaan lanjutan…"
              : "Tanyakan masalah fiqih atau syariat… (bahasa Indonesia atau Arab)"
          }
          className={`max-h-48 min-h-12 w-full resize-none bg-transparent px-3 py-2.5 text-[var(--ink-primary)] focus:outline-none ${
            isInputRtl ? "font-arabic text-right text-[22px]" : "text-base"
          }`}
        />
        <div className="flex flex-wrap items-center justify-between gap-2 px-2 pb-1">
          <label className="inline-flex min-h-10 cursor-pointer items-center gap-2 rounded-full border border-[var(--surface-border)] px-3 text-sm font-medium text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]">
            <input
              type="checkbox"
              role="switch"
              checked={compareAll}
              onChange={(e) => setCompareAll(e.target.checked)}
              className="h-4 w-4 accent-[var(--accent-primary)]"
            />
            Bandingkan 4 madzhab
          </label>
          <div className="flex items-center gap-3">
            <span className="hidden text-xs text-[var(--ink-muted)] sm:inline">
              {compareAll ? "4 madzhab" : formatMadhhabLabel(baseMadhhab)}
            </span>
            <button
              type="submit"
              disabled={loading || question.trim().length === 0}
              className="min-h-10 shrink-0 cursor-pointer rounded-full bg-[var(--gold)] px-5 text-sm font-semibold text-[var(--on-gold)] transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
            >
              Tanya
            </button>
          </div>
        </div>
      </div>
      <p id="ask-input-hint" className="mt-2 text-center text-xs text-[var(--ink-muted)]">
        Enter untuk kirim · Shift+Enter untuk baris baru · Ky.ai mengutip kitab, bukan berfatwa.
        Riwayat hanya disimpan sementara di tab ini; jangan menulis data pribadi.
      </p>
    </form>
  );

  if (isEmpty) {
    return (
      <div className="mx-auto flex min-h-[calc(100vh-14rem)] w-full max-w-3xl flex-col items-center justify-center gap-6 py-6">
        <div className="space-y-2 text-center">
          <p lang="ar" dir="rtl" className="font-arabic text-2xl text-[var(--gold)]">
            بِسْمِ اللهِ الرَّحْمٰنِ الرَّحِيْمِ
          </p>
          <p className="text-2xl font-bold tracking-tight text-[var(--ink-primary)] sm:text-3xl">
            Mau tanya apa seputar fiqih &amp; syariat?
          </p>
          <p className="mx-auto max-w-xl text-sm leading-relaxed text-[var(--ink-secondary)]">
            Ky.ai mencari jawabannya di kitab (Maktabah Syamilah) dan menampilkan kutipannya, plus
            pembahasan bahtsul masail terkait dari PISS-KTB. Jika rujukannya belum ada, Ky.ai berterus terang.
          </p>
        </div>
        {composer}
        <ul className="grid w-full gap-2 sm:grid-cols-2" aria-label="Contoh pertanyaan">
          {EXAMPLE_QUESTIONS.map((example) => {
            const arabic = containsArabicScript(example);
            return (
              <li key={example}>
                <button
                  type="button"
                  onClick={() => void sendQuestion(example)}
                  dir={arabic ? "rtl" : undefined}
                  lang={arabic ? "ar" : undefined}
                  className={`min-h-12 w-full cursor-pointer rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)]/70 px-4 py-3 text-[var(--ink-secondary)] transition-colors hover:border-[var(--accent-primary)] hover:text-[var(--ink-primary)] ${
                    arabic ? "font-arabic text-right text-[22px] leading-snug" : "text-left text-sm"
                  }`}
                >
                  {example}
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    );
  }

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-4">
      <div className="flex justify-end">
        <button
          type="button"
          onClick={startNewConversation}
          className="min-h-10 cursor-pointer rounded-full border border-[var(--surface-border)] px-4 py-2 text-sm font-medium text-[var(--ink-primary)] hover:bg-[var(--surface-subtle)]"
        >
          Percakapan baru
        </button>
      </div>

      <section
        role="log"
        aria-live="polite"
        aria-relevant="additions"
        aria-label="Percakapan"
        className="flex flex-col gap-6"
      >
        {messages.map((message) => {
          if (message.role === "user") {
            const arabic = containsArabicScript(message.content);
            return (
              <div key={message.id} className="flex justify-end">
                <p
                  data-testid="user-message"
                  dir={arabic ? "rtl" : undefined}
                  lang={arabic ? "ar" : undefined}
                  className={`max-w-[85%] whitespace-pre-line rounded-3xl rounded-br-md bg-[var(--surface-raised)] px-4 py-2.5 text-[var(--ink-primary)] ${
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
          return (
            <div key={message.id} className="flex gap-3">
              <div className="mt-1 hidden shrink-0 sm:block">
                <KyMark size={32} />
              </div>
              <div className="min-w-0 flex-1">
                <AnswerCard response={message.response} turnNumber={answerCount} />
              </div>
            </div>
          );
        })}

        {loading && <PendingAnswer />}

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

      {composer}
    </div>
  );
}

/** Waiting state: shows real elapsed time only (no fake progress steps). */
function PendingAnswer() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return (
    <div role="status" className="flex gap-3">
      <div className="mt-1 hidden shrink-0 sm:block">
        <KyMark size={32} />
      </div>
      <div className="rounded-2xl border border-[var(--surface-border)] bg-[var(--surface-card)] px-4 py-3 text-base text-[var(--ink-secondary)]">
        <p className="flex items-center gap-2">
          <span aria-hidden="true" className="inline-block h-2.5 w-2.5 animate-pulse rounded-full bg-[var(--accent-primary)]" />
          Mencari rujukan di kitab… <span className="tabular-nums text-[var(--ink-muted)]">{seconds} dtk</span>
        </p>
        {seconds >= 8 && (
          <p className="mt-1 text-sm text-[var(--ink-muted)]">
            Jika rujukannya belum ada di perpustakaan Ky.ai, Ky.ai membuka kitab di Maktabah Syamilah
            secara langsung. Ini bisa memakan waktu hingga sekitar 45 detik.
          </p>
        )}
      </div>
    </div>
  );
}
