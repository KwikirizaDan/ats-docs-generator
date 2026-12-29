"""robots.txt rules with `*` and `$` wildcards and longest-match precedence.

The standard library's `urllib.robotparser` only does prefix matching, so it would
miss rules like `Disallow: /*q=*` that job boards use to block search pages.
"""

import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass(frozen=True)
class _Rule:
    allow: bool
    pattern: str
    regex: re.Pattern[str]


def _compile(pattern: str) -> re.Pattern[str]:
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    regex = "".join(".*" if ch == "*" else re.escape(ch) for ch in body)
    return re.compile(regex + ("$" if anchored else ""))


@dataclass
class RobotsRules:
    rules: list[_Rule] = field(default_factory=list)

    @classmethod
    def parse(cls, text: str, user_agent: str) -> "RobotsRules":
        """Keep the group for our agent name if present, otherwise the `*` group."""
        agent = user_agent.split("/")[0].strip().lower()
        groups: dict[str, list[_Rule]] = {}
        current: list[str] = []
        in_rules = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (part.strip() for part in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if in_rules:
                    current, in_rules = [], False
                current.append(value.lower())
                for name in current:
                    groups.setdefault(name, [])
            elif key in ("allow", "disallow") and current:
                in_rules = True
                if not value:
                    continue  # an empty Disallow allows everything
                if not value.startswith(("/", "*")):
                    value = "/" + value
                rule = _Rule(key == "allow", value, _compile(value))
                for name in current:
                    groups[name].append(rule)
        return cls(groups.get(agent) or groups.get("*", []))

    def can_fetch(self, url: str) -> bool:
        parts = urlsplit(url)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        best: _Rule | None = None
        for rule in self.rules:
            if not rule.regex.match(path):
                continue
            if (
                best is None
                or len(rule.pattern) > len(best.pattern)
                or (len(rule.pattern) == len(best.pattern) and rule.allow)
            ):
                best = rule
        return best is None or best.allow
