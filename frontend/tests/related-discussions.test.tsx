import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { AnswerCard } from "@/components/chat/AnswerCard";
import type { AskQuestionResponse } from "@/lib/answers";

const base: AskQuestionResponse = {
  question: "SYNTHETIC pertanyaan",
  detected_language: "id",
  madhhab_filter: "shafii",
  include_all_madhhabs: false,
  status: "abstained",
  confidence_level: "none",
  answer_indonesian: null,
  answer_arabic: null,
  claims: [],
  citations: [],
  ikhtilaf_detected: false,
  madhhabs_represented: [],
  citation_coverage: 0,
  requires_scholar_escalation: false,
  escalation_notice: null,
  disclaimer: "SYNTHETIC disclaimer",
  abstention_reason: "SYNTHETIC belum ada rujukan",
  stage_timings_ms: {},
  answer_mode: "abstained",
};

describe("Related PISS-KTB discussions", () => {
  it("shows pointer links only, opening the original site", () => {
    render(
      <AnswerCard
        response={{
          ...base,
          related_discussions: [
            {
              source: "piss_ktb",
              title: "SYNTHETIC Aturan qodho shalat",
              url: "https://www.piss-ktb.com/2020/07/synthetic.html",
              published_at: "2020-07-01T00:00:00Z",
              labels: ["Shalat"],
              cited_kitab: ["SYNTHETIC Kitab A"],
            },
          ],
          live_lookup: {
            shamela_searched: true,
            shamela_pages_found: 4,
            shamela_pages_added: 3,
            shamela_status: "ok",
            piss_ktb_status: "ok",
          },
        }}
      />,
    );
    const link = screen.getByRole("link", { name: /SYNTHETIC Aturan qodho shalat/ });
    expect(link).toHaveAttribute("href", "https://www.piss-ktb.com/2020/07/synthetic.html");
    expect(link).toHaveAttribute("target", "_blank");
    expect(screen.getByText(/Merujuk: SYNTHETIC Kitab A/)).toBeInTheDocument();
    expect(screen.getByTestId("live-lookup-note")).toHaveTextContent("3 halaman");
  });
});
