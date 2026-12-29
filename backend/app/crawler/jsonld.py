"""Extract schema.org JobPosting data from JSON-LD, resolving `@id` references."""

import json
from typing import Any

from bs4 import BeautifulSoup

Node = dict[str, Any]


def _nodes(html: str) -> list[Node]:
    soup = BeautifulSoup(html, "lxml")
    nodes: list[Node] = []
    for tag in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(tag.get_text())
        except json.JSONDecodeError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict):
                graph = item.get("@graph")
                nodes.extend(n for n in graph if isinstance(n, dict)) if isinstance(
                    graph, list
                ) else nodes.append(item)
    return nodes


def _is_type(node: Node, name: str) -> bool:
    kind = node.get("@type")
    return kind == name or (isinstance(kind, list) and name in kind)


def _resolve(value: Any, index: dict[str, Node], depth: int = 0) -> Any:
    """Replace `{"@id": ...}` stubs with the full node, a few levels deep."""
    if depth > 4:
        return value
    if isinstance(value, dict):
        ref = value.get("@id")
        if isinstance(ref, str) and len(value) <= 2 and ref in index:
            value = {**index[ref], **value}
        return {k: _resolve(v, index, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve(v, index, depth + 1) for v in value]
    return value


def extract_job_posting(html: str) -> Node | None:
    nodes = _nodes(html)
    index = {n["@id"]: n for n in nodes if isinstance(n.get("@id"), str)}
    for node in nodes:
        if _is_type(node, "JobPosting"):
            resolved: Node = _resolve(node, index)
            return resolved
    return None


def _text(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def posting_company(posting: Node) -> str | None:
    org = posting.get("hiringOrganization")
    if isinstance(org, dict):
        return _text(org.get("name")) or _text(org.get("legalName"))
    return _text(org)


def posting_location(posting: Node) -> str | None:
    places = posting.get("jobLocation")
    places = places if isinstance(places, list) else [places]
    found: list[str] = []
    for place in places:
        if not isinstance(place, dict):
            continue
        address = place.get("address")
        if isinstance(address, dict):
            for key in ("addressLocality", "addressRegion"):
                text = _text(address.get(key))
                if text and text not in found:
                    found.append(text)
        elif text := _text(address):
            found.append(text)
    if posting.get("jobLocationType") == "TELECOMMUTE":
        found.append("Remote")
    return ", ".join(found) or None
