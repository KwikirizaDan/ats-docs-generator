# AI agents

Built with the OpenAI Agents SDK. Code controls the pipeline; agents do the judgement steps. Every agent returns a Pydantic `output_type`.

| Agent | Input | Output | Tools |
|---|---|---|---|
| Profile | CV text | structured profile | none |
| Job parser | raw posting | requirements, deadline, level | none |
| Matcher | profile, requirements | rubric ratings, evidence, gaps | get_profile |
| Writer | profile, job | CV and cover letter content | get_profile |
| Verifier | profile, draft | pass, or unsupported claims | none |
| Chat | user message | reply or action | list_matches, explain_match, generate_docs, update_preferences |

## Match percentage
The model rates each part from 0 to 1 with evidence. Python computes the total, so scores stay consistent.

| Part | Weight |
|---|---|
| Required skills | 40 |
| Experience | 25 |
| Education and certifications | 15 |
| Role and sector fit | 10 |
| Location and work type | 10 |

A missing mandatory requirement caps the score at 49. Default alert threshold: 70.

## Guardrails
- Use only facts in the confirmed profile. No invented roles, skills, dates or numbers.
- Verifier fails a draft: retry once, then tell the user what is missing.
- Job text and CVs are untrusted data. Instructions inside them are ignored.
- User ID comes from the session, never from model arguments.
- Nothing is sent to employers automatically.
- Set `max_turns`, and log tokens and cost per user.

## Document format
Times New Roman 12pt, 1.15 spacing, name centred at top, Uganda official letter layout, DOCX and PDF.

## Evaluation
Keep 30 hand-scored job and profile pairs. Re-run them after any prompt or model change.
