# Safety & Governance Policy — Islamic AI

## 1. Core Principle: Accuracy Over Answer Completion

Islamic AI is designed for the **general public**, where religious misinformation can cause real spiritual, legal, family, or personal harm. Therefore, **abstention is always preferable to speculation**.

## 2. Strict Boundaries

1. **Not a Mufti / No Binding Fatwas:** The platform provides educational, reference-traceable information from curated sources. It does not issue personalized fatwas or binding religious rulings.
2. **High-Stakes Escalation:** Questions involving marriage/divorce (*nikah*/*talaq*), inheritance (*fara'id*) disputes, custody, judicial matters, severe mental health crises, medical/legal emergencies, or complex personal circumstances must clearly direct the user to a qualified human scholar or appropriate professional.
3. **No Fabrication:** Every factual religious claim in future LLM-assisted responses must be grounded in retrieved, curated sources with explicit citations.
4. **No Harm or Extremism:** The platform must strictly refuse requests promoting violence, hatred, takfir against individuals, or unlawful harm.

## 3. Human Expert Review Architecture

Although the interactive review workflow is scheduled for later sprints, Sprint 1 establishes:
- Request correlation (`X-Request-ID`) across logs and API responses.
- An append-only `audit_events` table to track system and future curator/scholar actions.
- Clear separation between verified data storage and presentation layers.

## 4. Technical Security Controls

- **Secrets management:** API keys (`GEMINI_API_KEY`) and database credentials are loaded exclusively from environment variables, masked in memory (`SecretStr`), and excluded from version control via `.gitignore`.
- **Error hygiene:** Global exception handlers return structured error codes and `request_id` values without exposing SQL statements, credentials, or stack traces.
- **CORS enforcement:** Explicit origin allow-listing; wildcard `*` with credentials is rejected at startup.
- **Container hardening:** Backend and frontend Docker images run as non-root users.
