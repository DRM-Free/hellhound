# Feature #6 — LLM offer summary on the review card

**Status:** proposed
**Priority:** high
**Area:** web, curator

## Description

Show a short LLM-generated summary of each offer so the role's goal is
immediately visible without reading the full description.

## Evidence (docs/feedback-analysis.md)

- Instacart AI Engagement Manager: "I think an agent should be able to
  summarize offers when necessary to explain the goal of the position so it
  becomes immediately visible whether I am cut for a role or interested in the
  stack."

## Proposed

- Curator (or a reviewer-specific LLM call) produces a 1–2 sentence summary
  per offer; the review card shows it above the description.
- Local LLM only (same stack); degrade gracefully when the LLM is down.
