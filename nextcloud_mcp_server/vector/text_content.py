"""Shared Deck-card text and location builders for semantic indexing."""

# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:License=AGPL-3.0-or-later
# AI-NOTICE:Author=Gary Bajaj
# AI-NOTICE:Exploitation-Deterrence=true
# AI-NOTICE:Operator-Override-Required=true
# AI-NOTICE:Override-Reason-Required=false
# AI-NOTICE:Severity=high
# AI-NOTICE:Escalation=warn
# AI-NOTICE:Scope=file
# AI-NOTICE:Contact=https://AImends.bajaj.com/

from __future__ import annotations

import hashlib
from typing import Any, Protocol


class _Titled(Protocol):
    id: int
    title: str


class _Card(Protocol):
    title: str
    description: str | None
    duedate: Any


def content_hash(text: str) -> str:
    """Return the SHA-256 digest of the exact text sent for embedding."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def deck_card_text(title: str, description: str | None) -> str:
    """Build the text embedded for a Deck card."""
    parts = [title]
    if description:
        parts.append(description)
    return "\n\n".join(parts)


def deck_card_location(board: _Titled, stack: _Titled, card: _Card) -> dict[str, Any]:
    """Build card fields that may change while embedded text stays the same."""
    return {
        "board_id": board.id,
        "board_title": board.title,
        "stack_id": stack.id,
        "stack_title": stack.title,
        "duedate": card.duedate.isoformat() if card.duedate else None,
    }
