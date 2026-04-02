"""Tests for select_concept node logic."""

import json
import sqlite3
from datetime import datetime, timedelta

import pytest

from jha.db import create_tables, seed_concepts
from jha.nodes import make_nodes


def _setup_knowledge(conn, overrides: dict):
    """Insert user_knowledge rows with given overrides, defaults for the rest."""
    now = datetime.now().isoformat()
    concepts = conn.execute("SELECT id FROM concepts").fetchall()
    for (concept_id,) in concepts:
        row = overrides.get(concept_id, {})
        conn.execute(
            """INSERT OR REPLACE INTO user_knowledge
               (concept_id, confidence_score, interval_days, next_review_date, last_updated)
               VALUES (?, ?, ?, ?, ?)""",
            [
                concept_id,
                row.get("confidence_score", 0.3),
                row.get("interval_days", 1),
                row.get("next_review_date", now),
                now,
            ],
        )
    conn.commit()


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    create_tables(c)
    seed_concepts(c)
    yield c
    c.close()


def test_prereq_gate_blocks_dependent(conn):
    """transformer_attention should NOT be selected when embeddings confidence < 0.4."""
    _setup_knowledge(conn, {"embeddings": {"confidence_score": 0.3}})
    nodes = make_nodes(conn, None)
    state = {
        "current_concept": "",
        "difficulty_level": "beginner",
        "session_history": [],
        "session_id": "test",
        "concepts_covered": [],
        "last_score": 0.0,
        "quiz_question": "",
        "user_answer": "",
    }
    result = nodes["select_concept"](state)
    assert result["current_concept"] != "transformer_attention"


def test_prereq_gate_allows_no_prereq(conn):
    """Concepts with no prerequisites are always eligible."""
    _setup_knowledge(conn, {})
    nodes = make_nodes(conn, None)
    state = {
        "current_concept": "",
        "difficulty_level": "beginner",
        "session_history": [],
        "session_id": "test",
        "concepts_covered": [],
        "last_score": 0.0,
        "quiz_question": "",
        "user_answer": "",
    }
    result = nodes["select_concept"](state)
    # Should be one of the no-prereq concepts
    no_prereq = {"embeddings", "vector_databases", "llm_tool_use", "model_evaluation", "safety_alignment"}
    assert result["current_concept"] in no_prereq


def test_deadlock_escape_hatch(conn):
    """A concept with 3+ reviews (interval>=8) and confidence<0.4 should be eligible even if prereq not met."""
    # Set embeddings with low confidence and interval >= 8 (deadlock condition)
    # transformer_attention has prereq embeddings — normally blocked
    # But transformer_attention itself with interval>=8 and conf<0.4 should escape
    # Actually the escape hatch is for the concept's OWN prerequisites check
    # We need: transformer_attention with interval>=8 (reviewed 3+ times) but conf<0.4
    # and embeddings still < 0.4, so normally blocked
    _setup_knowledge(conn, {
        "embeddings": {"confidence_score": 0.3},
        "transformer_attention": {"confidence_score": 0.3, "interval_days": 8},
    })
    nodes = make_nodes(conn, None)
    state = {
        "current_concept": "",
        "difficulty_level": "beginner",
        "session_history": [],
        "session_id": "test",
        "concepts_covered": [],
        "last_score": 0.0,
        "quiz_question": "",
        "user_answer": "",
    }
    result = nodes["select_concept"](state)
    # transformer_attention should now be eligible due to deadlock escape
    # (it doesn't have to be selected, but it must be in the eligible pool)
    # We can verify by making it have the earliest review date
    past = (datetime.now() - timedelta(days=5)).isoformat()
    conn.execute(
        "UPDATE user_knowledge SET next_review_date=? WHERE concept_id='transformer_attention'",
        [past],
    )
    conn.commit()
    result = nodes["select_concept"](state)
    assert result["current_concept"] == "transformer_attention"


def test_sm2_ordering(conn):
    """Concept with earliest next_review_date should be selected first."""
    now = datetime.now()
    early = (now - timedelta(days=3)).isoformat()
    late = (now - timedelta(days=1)).isoformat()
    _setup_knowledge(conn, {
        "embeddings": {"confidence_score": 0.3, "next_review_date": late},
        "vector_databases": {"confidence_score": 0.3, "next_review_date": early},
    })
    nodes = make_nodes(conn, None)
    state = {
        "current_concept": "",
        "difficulty_level": "beginner",
        "session_history": [],
        "session_id": "test",
        "concepts_covered": [],
        "last_score": 0.0,
        "quiz_question": "",
        "user_answer": "",
    }
    result = nodes["select_concept"](state)
    assert result["current_concept"] == "vector_databases"


