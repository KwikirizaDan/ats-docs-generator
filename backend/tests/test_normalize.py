from datetime import date

from app.schemas.job import RawJob
from app.services.normalize import (
    job_hash,
    normalize_job,
    normalize_location,
    normalize_title,
    parse_date,
    strip_html,
)

TODAY = date(2026, 12, 29)


def raw(**overrides: object) -> RawJob:
    data: dict[str, object] = {
        "source": "test",
        "url": "https://jobs.example/1",
        "title": "Accountant",
        "company": "Acme Ltd",
        "deadline": "2027-01-20T00:00:00Z",
    }
    data.update(overrides)
    return RawJob.model_validate(data)


def test_strip_html_keeps_line_breaks_and_drops_tags() -> None:
    text = strip_html(
        "<div><b>Location:</b> Mbale</div><div><br></div><ul><li>CPA&nbsp;x</li></ul>"
    )
    assert text is not None
    assert "<" not in text
    assert "Location:" in text and "Mbale" in text and "CPA x" in text
    assert strip_html("") is None


def test_normalize_title() -> None:
    assert normalize_title("  SENIOR   ACCOUNTANT ") == "Senior Accountant"
    assert normalize_title("iOS Developer") == "iOS Developer"
    assert normalize_title("HR") == "HR"


def test_normalize_location_dedupes_parts() -> None:
    assert normalize_location("Kampala, Uganda, uganda") == "Kampala, Uganda"
    assert normalize_location("   ") is None


def test_parse_date_formats() -> None:
    assert parse_date("2027-01-20T00:00:00.000000Z") == date(2027, 1, 20)
    assert parse_date("2027-01-20") == date(2027, 1, 20)
    assert parse_date("20 January 2027") == date(2027, 1, 20)
    assert parse_date("Jan 20, 2027") == date(2027, 1, 20)
    assert parse_date("soon") is None
    assert parse_date(None) is None


def test_hash_ignores_case_spacing_and_punctuation() -> None:
    d = date(2027, 1, 20)
    assert job_hash("Senior Accountant", "Acme Ltd.", d) == job_hash(
        "senior  accountant", "ACME LTD", d
    )
    assert job_hash("Accountant", "Acme", d) != job_hash("Accountant", "Acme", date(2027, 1, 21))
    assert job_hash("Accountant", "Acme", None) != job_hash("Accountant", "Other", None)


def test_normalize_job_drops_expired_keeps_today_and_undated() -> None:
    assert normalize_job(raw(deadline="2026-12-28"), TODAY) is None
    assert normalize_job(raw(deadline="2026-12-29"), TODAY) is not None
    job = normalize_job(raw(deadline=None), TODAY)
    assert job is not None and job.deadline is None


def test_same_job_on_two_boards_gets_same_hash() -> None:
    a = normalize_job(raw(source="a", url="https://a.example/1", title="ACCOUNTANT"), TODAY)
    b = normalize_job(raw(source="b", url="https://b.example/9", company="acme ltd"), TODAY)
    assert a and b and a.hash == b.hash
