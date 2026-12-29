# Rules for coding agents
- Read README.md and ARCHITECTURE.md first. Work one ROADMAP phase at a time.
- Python 3.12, type hints, Pydantic v2, async I/O.
- Routes stay thin; logic goes in services.
- Schema changes go through Alembic.
- Tests mock OpenAI, Telegram and job sites.
- Never commit secrets or log CV contents and tokens.
