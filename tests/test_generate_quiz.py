"""Tests for generate_quiz node: question type selection and state storage."""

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


def _make_client(question_text: str = "What is an embedding?") -> MagicMock:
    client = MagicMock()
    msg = MagicMock()
    content = MagicMock()
    content.text = question_text
    msg.content = [content]
    client.messages.create.return_value = msg
    return client


def _state(difficulty: str):
    return {
        "current_concept": "embeddings",
        "difficulty_level": difficulty,
        "session_history": [],
        "session_id": "test",
        "concepts_covered": [],
        "last_score": 0.0,
        "quiz_question": "",
        "user_answer": "",
    }


def test_beginner_always_conceptual(conn):
    """difficulty=beginner → question_type='conceptual/definition' passed to prompt."""
    client = _make_client("Define what an embedding is.")
    nodes = make_nodes(conn, client)
    result = nodes["generate_quiz"](_state("beginner"))

    # Verify the prompt contained the right question type
    call_args = client.messages.create.call_args
    system_prompt = call_args.kwargs.get("system", "") or ""
    assert "conceptual" in system_prompt.lower()
    assert result["quiz_question"] == "Define what an embedding is."


def test_intermediate_valid_types(conn):
    """difficulty=intermediate → fill-in or how-to-implement in prompt."""
    client = _make_client("Fill in the blank: embeddings are ___.")
    nodes = make_nodes(conn, client)
    result = nodes["generate_quiz"](_state("intermediate"))

    call_args = client.messages.create.call_args
    system_prompt = call_args.kwargs.get("system", "") or ""
    valid_types = {"fill-in-the-blank code", "how would you implement x"}
    assert any(t in system_prompt.lower() for t in valid_types)


def test_advanced_valid_types(conn):
    """difficulty=advanced → tradeoff or debug snippet in prompt."""
    client = _make_client("Compare trade-offs between different embedding approaches.")
    nodes = make_nodes(conn, client)
    result = nodes["generate_quiz"](_state("advanced"))

    call_args = client.messages.create.call_args
    system_prompt = call_args.kwargs.get("system", "") or ""
    valid_types = {"tradeoff analysis", "debug this broken snippet"}
    assert any(t in system_prompt.lower() for t in valid_types)


def test_quiz_question_in_state(conn):
    """quiz_question is stored in the returned state dict after generate_quiz."""
    expected_question = "Explain the concept of embeddings."
    client = _make_client(expected_question)
    nodes = make_nodes(conn, client)
    result = nodes["generate_quiz"](_state("beginner"))
    assert result["quiz_question"] == expected_question
