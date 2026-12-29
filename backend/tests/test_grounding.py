from app.schemas.profile import Experience
from app.services.cv_text import extract_cv_text
from app.services.grounding import Evidence, unsupported_claims
from tests.cv_factory import good_profile, make_docx

CV = extract_cv_text("cv.docx", make_docx())


def test_faithful_profile_has_no_warnings() -> None:
    assert unsupported_claims(good_profile(), Evidence(CV)) == []


def test_flags_invented_facts() -> None:
    invented = good_profile(
        skills=["Python", "Kubernetes"],
        phone="+256 700 999999",
        experience=[
            Experience(
                title="Lead Architect",
                organisation="Google",
                location=None,
                start="2015",
                end="2018",
                highlights=[],
            )
        ],
    )
    assert unsupported_claims(invented, Evidence(CV)) == [
        'Phone "+256 700 999999"',
        'Skill "Kubernetes"',
        'Job title "Lead Architect"',
        'Employer "Google"',
        'Year 2015 at "Google"',
    ]


def test_phone_formats_match() -> None:
    evidence = Evidence("Call 0772 123456")
    assert evidence.has_phone("+256 772 123 456")
    assert evidence.has_phone("256772123456")
    assert not evidence.has_phone("0772 999999")


def test_wording_differences_are_tolerated() -> None:
    evidence = Evidence("Worked at ACME Systems Limited, Kampala (Uganda)")
    assert evidence.has_phrase("Acme Systems Ltd")
    assert not evidence.has_phrase("Acme Bank")


def test_user_corrections_count_as_evidence() -> None:
    profile = good_profile(skills=["Python", "Kubernetes"])
    assert unsupported_claims(profile, Evidence(CV, "Add Kubernetes to my skills")) == []
