# Feature #5 — Seniority-aware scoring

**Status:** implemented
**Priority:** high
**Area:** curator, process

## Description

The pipeline scores role + skills + location but has no seniority dimension,
so Senior/Lead/Staff/Director offers surface alongside level-appropriate ones.

## Evidence (docs/feedback-analysis.md)

- "I am not senior, I have 3 yoe" (Toptal Senior SWE)
- "8+ years technical project management, I am not a manager" (Instacart)
- "2+ years leadership… no experience" (AlgaeCal QA Lead)
- "my experience is lacking" (Toptal Tech Lead)

## Proposed

- Detect seniority markers in titles (senior, staff, lead, principal,
  director, head, manager) and apply a scoring penalty relative to the
  candidate's level.
- Expose the candidate's seniority (e.g., ~3 yoe, mid-level) in the CV profile
  and/or `config/user_prefs.json` and use it in both the deterministic score
  and the LLM prompt.
- Avoid a hard filter (false negatives); penalize and rank lower instead.

## Progress

- **Implemented (2026-08-12):** `config/user_prefs.json` `relevance` block
  (seniority_markers, seniority_penalty). `src/curator.py:_seniority_penalty`
  subtracts up to 2× the per-marker penalty from the score (rank-lower, never
  hard-drop). Domain mismatches (devops, security, design, sales, support,
  finance, ...) are hard-excluded via `relevance.excluded_domains`, and
  `relevance` also drives the location description exclusions
  ("remote from Spain").
