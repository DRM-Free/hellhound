# Bug #1 — Duplicate offers recur across pipeline runs

**Status:** open
**Severity:** medium
**Area:** fetcher

## Description

The same offer can appear in several runs with no cross-run deduplication
history, so the user reviews it repeatedly.

## Evidence

- docs/feedback-analysis.md: Toptal "Data Scientist for Top Cosmetic firm" —
  "Is this a duplicate? I feel like it has been seen a few times already."
- Dedup exists only within a single fetch (`fetch_with_heartbeat` dedupes by
  uid in one run), not across runs.

## Proposed fix

- Keep a persistent record of previously seen offer uids (e.g.,
  `output/seen_offers.json` or a small sqlite/json history) and mark or drop
  repeats on ingest; let the review UI distinguish "new" from "seen".
