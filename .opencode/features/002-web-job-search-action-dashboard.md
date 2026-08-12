# Feature #2 — Web job-search action dashboard

**Status:** proposed
**Priority:** medium
**Area:** web, process

## Description

A web-based dashboard listing job-search tasks that need the user's attention,
e.g., messaging recruiters, following up on applications, reviewing saved
leads, or acting on flagged listings.

## Motivation

- The dev dashboard (issue_tui.py) tracks development tasks (bugs, features).
  Job-search tasks are a different concern and will not clutter it.
- A browser-accessible view complements `output/prioritized_leads.md` and the
  needs-input queue for recruiter interactions.

## Proposed scope

- List tasks from a structured data source (e.g., `needs_input.json` or a
  dedicated task file) with due/status fields.
- Mark tasks done in place; link out to relevant leads.
- Not started yet — deferred until the dev dashboard and tracking flow settle.

## Notes

- Keep the dev dashboard (issue_tui.py) as the single tracker for development
  tasks; this feature targets the job-search workflow only.
