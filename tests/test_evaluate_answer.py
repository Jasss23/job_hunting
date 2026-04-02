"""Tests for evaluate_answer node: structured output parsing and fallback."""

import json
import sqlite3
from unittest.mock import MagicMock

import pytest

from jha.db import create_tables, seed_concepts
from jha.nodes import make_nodes


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    create_tables(c)
    seed_concepts(c)
    yield c
    c.close()


def _make_client(response_text: str) -> MagicMock:
    mock_client = MagicMock()
    mock_msg = MagicMock()
    mock_content = MagicMock()
    mock_content.text = response_text
    mock_msg.content = [mock_content]
    mock_client.messages.create.return_value = mock_msg
    return mock_client


def _base_state():
    return {
        "current_concept": "embeddings",
        "difficulty_level": "beginner",
        "session_history": [],
        "session_id": "test",
        "concepts_covered": [],
        "last_score": 0.0,
        "quiz_question": "What is an embedding?",
        "user_answer": "A dense vector representation of data.",
    }


def test_valid_eval_result_parsed(conn):
    """Mock returns valid JSON → EvalResult with correct fields."""
    valid_json = json.dumps({
        "score": 0.85,
        "correct_elements": ["dense vector", "representation"],
        "missing_elements": ["dimensionality reduction"],
        "feedback": "Good explanation of the core concept.",
    })
    client = _make_client(valid_json)
    nodes = make_nodes(conn, client)
    result = nodes["evaluate_answer"](_base_state())
    assert abs(result["last_score"] - 0.85) < 1e-9


def test_malformed_response_fallback(conn):
    """Mock raises exception → fallback EvalResult(score=0.5)."""
    client = MagicMock()
    client.messages.create.side_effect = Exception("API error")
    nodes = make_nodes(conn, client)
    result = nodes["evaluate_answer"](_base_state())
    assert result["last_score"] == 0.5


def test_refused_response_fallback(conn):
    """Mock returns non-JSON string → fallback EvalResult."""
    client = _make_client("I cannot evaluate this answer.")
    nodes = make_nodes(conn, client)
    result = nodes["evaluate_answer"](_base_state())
    assert result["last_score"] == 0.5


def test_api_error_mid_session(conn):
    """anthropic.APIError → fallback EvalResult, no crash."""
    import anthropic as anthropic_module

    client = MagicMock()
    # Simulate an APIError
    client.messages.create.side_effect = anthropic_module.APIError(
        message="Rate limit", request=MagicMock(), body=None
    )
    nodes = make_nodes(conn, client)
    result = nodes["evaluate_answer"](_base_state())
    assert result["last_score"] == 0.5
