# Data model

| Table | Key fields |
|---|---|
| users | id, telegram_chat_id (unique), clerk_id, consent_at |
| profiles | user_id, data (jsonb), version, confirmed_at |
| preferences | user_id, roles, locations, min_score |
| cvs | id, user_id, file_path, parsed_text |
| jobs | id, source, url, hash (unique), title, company, location, description, requirements (jsonb), deadline |
| matches | id, user_id, job_id, score, breakdown (jsonb), gaps, status; unique(user_id, job_id) |
| documents | id, match_id, type, format, path, profile_version |
| agent_runs | id, user_id, agent, model, tokens, cost, status |

Index `jobs.deadline` and `matches(user_id, score)`.

## Privacy
Follow Uganda's Data Protection and Privacy Act, 2019: consent, minimal data, private file storage, deletion on request. Tell users their CV is processed by the AI provider.
