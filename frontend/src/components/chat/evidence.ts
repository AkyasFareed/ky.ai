import type { AskQuestionResponse, EvidenceLevel } from "@/lib/answers";

export interface EvidenceBadgeDisplay {
  level: EvidenceLevel;
  emoji: string;
  title: string;
  text: string;
  className: string;
}

const LEVEL_STYLES: Record<EvidenceLevel, { emoji: string; title: string; defaultText: string; className: string }> = {
  kitab_diperiksa_ulama: {
    emoji: "🟢",
    title: "Dari kitab, sudah diperiksa ulama",
    defaultText: "Jawaban dari kitab yang rujukannya sudah diperiksa ulama.",
    className: "border-emerald-300 bg-emerald-50 text-emerald-950",
  },
  kitab_cek_otomatis: {
    emoji: "🟡",
    title: "Dari kitab, dicek otomatis",
    defaultText: "Dari kitab, dicek otomatis, belum diperiksa ulama.",
    className: "border-amber-300 bg-amber-50 text-amber-950",
  },
  penjelasan_umum: {
    emoji: "🔵",
    title: "Penjelasan umum",
    defaultText: "Penjelasan umum dari AI — bukan kutipan kitab, bukan fatwa.",
    className: "border-sky-300 bg-sky-50 text-sky-950",
  },
  tidak_ada_rujukan: {
    emoji: "⚪",
    title: "Belum ada rujukan",
    defaultText: "Belum ditemukan rujukan yang cukup.",
    className: "border-stone-300 bg-stone-100 text-stone-900",
  },
};

const KNOWN_LEVELS = Object.keys(LEVEL_STYLES) as EvidenceLevel[];

/**
 * Picks the traffic-light badge for an answer. Uses the API's evidence_label
 * when present; for older backends it falls back conservatively on `status`
 * and never claims scholar review the API did not report.
 */
export function describeEvidence(response: AskQuestionResponse): EvidenceBadgeDisplay {
  const label = response.evidence_label;
  if (label && KNOWN_LEVELS.includes(label.level)) {
    const style = LEVEL_STYLES[label.level];
    return {
      level: label.level,
      emoji: style.emoji,
      title: style.title,
      text: label.text?.trim() || style.defaultText,
      className: style.className,
    };
  }

  const mode = resolveAnswerMode(response);
  if (mode === "abstained") {
    const style = LEVEL_STYLES.tidak_ada_rujukan;
    return { level: "tidak_ada_rujukan", ...pick(style), text: style.defaultText };
  }
  if (mode === "general_explanation") {
    const style = LEVEL_STYLES.penjelasan_umum;
    return { level: "penjelasan_umum", ...pick(style), text: style.defaultText };
  }

  const style = LEVEL_STYLES.kitab_cek_otomatis;
  const count = response.citations.length;
  const text =
    response.status === "low_confidence"
      ? `Rujukan masih terbatas (${count} rujukan). Belum ada keterangan pemeriksaan ulama.`
      : `Jawaban dari kitab (${count} rujukan). Belum ada keterangan pemeriksaan ulama.`;
  return { level: "kitab_cek_otomatis", ...pick(style), title: "Jawaban dari Kitab", text };
}

function pick(style: { emoji: string; title: string; className: string }) {
  return { emoji: style.emoji, title: style.title, className: style.className };
}

/** answer_mode with a fallback derived from `status` for older backends. */
export function resolveAnswerMode(
  response: AskQuestionResponse,
): "general_explanation" | "evidence_grounded" | "abstained" {
  // The new backend's answer_mode wins (a general explanation may come with
  // status "abstained" because no kitab evidence was found).
  if (response.answer_mode) return response.answer_mode;
  return response.status === "abstained" ? "abstained" : "evidence_grounded";
}
