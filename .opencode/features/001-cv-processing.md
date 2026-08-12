# Feature #1 — CV processing for targeted LLM curation

**Status:** implemented
**Priority:** high
**Area:** process, curator

## Description

Parse the user's CV (`config/cv.pdf`) and derive a structured profile that the
curator feeds to the local LLM, so scoring and analysis target the user's
actual background instead of only the generic preference lists in
`config/user_prefs.json`.

## Motivation

- `config/user_prefs.json` lists aspirational roles/skills but the user's real
  experience (years, concrete technologies, medical-imaging/signal-processing
  specifics) lives in the CV.
- The curator's LLM prompt previously injected only the preference lists. A
  CV-derived profile gives the LLM concrete, truthful context, improving match
  analysis and reducing false positives.

## Implementation notes

- `src/cv.py` extracts text via `pdftotext` (poppler, subprocess) with a stdlib
  zlib fallback, derives a profile (skills, role hits, seniority, years,
  degrees, truncated headline), and writes `output/cv_profile.json`.
- `src/curator.py:build_prompt` injects the profile when Ollama enrichment is
  active; preferences still come from `config/user_prefs.json` only.
- `config/cv.pdf` is private and gitignored; raw CV text is never persisted or
  printed.

## Verification

- Real CV extracted 3 skills (biomedical, python, pytorch), 2 role hits, master
  degree. Seniority/years absent from source document, so they derive empty.
- Tests in `tests/test_cv.py`: extraction fallback, profile derivation, prompt
  assembly with/without a profile.
