from app.crawler.robots import RobotsRules

# Trimmed from brightermonday.co.ug/robots.txt
BM_ROBOTS = """
User-agent: *
Allow: *

Disallow: /api/
Disallow: /job/
Disallow: /*q=*
Disallow: /*page=*
Allow: *page=2$
Allow: *page=2&
Allow: *page=10$
"""

UA = "JobAgentUG/0.1 (+https://example.org)"
BASE = "https://www.brightermonday.co.ug"


def test_brightermonday_rules() -> None:
    rules = RobotsRules.parse(BM_ROBOTS, UA)
    assert rules.can_fetch(f"{BASE}/jobs")
    assert rules.can_fetch(f"{BASE}/listings/branch-accountant-abc123")
    assert rules.can_fetch(f"{BASE}/jobs?page=2")
    assert rules.can_fetch(f"{BASE}/jobs?page=10")
    assert not rules.can_fetch(f"{BASE}/jobs?page=11")
    assert not rules.can_fetch(f"{BASE}/jobs?q=accountant")
    assert not rules.can_fetch(f"{BASE}/api/jobs")
    assert not rules.can_fetch(f"{BASE}/job/123")
    # /jobs is not under the /job/ disallow
    assert rules.can_fetch(f"{BASE}/jobs/kampala")


def test_specific_agent_group_wins() -> None:
    text = "User-agent: *\nDisallow: /\n\nUser-agent: JobAgentUG\nDisallow: /private\n"
    rules = RobotsRules.parse(text, UA)
    assert rules.can_fetch("https://x.org/jobs")
    assert not rules.can_fetch("https://x.org/private/1")


def test_empty_and_missing() -> None:
    assert RobotsRules.parse("", UA).can_fetch("https://x.org/anything")
    assert RobotsRules.parse("User-agent: *\nDisallow:\n", UA).can_fetch("https://x.org/a")
    assert not RobotsRules.parse("User-agent: *\nDisallow: /\n", UA).can_fetch("https://x.org/")
