"""Tests for update_and_persist node: EMA scoring and SM-2 persistence."""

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
    c.execute(
        """INSERT INTO user_knowledge (concept_id, confidence_score, interval_days, next_review_date, last_updated)
           VALUES ('embeddings', 0.5, 2, ?, ?)""",
        [now, now],
    )
    c.commit()
    yield c
    c.close()


def _base_state(concept_id="embeddings", last_score=0.8, concepts_covered=None):
    return {
        "current_concept": concept_id,
        "difficulty_level": "intermediate",
        "session_history": [],
        "session_id": "test-session",
        "concepts_covered": concepts_covered or [],
        "last_score": last_score,
        "quiz_question": "What is an embedding?",
        "user_answer": "A vector representation.",
    }


def test_ema_calculation(conn):
    """new = 0.7 * old + 0.3 * score."""
    nodes = make_nodes(conn, None)
    state = _base_state(last_score=0.8)
    nodes["update_and_persist"](state)
    row = conn.execute(
        "SELECT confidence_score FROM user_knowledge WHERE concept_id='embeddings'"
    ).fetchone()
    expected = 0.7 * 0.5 + 0.3 * 0.8
    assert abs(row[0] - expected) < 1e-9


def test_correct_answer_doubles_interval(conn):
    """score=0.8 (>= 0.7): interval_days 2 → 4."""
    nodes = make_nodes(conn, None)
    state = _base_state(last_score=0.8)
    nodes["update_and_persist"](state)
    row = conn.execute(
        "SELECT interval_days FROM user_knowledge WHERE concept_id='embeddings'"
    ).fetchone()
    assert row[0] == 4


def test_wrong_answer_resets_interval(conn):
    """score=0.5 (< 0.7): interval_days → 1."""
    nodes = make_nodes(conn, None)
    state = _base_state(last_score=0.5)
    nodes["update_and_persist"](state)
    row = conn.execute(
        "SELECT interval_days FROM user_knowledge WHERE concept_id='embeddings'"
    ).fetchone()
    assert row[0] == 1


def test_sql_flush(conn):
    """user_knowledge row is updated in the DB after node runs."""
    nodes = make_nodes(conn, None)
    old_row = conn.execute(
        "SELECT confidence_score, last_updated FROM user_knowledge WHERE concept_id='embeddings'"
    ).fetchone()
    state = _base_state(last_score=0.9)
    nodes["update_and_persist"](state)
    new_row = conn.execute(
        "SELECT confidence_score, last_updated FROM user_knowledge WHERE concept_id='embeddings'"
    ).fetchone()
    assert new_row[0] != old_row[0]


def test_concepts_covered_appended(conn):
    """current_concept is added to state.concepts_covered."""
    nodes = make_nodes(conn, None)
    state = _base_state(last_score=0.8, concepts_covered=[])
    result = nodes["update_and_persist"](state)
    assert "embeddings" in result["concepts_covered"]


def test_score_boundary_exact_07(conn):
    """score exactly 0.7 counts as correct (doubles interval)."""
    nodes = make_nodes(conn, None)
    state = _base_state(last_score=0.7)
    nodes["update_and_persist"](state)
    row = conn.execute(
        "SELECT interval_days FROM user_knowledge WHERE concept_id='embeddings'"
    ).fetchone()
    assert row[0] == 4  # 2 * 2 = 4
