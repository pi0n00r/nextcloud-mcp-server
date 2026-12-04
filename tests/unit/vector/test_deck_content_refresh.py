"""Regression tests for Deck moves that change list timestamps, not card text."""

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

from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import pytest
from nextcloud_client import NextcloudClient

from nextcloud_mcp_server.vector import payload_keys
from nextcloud_mcp_server.vector import placeholder as placeholder_module
from nextcloud_mcp_server.vector import scanner as scanner_module
from nextcloud_mcp_server.vector.placeholder import refresh_unchanged_deck_card
from nextcloud_mcp_server.vector.queue.ports import TaskProducer
from nextcloud_mcp_server.vector.text_content import content_hash, deck_card_text


def _point(chunk_index: int, total: int, text_hash: str) -> SimpleNamespace:
    return SimpleNamespace(
        payload={
            payload_keys.CONTENT_HASH: text_hash,
            payload_keys.EMBEDDING_IDENTITY: "embed-v1",
            "chunk_index": chunk_index,
            "total_chunks": total,
        }
    )


@pytest.mark.unit
async def test_complete_unchanged_card_refreshes_location(monkeypatch):
    text_hash = content_hash(deck_card_text("Card", "Body"))
    client = AsyncMock()
    client.scroll.return_value = (
        [_point(0, 2, text_hash), _point(1, 2, text_hash)],
        None,
    )
    settings = SimpleNamespace(
        get_collection_name=lambda: "nextcloud_content",
        get_embedding_identity=lambda: "embed-v1",
    )

    async def get_client():
        return client

    monkeypatch.setattr(placeholder_module, "get_qdrant_client", get_client)
    monkeypatch.setattr(placeholder_module, "get_settings", lambda: settings)

    refreshed = await refresh_unchanged_deck_card(
        doc_id="7",
        user_id="alice",
        modified_at=200,
        text_hash=text_hash,
        location={"board_id": 3, "stack_id": 9, "stack_title": "Done"},
    )

    assert refreshed is True
    client.set_payload.assert_awaited_once()
    assert client.set_payload.await_args.kwargs["payload"] == {
        "board_id": 3,
        "stack_id": 9,
        "stack_title": "Done",
        "modified_at": 200,
    }


@pytest.mark.unit
async def test_mixed_or_incomplete_chunks_fall_back_to_embedding(monkeypatch):
    expected = content_hash("Card\n\nBody")
    client = AsyncMock()
    client.scroll.return_value = (
        [_point(0, 2, expected), _point(1, 2, "different")],
        None,
    )
    settings = SimpleNamespace(
        get_collection_name=lambda: "nextcloud_content",
        get_embedding_identity=lambda: "embed-v1",
    )

    async def get_client():
        return client

    monkeypatch.setattr(placeholder_module, "get_qdrant_client", get_client)
    monkeypatch.setattr(placeholder_module, "get_settings", lambda: settings)

    refreshed = await refresh_unchanged_deck_card(
        doc_id="7",
        user_id="alice",
        modified_at=200,
        text_hash=expected,
        location={"board_id": 3, "stack_id": 9},
    )

    assert refreshed is False
    client.set_payload.assert_not_awaited()


@pytest.mark.unit
async def test_scanner_does_not_queue_move_when_text_is_unchanged(monkeypatch):
    card = SimpleNamespace(
        id=7,
        title="Card",
        description="Body",
        duedate=None,
        archived=False,
        lastModified=200,
    )
    stack = SimpleNamespace(id=9, title="Done", cards=[card])
    board = SimpleNamespace(
        id=3,
        title="Work",
        archived=False,
        deletedAt=0,
    )
    deck = SimpleNamespace(
        get_boards=AsyncMock(return_value=[board]),
        get_stacks=AsyncMock(return_value=[stack]),
    )
    nc_client = SimpleNamespace(deck=deck)
    stream = SimpleNamespace(send=AsyncMock())
    refresh = AsyncMock(return_value=True)

    async def get_qdrant_client():
        return SimpleNamespace()

    async def scroll_doc_ids(*args, **kwargs):
        return {"7"}

    monkeypatch.setattr(scanner_module, "get_qdrant_client", get_qdrant_client)
    monkeypatch.setattr(scanner_module, "_scroll_doc_ids", scroll_doc_ids)
    monkeypatch.setattr(
        scanner_module,
        "query_document_metadata",
        AsyncMock(return_value={"modified_at": 100, "is_placeholder": False}),
    )
    monkeypatch.setattr(scanner_module, "refresh_unchanged_deck_card", refresh)
    monkeypatch.setattr(
        scanner_module,
        "get_settings",
        lambda: SimpleNamespace(
            get_collection_name=lambda: "nextcloud_content",
            vector_sync_scan_interval=60,
        ),
    )

    queued = await scanner_module.scan_deck_cards(
        "alice",
        cast(TaskProducer, stream),
        cast(NextcloudClient, nc_client),
        False,
        1,
    )

    assert queued == 0
    stream.send.assert_not_awaited()
    refresh.assert_awaited_once()
    assert refresh.await_args is not None
    assert refresh.await_args.kwargs["text_hash"] == content_hash("Card\n\nBody")
    assert refresh.await_args.kwargs["location"] == {
        "board_id": 3,
        "board_title": "Work",
        "stack_id": 9,
        "stack_title": "Done",
        "duedate": None,
    }