def test_tiebreaker_lowest_confidence(conn):
    """When dates tie, concept with lowest confidence_score wins."""
    now = datetime.now().isoformat()
    _setup_knowledge(conn, {
        "embeddings": {"confidence_score": 0.35, "next_review_date": now},
        "vector_databases": {"confidence_score": 0.2, "next_review_date": now},
    })
    nodes = make_nodes(conn, None)
    state = {
        "current_concept": "",
        "difficulty_level": "beginner",
        "session_history": [],
        "session_id": "test",
        "concepts_covered": [],
        "last_score": 0.0,
        "quiz_question": "",
        "user_answer": "",
    }
    result = nodes["select_concept"](state)
    assert result["current_concept"] == "vector_databases"


def test_no_due_concepts(conn):
    """When nothing is overdue, picks lowest confidence regardless of schedule."""
    future = (datetime.now() + timedelta(days=10)).isoformat()
    # Set ALL concepts to a future review date so nothing is overdue.
    # Among no-prereq concepts, vector_databases has the lowest confidence (0.2).
    all_concepts = [r[0] for r in conn.execute("SELECT id FROM concepts").fetchall()]
    overrides = {cid: {"next_review_date": future} for cid in all_concepts}
    overrides.update({
        "embeddings": {"confidence_score": 0.35, "next_review_date": future},
        "vector_databases": {"confidence_score": 0.2, "next_review_date": future},
        "llm_tool_use": {"confidence_score": 0.4, "next_review_date": future},
        "model_evaluation": {"confidence_score": 0.5, "next_review_date": future},
        "safety_alignment": {"confidence_score": 0.6, "next_review_date": future},
    })
    _setup_knowledge(conn, overrides)
    nodes = make_nodes(conn, None)
    state = {
        "current_concept": "",
        "difficulty_level": "beginner",
        "session_history": [],
        "session_id": "test",
        "concepts_covered": [],
        "last_score": 0.0,
        "quiz_question": "",
        "user_answer": "",
    }
    result = nodes["select_concept"](state)
    assert result["current_concept"] == "vector_databases"


def test_difficulty_level_beginner(conn):
    _setup_knowledge(conn, {"embeddings": {"confidence_score": 0.3}})
    nodes = make_nodes(conn, None)
    state = {
        "current_concept": "",
        "difficulty_level": "beginner",
        "session_history": [],
        "session_id": "test",
        "concepts_covered": [],
        "last_score": 0.0,
        "quiz_question": "",
        "user_answer": "",
    }
    # Force select embeddings by making it the only due concept
    past = (datetime.now() - timedelta(days=1)).isoformat()
    far_future = (datetime.now() + timedelta(days=100)).isoformat()
    for cid in ["vector_databases", "llm_tool_use", "model_evaluation", "safety_alignment"]:
        conn.execute("UPDATE user_knowledge SET next_review_date=? WHERE concept_id=?", [far_future, cid])
    conn.execute("UPDATE user_knowledge SET next_review_date=? WHERE concept_id='embeddings'", [past])
    conn.commit()

    result = nodes["select_concept"](state)
    assert result["current_concept"] == "embeddings"
    assert result["difficulty_level"] == "beginner"


def test_difficulty_level_intermediate(conn):
    _setup_knowledge(conn, {"embeddings": {"confidence_score": 0.55}})
    far_future = (datetime.now() + timedelta(days=100)).isoformat()
    past = (datetime.now() - timedelta(days=1)).isoformat()
    for cid in ["vector_databases", "llm_tool_use", "model_evaluation", "safety_alignment"]:
        conn.execute("UPDATE user_knowledge SET next_review_date=? WHERE concept_id=?", [far_future, cid])
    conn.execute("UPDATE user_knowledge SET next_review_date=?, confidence_score=0.55 WHERE concept_id='embeddings'", [past])
    conn.commit()

    nodes = make_nodes(conn, None)
    state = {
        "current_concept": "",
        "difficulty_level": "beginner",
        "session_history": [],
        "session_id": "test",
        "concepts_covered": [],
        "last_score": 0.0,
        "quiz_question": "",
        "user_answer": "",
    }
    result = nodes["select_concept"](state)
    assert result["current_concept"] == "embeddings"
    assert result["difficulty_level"] == "intermediate"


def test_difficulty_level_advanced(conn):
    _setup_knowledge(conn, {"embeddings": {"confidence_score": 0.85}})
    far_future = (datetime.now() + timedelta(days=100)).isoformat()
    past = (datetime.now() - timedelta(days=1)).isoformat()
    for cid in ["vector_databases", "llm_tool_use", "model_evaluation", "safety_alignment"]:
        conn.execute("UPDATE user_knowledge SET next_review_date=? WHERE concept_id=?", [far_future, cid])
    conn.execute("UPDATE user_knowledge SET next_review_date=?, confidence_score=0.85 WHERE concept_id='embeddings'", [past])
    conn.commit()

    nodes = make_nodes(conn, None)
    state = {
        "current_concept": "",
        "difficulty_level": "beginner",
        "session_history": [],
        "session_id": "test",
        "concepts_covered": [],
        "last_score": 0.0,
        "quiz_question": "",
        "user_answer": "",
    }
    result = nodes["select_concept"](state)
    assert result["current_concept"] == "embeddings"
    assert result["difficulty_level"] == "advanced"
