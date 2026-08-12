# Bug #3 — Generalist/full-stack product roles slip through the relevance filter

**Status:** fixed
**Severity:** high
**Area:** curator, config
**Fix Commit:** `4cf7b58` (first fix); superseded by the agent-based pivot (v0.14.0)

## Description

Offers for generalist full-stack "product engineer" roles are not excluded and
not seniority-penalized, so the reviewer sees offers that are a wrong match on
both stack and seniority.

## Evidence

- User review: `Product Engineer @ SuperPlane` (uid
  `weworkremotely:https://weworkremotely.com/remote-jobs/superplane-product-engineer-1`)
  kept with score 22.8, tier low, `llm_drop=False` (the LLM filter did not flag
  it either).
- The description is explicit: "Everyone is a well-rounded builder who moves
  across the stack ... one day building an API endpoint, the next polishing a
  React surface" and "someone at a mid-level to senior level".

## Root causes

1. **Stack mismatch:** `config/user_prefs.json` `relevance.excluded_domains`
   listed "product manager" but not "product engineer", "fullstack", or
   "frontend" — generalist full-stack roles that are outside the candidate's
   ML/vision focus. `_domain_excluded` only matched the title.
2. **Seniority mismatch:** `_seniority_penalty` scanned only the title, which
   has no marker ("Product Engineer"). The description's "mid-level to senior"
   / "senior level" signal is ignored.
3. The LLM filter (advisory) returned KEEP — it is advisory, so the
   deterministic rules must carry this.

## Resolution

- **Superseded by the agent-based pivot (v0.14.0):** deterministic domain
  hard-exclusion was removed entirely; the LLM now judges stack and seniority
  per offer (KEEP/MAYBE/DROP). `Product Engineer @ SuperPlane` is now `DROP`
  ("Not a Machine Learning role") and hidden at moderate/strict review levels.
  The seniority-penalty extension (description phrases + N+ years) from the
  first fix commit (`4cf7b58`) remains in the scoring.
