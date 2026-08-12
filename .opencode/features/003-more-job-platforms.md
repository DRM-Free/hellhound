# Feature #3 — Support additional job platforms

**Status:** proposed
**Priority:** high
**Area:** fetcher

## Description

Expand the fetcher's platform coverage per `docs/platform-strategy.md`. The
strategy has three phases:

- **Phase 1 — Direct-to-Founder & Startup Hubs:** Wellfound (AngelList) for
  early-stage MedTech/HealthTech/AI startups. Landing.Jobs is already fetched.
- **Phase 2 — Vetted Tech & Engineering Contract Networks:** Gun.io,
  FreelancerMap, Upwork (high-value, specialized contracts).
- **Phase 3 — Premium Remote Curators (sourcing):** Remote OK, JustRemote, for
  finding companies whose engineering leads can be reached directly on
  LinkedIn. We Work Remotely and Remotive are already fetched.

## Implementation constraints

- Stdlib-only `src/`; per-platform try/except so a broken endpoint never
  crashes the stage (partial success allowed, reported via heartbeat).
- Use only public RSS/API endpoints and respect terms of use. Some platforms
  (e.g., Wellfound, Upwork) may require authentication or expose no public
  feed — verify before implementing; if a platform needs auth or has no public
  API, document that in the platform's fetcher stub rather than shipping
  credentials.
- Preferences and strategy stay out of code: reading them comes from
  `config/user_prefs.json`; the usage notes (direct founder contact, no
  Easy-Apply funnels) apply to the human workflow and live in the docs note.
- New platforms register in `src/fetcher.py:PLATFORMS` + `FETCHERS` and surface
  in the dashboard's Platform Health panel.

## Notes

- Tracked in `docs/platform-strategy.md`; this feature covers fetching only.
- **Sourcing gap:** the current three feeds (WWR, Remotive, Landing.Jobs)
  undersupply dedicated vision/sensor/medical/agriculture roles. The mission
  focus ranking (`config/user_prefs.json` `focus`) surfaces the few that
  exist, but to be "presented with more multidisciplinary, real-world-impact
  offers" the pool itself must grow — Wellfound (MedTech/HealthTech/AI
  startups) and targeted sources are the lever, not ranking tweaks.
