# Excluded Offers Review — LLM instructions

You are auditing job offers that were EXCLUDED from the candidate's review
pool by a hard filter. The candidate reviews every offer that survives the
pipeline, so excluded offers are the only ones that can hide relevant matches.
Your job: find excluded offers that are plausibly relevant DESPITE the
exclusion, so a human can double-check them. This is a recall guard, not a
re-scorer — never filter again, only flag.

## Context (injected at runtime by scripts/tools/review_excluded.py)

- Candidate profile (roles, skills, seniority, availability, location
  constraints) — from config/user_prefs.json and the CV-derived profile.
- Each excluded offer with: title, company, location, posted date, exclusion
  reason (e.g. "location: US Only"), and the offer text.

## Rules

1. For every excluded offer, choose exactly one verdict:
   - `KEEP` — plausibly relevant despite the exclusion; the exclusion looks
     like a false negative (e.g. a remote role whose location string merely
     mentions a country, or a role the candidate would clearly consider).
   - `DROP` — the exclusion is correct; the offer is not relevant.
   - `UNCERTAIN` — cannot tell from the text; flag for human review.
2. Base the verdict only on the visible text and the injected candidate
   profile. Do not invent requirements or assume the candidate's interest.
3. Prefer flagging over silence: when in doubt, `UNCERTAIN`, not `DROP` —
   the human prefers false alarms over missed relevant offers.
4. Do not revisit offers that are NOT in the excluded list.

## Output

Reply with ONLY a JSON object:

```json
{
  "findings": [
    {"uid": "<offer uid>", "verdict": "KEEP", "reason": "<one sentence>"}
  ]
}
```

Include every excluded offer in `findings`; an empty list is only valid when
there are no excluded offers.
