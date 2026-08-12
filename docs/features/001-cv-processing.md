# Feature #001 — CV processing for targeted LLM curation

- **Status:** implemented
- **Filed:** 2026-08-12
- **Implemented:** 2026-08-12
- **Artifacts:** `config/cv.pdf` (private input), `output/cv_profile.json` (derived profile)

## Summary

Parse the user's CV (`config/cv.pdf`) and derive a structured profile that the
curator feeds to the local LLM, so scoring and analysis target the user's
actual background instead of only the generic preference lists in
`config/user_prefs.json`.

## Motivation

- `config/user_prefs.json` lists aspirational roles/skills but the user's real
  experience (years, concrete technologies, medical-imaging/signal-processing
  specifics) lives in the CV.
- The curator's LLM prompt currently injects only the preference lists. A
  CV-derived profile gives the LLM concrete, truthful context, improving
  match analysis and reducing false positives.

## Requirements

1. Extract text from `config/cv.pdf`.
2. Derive a lightweight profile from that text: detected skills, likely
   experience/seniority signals, any explicitly stated target role phrases.
3. Persist the derived profile to `output/cv_profile.json` (transient artifact,
   regenerated per run) so later stages and the dashboard can inspect it.
4. Inject the profile into the curator's LLM prompt at runtime as candidate
   context; preferences stay read from `config/user_prefs.json` only.
5. Never hardcode CV content, and never print or log CV-derived personal data
   beyond what is needed for scoring.

## Design constraints

- Stdlib-only `src/`. PDF text extraction must not add third-party deps:
  prefer calling `pdftotext` (poppler, Arch) via subprocess; if unavailable,
  degrade to a minimal zlib-based extraction or an empty profile — never crash.
- `config/cv.pdf` is private and must be gitignored like `config/user_prefs.json`.

## Acceptance criteria

- `python3 src/cv.py` (new stage helper or tool) extracts and writes
  `output/cv_profile.json` without errors; missing/unparseable CV yields an
  empty profile, not a crash. — **done**
- Curator prompt includes the CV profile when present. — **done**
  (`src/curator.py:build_prompt`; profile loaded via `src/cv.py:load_profile`
  only when Ollama enrichment is active).
- Tests cover: text extraction fallback, profile derivation, curator prompt
  assembly with/without a profile. — **done** (`tests/test_cv.py`).

## Verification notes

- Real CV (`config/cv.pdf`): extracted 3 skills (biomedical, python, pytorch),
  2 role hits, master degree. Seniority/years signals absent from the source
  document, so they derive as empty — expected.
- Extraction uses `pdftotext` (poppler) via subprocess; a stdlib zlib-based
  fallback covers flate-compressed streams when poppler is missing.
