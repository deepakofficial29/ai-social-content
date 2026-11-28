# Caption Generation

Generation uses a modular prompt containing direct observations without uncertainty notes and a structured plan. Interpretations, inferences, and uncertain observations are excluded from factual support. It requests three approaches by default: direct and concise, storytelling, and engagement-oriented. One to five variants are allowed.

Platform-specific formatting is guided by configuration; exact character limits are not asserted because platform rules change. Official rules and reviewed behavior should be recorded before relying on exact limits.

Grounding checks compare caption claims against direct observations only and are lexical heuristics, not semantic proof. Captions marked unverified require review; even a verified result should receive human review for translated speech, context, tone, and platform fit.

If a provider fails or returns invalid JSON, the generator creates a conservative evidence-only fallback from direct evidence and records a warning. This fallback is still passed through grounding validation and is not reported as hosted inference.
