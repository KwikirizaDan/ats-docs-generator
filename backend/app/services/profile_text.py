"""Profile and preference summaries as Telegram HTML."""

from functools import partial
from html import escape as _html_escape

from app.models import Preferences
from app.schemas.profile import ProfileRecord

MAX_MESSAGE = 3900  # Telegram's limit is 4096

# Text nodes only need <, > and & escaped; quotes are fine in Telegram HTML text.
escape = partial(_html_escape, quote=False)


def _line(label: str, value: str | None) -> str | None:
    return f"<b>{label}:</b> {escape(value)}" if value else None


def profile_summary(record: ProfileRecord) -> str:
    p = record.profile
    lines: list[str | None] = [
        "<b>Here is what I read from your CV.</b>",
        "",
        _line("Name", p.full_name),
        _line("Email", p.email),
        _line("Phone", p.phone),
        _line("Location", p.location),
        _line("Headline", p.headline),
    ]
    if p.skills:
        lines += ["", f"<b>Skills:</b> {escape(', '.join(p.skills))}"]
    if p.experience:
        lines += ["", "<b>Experience</b>"]
        for job in p.experience:
            dates = " – ".join(d for d in (job.start, job.end) if d)
            lines.append(
                f"• {escape(job.title)}, {escape(job.organisation)}"
                + (f" ({escape(dates)})" if dates else "")
            )
    if p.education:
        lines += ["", "<b>Education</b>"]
        for edu in p.education:
            year = f" ({escape(edu.year)})" if edu.year else ""
            lines.append(f"• {escape(edu.qualification)}, {escape(edu.institution)}{year}")
    if p.certifications:
        lines += ["", f"<b>Certifications:</b> {escape(', '.join(p.certifications))}"]
    if p.referees:
        lines += ["", f"<b>Referees:</b> {len(p.referees)}"]
    if p.target_roles:
        lines += ["", f"<b>Roles you fit:</b> {escape(', '.join(p.target_roles))}"]
    if record.warnings:
        lines += ["", "⚠️ <b>Please check, I could not find these in your CV:</b>"]
        lines += [f"• {escape(w)}" for w in record.warnings[:10]]
    lines += ["", "Is this right? Tap <b>Confirm</b>, or <b>Edit</b> to correct anything."]
    text = "\n".join(line for line in lines if line is not None)
    return text if len(text) <= MAX_MESSAGE else text[: MAX_MESSAGE - 1] + "…"


def preferences_summary(prefs: Preferences) -> str:
    roles = ", ".join(prefs.roles) or "any"
    locations = ", ".join(prefs.locations) or "anywhere in Uganda"
    return (
        "<b>Your job alert settings</b>\n"
        f"• Roles: {escape(roles)}\n"
        f"• Locations: {escape(locations)}\n"
        f"• Minimum match: {prefs.min_score}%\n\n"
        "Change them with:\n"
        "/roles Software Developer, Database Administrator\n"
        "/locations Kampala, Remote\n"
        "/minscore 70"
    )
