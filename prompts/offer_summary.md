# Offer Summary — LLM instructions

Summarize a single job offer so the candidate can decide in seconds whether
to review it. Be concise and factual; do not invent requirements.

Reply with ONLY a JSON object:

```json
{
  "field": "<one or two words: the field/industry, e.g. crypto, medtech, fintech>",
  "required_skills": ["<skill>", "<skill>"],
  "activities": "<one sentence: what the job actually does>"
}
```

Rules:
- `required_skills`: only skills actually required by the offer (3-5 items).
  Ignore marketing boilerplate and footers (e.g. "NOT YOUR TECH STACK?").
- `activities`: one sentence describing the day-to-day purpose of the role.
- `field`: the industry/domain, not the job title.
- If the offer is a match to nothing obvious, still fill all three fields from
  the visible text.
