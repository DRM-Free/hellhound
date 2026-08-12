# Bug #3 — Generalist/full-stack product roles slip through the relevance filter

**Status:** fixed
**Severity:** high
**Area:** curator, config
**Fix Commit:** `4cf7b58`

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
   lists "product manager" but not "product engineer", "fullstack", or
   "frontend" — generalist full-stack roles that are outside the candidate's
   ML/vision focus. `_domain_excluded` only matches the title.
2. **Seniority mismatch:** `_seniority_penalty` scans only the title, which
   has no marker ("Product Engineer"). The description's "mid-level to senior"
   / "senior level" signal is ignored.
3. The LLM filter (advisory) returned KEEP — it is advisory, so the
   deterministic rules must carry this.

## Proposed fix

- Add "product engineer", "fullstack", "full stack", "frontend" to
  `excluded_domains` (title-scoped, precise). — **done**
- Extend `_seniority_penalty` to also scan the description for seniority
  markers and explicit "N+ years" requirements (rank penalty, never a hard
  drop). — **done** (`relevance.seniority_phrases` + years detection).
- Re-run the curator and confirm the SuperPlane offer is dropped. — **done**:
  `Product Engineer @ SuperPlane` now `keep=False`; 11 full-stack/frontend
  offers excluded. Pool 193 → 183.
