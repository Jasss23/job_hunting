"""Tests for database init, seeding, and calibration."""

import sqlite3
from datetime import datetime
from unittest.mock import patch

import pytest

from jha.db import CONCEPTS, calibrate, create_tables, seed_concepts


def test_init_creates_tables():
    conn = sqlite3.connect(":memory:")
    create_tables(conn)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert "concepts" in tables
    assert "user_knowledge" in tables
    assert "sessions" in tables
    conn.close()


def test_init_seeds_11_concepts(db):
    count = db.execute("SELECT COUNT(*) FROM concepts").fetchone()[0]
    assert count == 11


def test_init_idempotent():
    conn = sqlite3.connect(":memory:")
    create_tables(conn)
    seed_concepts(conn)
    seed_concepts(conn)  # run twice
    count = conn.execute("SELECT COUNT(*) FROM concepts").fetchone()[0]
    assert count == 11
    conn.close()


def test_calibration_beginner():
    conn = sqlite3.connect(":memory:")
    create_tables(conn)
    seed_concepts(conn)

    with patch("jha.db.console") as mock_console:
        mock_console.input.return_value = "1"
        calibrate(conn)

    rows = conn.execute("SELECT concept_id, confidence_score FROM user_knowledge").fetchall()
    assert len(rows) == 11
    for _, score in rows:
        assert score == 0.2
    conn.close()


def test_calibration_intermediate():
    conn = sqlite3.connect(":memory:")
    create_tables(conn)
    seed_concepts(conn)

    with patch("jha.db.console") as mock_console:
        mock_console.input.return_value = "2"
        calibrate(conn)

    rows = conn.execute("SELECT confidence_score FROM user_knowledge").fetchall()
    for (score,) in rows:
        assert score == 0.5
    conn.close()


def test_calibration_advanced():
    conn = sqlite3.connect(":memory:")
    create_tables(conn)
    seed_concepts(conn)

    with patch("jha.db.console") as mock_console:
        mock_console.input.return_value = "3"
        calibrate(conn)

    rows = conn.execute("SELECT confidence_score FROM user_knowledge").fetchall()
    for (score,) in rows:
        assert score == 0.8
    conn.close()


def test_calibration_sets_next_review_date():
    conn = sqlite3.connect(":memory:")
    create_tables(conn)
    seed_concepts(conn)

    with patch("jha.db.console") as mock_console:
        mock_console.input.return_value = "2"
        calibrate(conn)

    rows = conn.execute("SELECT next_review_date FROM user_knowledge").fetchall()
    assert len(rows) == 11
    for (next_review,) in rows:
        assert next_review is not None
        assert len(next_review) > 0
    conn.close()
