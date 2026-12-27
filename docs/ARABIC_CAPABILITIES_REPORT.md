# Arabic Capabilities Report — Ky.ai (2026-12-27)

## What is guaranteed
- **Verbatim Arabic from the DB.** Citation cards are built only from database rows
  (`verifier.build_db_citation_card`); `original_arabic_text` is never passed
  through the model or the sanitizer on the way out (tested in
  `tests/test_answers_modes.py::test_arabic_citations_preserved_verbatim`).
  Sanitization (`policy.sanitize_untrusted_text`) is applied only to the copy sent
  to Gemini inside the prompt.
- **Arabic questions → Arabic answers.** `language_preference="ar"`, or `auto` with
  an Arabic-script question, sets the display language to Arabic. Mode A then
  receives `<answer_language>ar</answer_language>` and returns `answer_arabic`
  (`answer_indonesian` is null); grounded prompts receive `Preferred language: ar`;
  abstention, disclaimer, escalation and evidence labels have Arabic variants.
- **Arabic guards.** The Mode A guard and the general_context ruling guard include
  Arabic patterns: قال الإمام/الشيخ, في كتاب …, known titles (المجموع، فتح المعين،
  تحفة المحتاج …), ج/ص/الجزء/الصفحة + Arabic-Indic or Latin digits, رواه/أخرجه/صححه,
  قال رسول الله, قال تعالى and ﴿…﴾, سورة … + number, أجمع العلماء/ذهب الجمهور, and
  ruling words (يجب، واجب، حرام، يجوز، لا يجوز، يبطل، شروط، أركان …).
- **Classifier/rewriter** keep the language of the latest question.

## Limits
- Question-language detection is script-based (`retrieval.query_processor`);
  Arabic written in Latin transliteration is treated as Indonesian.
- Arabic ruling-vocabulary matching is substring-based (no word boundaries for
  attached clitics), so it may over-reject a general_context — the safe direction.
- Mode A Arabic quality has been spot-checked live (see
  GEMINI_INTEGRATION_REPORT.md) but not scholar-reviewed.
