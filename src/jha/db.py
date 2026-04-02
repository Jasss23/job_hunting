"""Database schema creation, seeding, and calibration for app.db."""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from rich.console import Console

console = Console()

DB_DIR = Path.home() / ".job_hunting"

CONCEPTS = [
    ("embeddings",               "Embeddings",               "architecture", "[]"),
    ("transformer_attention",    "Transformer Attention",    "architecture", '["embeddings"]'),
    ("transformer_architecture", "Transformer Architecture", "architecture", '["transformer_attention"]'),
    ("fine_tuning",              "Fine-tuning",              "training",     '["transformer_architecture"]'),
    ("rlhf",                     "RLHF",                     "training",     '["transformer_architecture"]'),
    ("vector_databases",         "Vector Databases",         "systems",      "[]"),
    ("rag_pipelines",            "RAG Pipelines",            "systems",      '["vector_databases"]'),
    ("llm_tool_use",             "LLM Tool Use",             "systems",      "[]"),
    ("agent_design",             "Agent Design Patterns",    "systems",      '["llm_tool_use"]'),
    ("model_evaluation",         "Model Evaluation",         "safety",       "[]"),
    ("safety_alignment",         "Safety & Alignment",       "safety",       "[]"),
]

CATEGORY_RATING_MAP = {1: 0.2, 2: 0.5, 3: 0.8}


def get_app_db_path() -> Path:
    DB_DIR.mkdir(exist_ok=True)
    return DB_DIR / "app.db"


def get_checkpoints_db_path() -> Path:
    DB_DIR.mkdir(exist_ok=True)
    return DB_DIR / "checkpoints.db"


def create_tables(conn: sqlite3.Connection) -> None:
    """Create application tables if they don't exist."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS concepts (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            prerequisites TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS user_knowledge (
            concept_id TEXT PRIMARY KEY REFERENCES concepts(id),
            confidence_score REAL NOT NULL DEFAULT 0.3,
            interval_days INTEGER NOT NULL DEFAULT 1,
            next_review_date TEXT NOT NULL,
            last_updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            concepts_covered TEXT NOT NULL DEFAULT '[]',
            transcript TEXT NOT NULL DEFAULT '[]'
        );
    """)
    conn.commit()


def seed_concepts(conn: sqlite3.Connection) -> None:
    """Insert the 11 concept rows (INSERT OR IGNORE — idempotent)."""
    conn.executemany(
        "INSERT OR IGNORE INTO concepts (id, name, category, prerequisites) VALUES (?, ?, ?, ?)",
        CONCEPTS,
    )
    conn.commit()


def calibrate(conn: sqlite3.Connection) -> None:
    """Ask user to rate familiarity per category, insert user_knowledge rows."""
    categories = sorted({c[2] for c in CONCEPTS})
    category_scores: dict[str, float] = {}

    console.print("\n[bold cyan]Calibration[/bold cyan] — rate your familiarity in each category.")
    console.print("1 = Beginner, 2 = Intermediate, 3 = Advanced\n")

    for category in categories:
        while True:
            raw = console.input(
                f"Rate your familiarity with [bold]{category}[/bold] [1=Beginner / 2=Intermediate / 3=Advanced]: "
            ).strip()
            if raw in ("1", "2", "3"):
                category_scores[category] = CATEGORY_RATING_MAP[int(raw)]
                break
            console.print("[red]Please enter 1, 2, or 3.[/red]")

    now = datetime.now().isoformat()
    for concept_id, _name, category, _prereqs in CONCEPTS:
        score = category_scores[category]
        conn.execute(
            """INSERT OR IGNORE INTO user_knowledge
               (concept_id, confidence_score, interval_days, next_review_date, last_updated)
               VALUES (?, ?, ?, ?, ?)""",
            [concept_id, score, 1, now, now],
        )
    conn.commit()
    console.print("\n[green]Calibration complete![/green] Starting scores recorded.\n")


def init_db(conn: sqlite3.Connection, run_calibration: bool = True) -> None:
    """Full DB initialisation: create tables + seed + calibrate."""
    create_tables(conn)
    seed_concepts(conn)
    if run_calibration:
        calibrate(conn)


def has_user_knowledge(conn: sqlite3.Connection) -> bool:
    """Return True if any user_knowledge rows exist."""
    row = conn.execute("SELECT COUNT(*) FROM user_knowledge").fetchone()
    return row[0] > 0
