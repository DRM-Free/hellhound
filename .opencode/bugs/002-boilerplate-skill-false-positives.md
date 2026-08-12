# Bug #2 — Listing boilerplate triggers skill false positives

**Status:** open
**Severity:** high
**Area:** curator

## Description

Marketing boilerplate inside a listing matches the user's skills, making
irrelevant offers score high. Substring skill matching over the whole
description cannot tell boilerplate from real requirements.

## Evidence

- docs/feedback-analysis.md: Lemon.io Graphic Designer — the footer
  "NOT YOUR TECH STACK?" and what follows "is generating false positives".
- Root cause: `curator._matched_skills` searches the entire description text,
  including footers that enumerate stacks the employer is NOT hiring for.

## Proposed fix

- Have the LLM (or a pre-pass) judge whether matched skills appear in actual
  requirements vs. boilerplate/footers; or strip known boilerplate before
  matching.
- Revalidate against the collected labels once fixed.
