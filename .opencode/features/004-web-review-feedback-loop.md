# Feature #4 — Web review tool with human feedback loop for curation tuning

**Status:** in-progress
**Priority:** high
**Area:** web, curator, process

## Description

A web-based tool that lets the user quickly review job offers and give short
feedback (e.g., "relevant / not relevant / why"), so the general search and
curation rules can be tuned from real human signal instead of guessed weights.

## Motivation

- Curation weights and keyword lists in `config/user_prefs.json` are guesses.
  A human-in-the-loop dataset turns rule tuning into a data-science problem:
  collect labels, evaluate curation methods (precision/recall), and iterate.
- The user wants **data-science techniques with the human in the loop from the
  start** to evaluate the best curation methods.
- Avoid false negatives: filtering offers out early (e.g., by target role only)
  loses good matches. A feedback loop measures how many relevant offers the
  current rules miss and shows what early filters cost.

## Proposed workflow

1. Pipeline produces scored offers (as today).
2. User opens the web tool and quickly labels a sample (thumbs up/down + optional
   short reason; swipe-style review of title, company, location, snippet).
3. Labels are stored locally (feedback DB/JSON), never sent anywhere.
4. The curator can later tune `config/user_prefs.json` (weights, keywords,
   thresholds) from the labels, or the tool suggests rule changes for approval.

## Future direction (captured, not in scope now)

- A small local language model to (a) filter offers and (b) expand/broaden the
  keyword set used when querying websites, so queries return **as many results
  as possible** and early filtering does not cause false negatives.

## Relationship to other features

- **Feature #2** (web job-search action dashboard) is about tracking actionable
  tasks (recruiters, follow-ups). This feature is about **feedback-driven rule
  tuning**; they are separate concerns and can share the web shell.
- Complementary to Feature #3 (more platforms): more sources → more offers →
  more labels → better rules.

## Progress

- **Done (2026-08-12):** review UI (`scripts/tools/review_web.py` +
  `web/review.html`) presents kept offers one at a time with Yes/Maybe/No +
  optional comment; ratings stored by `src/feedback.py` to
  `data/feedback_fallback.json` (atomic writes, upsert by uid), which also
  lights up the issue_tui.py Feedback panel.
- **Done (2026-08-12):** first label batch (22 ratings) analyzed and documented
  in `docs/feedback-analysis.md`; evidence-based improvements filed as
  features #5–#8 and bugs #1–#2.
- **Done (2026-08-12):** feedback-informed relevance filtering:
  deterministic rules (domain exclusion, seniority penalty, description
  location exclusions) plus an LLM filter (`src/filter_llm.py`,
  `prompts/offer_filter.md`) that flags likely-irrelevant offers using the
  candidate's prior feedback. The LLM verdict is **advisory** (a warning badge
  + default-hidden view in the review UI) because a 7b model dropped 4 offers
  the user marked "maybe" when given hard-drop power.
- **Remaining:** rule tuning from labels (evaluate precision/recall, adjust
  weights), and later the small local LM for offer filtering and query-keyword
  expansion.

## Notes / config simplification

- A human edits `config/user_prefs.json`. It should stay short and
  self-explanatory: distinct concerns as their own small sections, redundant
  keyword lists merged, and data-driven findings (e.g., penalty keywords that
  never match real offers) removed rather than kept as dead weight.
