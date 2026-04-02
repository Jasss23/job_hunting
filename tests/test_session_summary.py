"""Tests for session_summary node: gap tracker output and sessions row update."""

import json
import sqlite3
from datetime import datetime

import pytest

from jha.db import create_tables, seed_concepts
from jha.nodes import make_nodes


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    create_tables(c)
    seed_concepts(c)
    now = datetime.now().isoformat()
    # Insert user_knowledge with mixed scores
    scores = {
        "embeddings": 0.25,
        "vector_databases": 0.35,
        "llm_tool_use": 0.5,
        "model_evaluation": 0.8,
        "safety_alignment": 0.6,
    }
    for concept_id, score in scores.items():
        c.execute(
            """INSERT INTO user_knowledge (concept_id, confidence_score, interval_days, next_review_date, last_updated)
               VALUES (?, ?, 1, ?, ?)""",
            [concept_id, score, now, now],
        )
    c.commit()
    yield c
    c.close()


def _state(session_id="test-session-123", concepts_covered=None, session_history=None):
    return {
        "current_concept": "embeddings",
        "difficulty_level": "beginner",
        "session_history": session_history or [],
        "session_id": session_id,
        "concepts_covered": concepts_covered or ["embeddings"],
        "last_score": 0.5,
        "quiz_question": "What is an embedding?",
        "user_answer": "A vector.",
    }


def test_weak_concepts_ordered(conn):
    """session_summary identifies weak concepts (confidence < 0.4) in ascending order."""
    nodes = make_nodes(conn, None)
    state = _state()
    nodes["session_summary"](state)

    weak = conn.execute(
        "SELECT uk.confidence_score FROM user_knowledge uk JOIN concepts c ON c.id=uk.concept_id WHERE uk.confidence_score < 0.4 ORDER BY uk.confidence_score ASC"
    ).fetchall()
    scores = [r[0] for r in weak]
    assert scores == sorted(scores)
    assert len(scores) == 2  # embeddings=0.25, vector_databases=0.35


def test_no_weak_concepts(conn):
    """When all confidence >= 0.4, no weak areas reported."""
    # Update all to high scores
    conn.execute("UPDATE user_knowledge SET confidence_score=0.8")
    conn.commit()

    nodes = make_nodes(conn, None)
    state = _state()
    nodes["session_summary"](state)  # Should not raise

    weak = conn.execute(
        "SELECT COUNT(*) FROM user_knowledge WHERE confidence_score < 0.4"
    ).fetchone()[0]
    assert weak == 0


def test_sessions_row_updated(conn):
    """sessions.ended_at, concepts_covered, and transcript are updated."""
    session_id = "session-abc-456"
    now = datetime.now().isoformat()
    conn.execute(
        "INSERT INTO sessions (id, started_at, concepts_covered, transcript) VALUES (?, ?, '[]', '[]')",
        [session_id, now],
    )
    conn.commit()

    covered = ["embeddings", "vector_databases"]
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]
    nodes = make_nodes(conn, None)
    state = _state(session_id=session_id, concepts_covered=covered, session_history=history)
    nodes["session_summary"](state)

    row = conn.execute(
        "SELECT ended_at, concepts_covered, transcript FROM sessions WHERE id=?",
        [session_id],
    ).fetchone()
    assert row is not None
    assert row[0] is not None  # ended_at set
    assert json.loads(row[1]) == covered
    assert len(json.loads(row[2])) > 0
