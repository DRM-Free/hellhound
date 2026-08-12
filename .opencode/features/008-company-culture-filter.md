# Feature #8 — Company-culture and values filter

**Status:** proposed
**Priority:** medium
**Area:** curator, process

## Description

Flag companies whose listings advertise "cringe" values or strong hierarchy,
and treat self-advertised "great places to work" with more scrutiny, not less.

## Evidence (docs/feedback-analysis.md)

- Jumio DevOps: "Company values are cringe: 'High iq and eq', 'curious and
  coachable'. The llm should filter out companies that enforce strong
  hierarchy and seem to be a bad place to work. Additional note: Places that
  advertise themselves as 'good places to work' also need more scrutiny, not
  less."

## Proposed

- LLM/description analysis flags culture-red-flag phrasing (e.g., "high iq and
  eq", "hustle", "work hard play hard", "we're a family", "elite").
- Reported as a signal on the review card and/or as a scoring penalty; keep it
  as soft evidence, not a hard exclusion.
- This is the modern, data-driven successor to the removed penalty-keyword
  block (which never matched real offers).
