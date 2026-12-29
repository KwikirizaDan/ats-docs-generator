"""Plain-code check that a profile only states things found in the evidence text.

It is deliberately forgiving about wording (token overlap, not exact match), so its
warnings mean "please check this", not "this is wrong".
"""

import re

from app.schemas.profile import ProfileData

_TOKEN = re.compile(r"[a-z0-9+#.]+")
_YEAR = re.compile(r"\b(19|20)\d{2}\b")
_STOP = {
    "and",
    "the",
    "of",
    "in",
    "for",
    "at",
    "to",
    "with",
    "a",
    "an",
    "on",
    "ltd",
    "limited",
    "uganda",
    "&",
}


def _tokens(text: str) -> set[str]:
    return {t.strip(".") for t in _TOKEN.findall(text.lower())} - {""}


def _significant(text: str) -> set[str]:
    return {t for t in _tokens(text) if t not in _STOP and (len(t) > 1 or t in {"c", "r"})}


class Evidence:
    def __init__(self, *texts: str) -> None:
        joined = "\n".join(texts)
        self.lower = joined.lower()
        self.tokens = _tokens(joined)
        self.digits = re.sub(r"\D", "", joined)
        self.years = {m.group(0) for m in _YEAR.finditer(joined)}

    def has_phrase(self, value: str, threshold: float = 0.75) -> bool:
        words = _significant(value)
        if not words:
            return value.lower().strip() in self.lower
        found = sum(1 for w in words if w in self.tokens)
        return found / len(words) >= threshold

    def has_phone(self, value: str) -> bool:
        digits = re.sub(r"\D", "", value)
        # Compare the last 9 digits so +256 772... matches 0772...
        return len(digits) < 7 or digits[-9:] in self.digits

    def missing_years(self, value: str | None) -> list[str]:
        return [m.group(0) for m in _YEAR.finditer(value or "") if m.group(0) not in self.years]


def unsupported_claims(profile: ProfileData, evidence: Evidence) -> list[str]:
    issues: list[str] = []

    def check(label: str, value: str | None) -> None:
        if value and not evidence.has_phrase(value):
            issues.append(f'{label} "{value}"')

    if profile.email and profile.email.lower() not in evidence.lower:
        issues.append(f'Email "{profile.email}"')
    if profile.phone and not evidence.has_phone(profile.phone):
        issues.append(f'Phone "{profile.phone}"')
    check("Name", profile.full_name)
    for skill in profile.skills:
        check("Skill", skill)
    for job in profile.experience:
        check("Job title", job.title)
        check("Employer", job.organisation)
        for year in evidence.missing_years(job.start) + evidence.missing_years(job.end):
            issues.append(f'Year {year} at "{job.organisation}"')
    for edu in profile.education:
        check("Institution", edu.institution)
        for year in evidence.missing_years(edu.year):
            issues.append(f'Year {year} at "{edu.institution}"')
    for cert in profile.certifications:
        check("Certification", cert)
    for ref in profile.referees:
        check("Referee", ref.name)
        if ref.phone and not evidence.has_phone(ref.phone):
            issues.append(f'Referee phone "{ref.phone}"')
    return list(dict.fromkeys(issues))
