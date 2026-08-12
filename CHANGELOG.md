# Changelog

All notable user-facing changes are listed here, newest first. Version numbers
follow the pattern in `VERSION` and are bumped via `scripts/bump-version.sh`.

## [0.1.0] 2026-08-12

- Initial modular pipeline: fetcher (We Work Remotely, Remotive, Landing.Jobs),
  curator (Ollama LLM + rule-based scoring), organizer (prioritized Markdown leads).
- Preferences live only in `config/user_prefs.json` (private, gitignored).
