# Feedback Analysis — first label batch

- **Date:** 2026-08-12
- **Source:** `data/feedback_fallback.json` (17 ratings collected via the web
  review tool, feature #4)
- **Purpose:** turn the first human labels into evidence for rule tuning.

## Label distribution

| rating | count |
|---|---|
| yes | 2 |
| maybe | 7 |
| no | 8 |

## What the labels say

### 1. Seniority mismatch is the dominant reason for "no" / "maybe"

The pipeline has **no seniority dimension**: it scores role + skills +
location, so Senior/Lead/Staff/Director offers surface at the same rank as
level-appropriate ones.

- Toptal Senior SWE — "I am not senior, I have 3 yoe"
- Instacart AI Engagement Manager — "8+ years technical project management, I
  am not a manager"
- AlgaeCal Automation QA (Lead) — "2+ years leadership, mentorship… no experience"
- Toptal Tech Lead — "interested … but my experience is lacking" (maybe)

→ **Feature #5 (seniority-aware scoring)** — highest-value change.

### 2. Domain / skillset mismatches slip through

- Coinbase ML CX — crypto domain ("No interest in crypto services")
- Wellhub Director Security/DevSecOps, Jumio DevOps, Jumio Customer Escalation
  (mobile/web), Lemon.io Graphic Designer — unrelated disciplines
- Domain/skillset is only partially captured by substring skill matching; the
  CV-derived profile exists but is not used in the deterministic score.

### 3. Boilerplate causes false positives

- Lemon.io Graphic Designer — the footer text "NOT YOUR TECH STACK?" matched
  the user's skills.
- The reviewer explicitly flagged this. → **Bug #2.**

### 4. Company culture / values matter

- Jumio DevOps — "Company values are cringe: 'High iq and eq', 'curious and
  coachable'. The llm should filter out companies that enforce strong
  hierarchy… Places that advertise themselves as 'good places to work' also
  need more scrutiny, not less." → **Feature #8.**

### 5. Recruitment-process cost is a recurring criterion

- Lemon.io Senior AI Engineer — "if the recruitment process is not too time
  consuming"
- A.Team — "High priority if process is not too costly"
- This re-validates the original anti-goal (no multi-stage hoops) — but as an
  LLM/description signal, not the inert keyword list that was removed.

### 6. Availability constraint

- GenAI (yes) — "Only available 9am to 8pm, Vienna time. No work is possible
  outside of this time frame."
- The availability window should be injected into LLM prompts and stored in
  `config/user_prefs.json`.

### 7. Duplicates across runs

- Toptal "Data Scientist for Top Cosmetic firm" "has been seen a few times
  already". → **Bug #1** (no cross-run dedup history).

### 8. Feature requests embedded in the feedback

- **Offer summarization:** "an agent should be able to summarize offers …
  explain the goal of the position" (Instacart) → **Feature #6.**
- **Application help:** "guidance as to how to apply or whether my profile is
  relevant" when an offer is flagged (Lithic) → **Feature #7.**

## Proposed actions

- Features #5–#8 and bugs #1–#2 filed in `.opencode/` (see index files).
- Add an availability window to `config/user_prefs.json` and surface seniority
  in the CV profile.

## Honest caveats

- **n = 17 and skewed:** most reviewed offers scored 28–63 (medium/low tiers);
  the sample is dominated by offers the pipeline already ranked low. Tuning on
  this alone risks overfitting. Keep collecting labels across all tiers.
- Some "no" reasons are **user preferences**, not ranking errors (crypto,
  availability, culture) — those are filters/context, not score fixes.
- The review tool stores `score_at_review` per label, so future precision/recall
  evaluation has the data it needs.
