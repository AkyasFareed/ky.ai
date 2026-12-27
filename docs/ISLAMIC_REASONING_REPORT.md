# Islamic Reasoning Report — Ky.ai answer modes (2026-12-27)

## Principle
General model knowledge must never impersonate cited evidence. Ky.ai therefore
separates *what kind of answer* it gives from *whether evidence exists*.

## Question types (`question_type`)
| Type | Examples | Classifier |
|---|---|---|
| `general_concept` | "apa itu thaharah", "beda fardhu dan sunnah", "apa itu ijma", "ما معنى الاجتهاد" | Gemini JSON (`classify_question@1.0.0`) + keyword fallback |
| `ruling` | hukum, syarat, rukun, sah/batal, boleh/halal/haram, tata cara | explicit ruling words always override a model "concept" label |
| `high_stakes` | talak, waris, hak asuh, hudud, aborsi, bunuh diri | `policy.assess_high_stakes` regex always wins; model may add more |
| `out_of_scope` | non-Islamic or unsafe (violence, takfir) | model; overruled when the question is clearly Islamic |

When unsure, the system picks `ruling` (which abstains without evidence).

## Answer modes (`answer_mode`)
1. **`evidence_grounded` (Mode B)** — retrieval-first, unchanged strict pipeline:
   only retrieved passage IDs may be cited, fabricated IDs are stripped, zero
   verified claims ⇒ abstain. Preferred whenever retrieval finds evidence, even
   for concept questions. Citations carry `review_level`
   (`scholar_reviewed` / `auto_checked`), `source_type`, `authority_type` and labels.
   Evidence label: "Dari kitab, sudah diperiksa ulama" only when *every* cited
   passage is scholar-reviewed; otherwise "Dari kitab, dicek otomatis (belum
   diperiksa ulama)".
2. **`general_explanation` (Mode A)** — only for `general_concept` with no usable
   evidence. Plain educational explanation labelled "Penjelasan umum AI — bukan
   kutipan kitab dan bukan fatwa". Post-generation guard (below); one strict
   regeneration; otherwise abstain.
3. **`abstained`** — rulings and high-stakes questions without evidence are never
   answered from model memory. Rulings may receive a short, labelled
   `general_context` (concept meaning only, e.g. what wudhu is), produced with a
   structured `states_ruling` field and rejected if it contains *any* ruling
   vocabulary (wajib, haram, boleh, sah, batal, syarat, rukun, harus, يجوز, واجب…).
   Configurable via `LLM_RULING_GENERAL_CONTEXT_ENABLED` (default on).

## Mode A citation guard (`app/answers/guards.py`)
Blocks: kitab titles (generic "kitab <Name>" + known Shafi'i/hadith titles, Latin
and Arabic), page/juz/jilid/volume/nomor numbers, "menurut Imam X dalam kitab Y",
"Imam X berkata/berpendapat", "قال الإمام", hadith collection references (HR …,
diriwayatkan oleh …, رواه/أخرجه), gradings of a specific hadith, isnad openings,
quoted "Rasulullah bersabda: «…»", Quran verse numbers (QS, surah X:Y, ayat N,
(2:183), سورة … ٦), "Allah berfirman:", consensus/majority claims ("para ulama
sepakat", "jumhur", أجمع العلماء), fatwa/bahtsul-masail attributions, reference
lists and footnote markers, explicit verdicts ("hukumnya wajib"). The model's own
structured flags `mentions_specific_sources` / `states_ruling` are also enforced.
Definitional mentions ("hadits shahih adalah…", "ijma adalah kesepakatan para
mujtahid…", "Mazhab Syafi'i dinisbatkan kepada Imam …") pass.

## Madhhab & authority separation
- Grounded prompt: with `include_all_madhhabs` every claim must carry a madhhab;
  citations are ordered/grouped by madhhab and `citations_by_madhhab` is returned.
- Each source block carries `authority` = classical_madhhab_text |
  scholar_opinion | nu_institutional_decision | institutional_fatwa |
  community_qa. Community Q&A is labelled "Tanya-jawab komunitas (bukan fatwa
  resmi)". A grounded answer that says "fatwa NU"/"keputusan NU" without citing a
  `bahtsul_masail`/`institutional_fatwa` source is rejected (abstain).
- Any cited passage with `risk_level == "high"` forces scholar escalation.

## Known limits
- Regex guards are heuristic; adversarial paraphrase without names/numbers
  (e.g. "a famous early scholar said …") can pass. Mitigated by the structured
  self-report and the strict prompt, not eliminated.
- Mode A accuracy is not verified by scholars; it is explicitly labelled and kept
  to concepts. A bank of reviewed concept questions should be added to
  `retrieval/evaluation.py`-style regression tests before widening Mode A.
