"""Shared pytest fixtures: in-memory DB, mock Anthropic client."""

import json
import sqlite3
from datetime import datetime
from typing import Any
from unittest.mock import MagicMock

import pytest

from jha.db import create_tables, seed_concepts


@pytest.fixture
def db():
    """In-memory SQLite DB with tables created and concepts seeded."""
    conn = sqlite3.connect(":memory:")
    create_tables(conn)
    seed_concepts(conn)
    yield conn
    conn.close()


@pytest.fixture
def db_with_knowledge(db):
    """In-memory DB with user_knowledge rows seeded (confidence=0.3 for all)."""
    now = datetime.now().isoformat()
    for row in db.execute("SELECT id FROM concepts").fetchall():
        concept_id = row[0]
        db.execute(
            """INSERT OR IGNORE INTO user_knowledge
               (concept_id, confidence_score, interval_days, next_review_date, last_updated)
               VALUES (?, ?, ?, ?, ?)""",
            [concept_id, 0.3, 1, now, now],
        )
    db.commit()
    return db


def make_mock_anthropic(response_text: str = '{"score": 0.8, "correct_elements": ["good point"], "missing_elements": [], "feedback": "Well done."}') -> MagicMock:
    """Create a mock Anthropic client that returns a configured response."""
    mock_client = MagicMock()

    # Mock non-streaming response
    mock_message = MagicMock()
    mock_content = MagicMock()
    mock_content.text = response_text
    mock_message.content = [mock_content]
    mock_client.messages.create.return_value = mock_message

    # Mock streaming response (context manager)
    mock_stream = MagicMock()
    mock_stream.__enter__ = MagicMock(return_value=iter([]))
    mock_stream.__exit__ = MagicMock(return_value=False)
    mock_client.messages.stream.return_value = mock_stream

    return mock_client


@pytest.fixture
def mock_anthropic():
    """Default mock Anthropic client fixture."""
    return make_mock_anthropic()
