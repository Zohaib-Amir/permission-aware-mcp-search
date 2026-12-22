"""Sample corpus, user directory, access check and keyword ranking.

Both servers (the real one and the naive one) use this module, so the only
difference between them is where identity comes from and when the access
filter runs.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    url: str
    text: str
    allowed: tuple[str, ...]  # "group:<name>" or "user:<email>"


def load_documents(path: Path = DATA_DIR / "documents.json") -> list[Document]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [
        Document(
            id=d["id"],
            title=d["title"],
            url=d["url"],
            text=d["text"],
            allowed=tuple(d["allowed"]),
        )
        for d in raw["documents"]
    ]


def load_directory(path: Path = DATA_DIR / "directory.json") -> dict[str, list[str]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {email.lower(): groups for email, groups in raw["users"].items()}


DOCUMENTS = load_documents()
DOCUMENTS_BY_ID = {d.id: d for d in DOCUMENTS}
DIRECTORY = load_directory()


def principals(email: str) -> set[str]:
    """Everything an access list entry can match for this user."""
    email = email.lower()
    groups = DIRECTORY.get(email, [])  # not in the directory: no groups
    return {f"user:{email}"} | {f"group:{g}" for g in groups}


def can_read(email: str, doc: Document) -> bool:
    return not principals(email).isdisjoint(doc.allowed)


def _terms(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def rank(query: str, docs: list[Document]) -> list[Document]:
    """Order docs by how often the query terms appear. Drops docs with no match.

    Deliberately simple: this project is about where access is enforced,
    not about retrieval quality.
    """
    wanted = set(_terms(query))
    scored = []
    for doc in docs:
        score = sum(1 for t in _terms(doc.title + " " + doc.text) if t in wanted)
        if score > 0:
            scored.append((-score, doc.id, doc))
    return [doc for _, _, doc in sorted(scored)]


def as_result(doc: Document) -> dict[str, Any]:
    """A search hit with North citation metadata.

    Same shape as examples/server_with_citations.py in north-mcp-python-sdk:
    title and url at the top level, plus _north_metadata with renderer
    "document".
    """
    return {
        "id": doc.id,
        "title": doc.title,
        "url": doc.url,
        "text": doc.text,
        "_north_metadata": {
            "renderer": "document",
            "content": doc.text,
            "title": doc.title,
            "url": doc.url,
        },
    }
