"""The structured profile the Profile agent returns.

Every field is required but nullable, with no defaults, so the schema works with
OpenAI strict structured outputs. Dates are strings as written in the CV, e.g. "2021",
"March 2021" or "Present".
"""

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Experience(_Strict):
    title: str
    organisation: str
    location: str | None
    start: str | None
    end: str | None = Field(description='As written, e.g. "2023" or "Present"')
    highlights: list[str] = Field(description="Duties and achievements, close to the CV wording")


class Education(_Strict):
    qualification: str = Field(description='e.g. "Bachelor of Science in Computer Science"')
    institution: str
    year: str | None = Field(description="Year completed or range, as written")


class Referee(_Strict):
    name: str
    position: str | None
    organisation: str | None
    phone: str | None
    email: str | None


class ProfileData(_Strict):
    full_name: str | None
    email: str | None
    phone: str | None
    location: str | None
    headline: str | None = Field(description="Current or most recent job title")
    summary: str | None
    skills: list[str]
    experience: list[Experience] = Field(description="Most recent first")
    education: list[Education]
    certifications: list[str]
    languages: list[str]
    referees: list[Referee]
    target_roles: list[str] = Field(
        description="Up to 5 job titles this person is qualified for, based only on the CV"
    )


class ProfileRecord(BaseModel):
    """What we store in profiles.data: the profile plus what produced it."""

    profile: ProfileData
    # Facts the user told us while editing. They count as evidence alongside the CV.
    user_corrections: list[str] = Field(default_factory=list)
    # Items the grounding check could not find in the CV or corrections.
    warnings: list[str] = Field(default_factory=list)
    cv_id: int | None = None
