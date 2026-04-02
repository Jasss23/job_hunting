"""AI evaluation service for the web coach.

All functions accept a sqlite3.Connection and an Anthropic client,
making them testable with mocks. Each function is self-contained and
safe to call from a synchronous FastAPI handler (thread-pool friendly).
"""

import json
import os
import random
import sqlite3
import uuid
from datetime import datetime
from typing import Any

import anthropic

from .web_models import (
    OA_EVAL_FALLBACK,
    SCENARIO_EVAL_FALLBACK,
    OAEvaluation,
    ScenarioEvaluation,
)


def _model() -> str:
    return os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6")


def _parse_json_response(raw: str) -> dict:
    """Strip markdown fences and parse JSON."""
    text = raw.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        end = len(lines)
        for i in range(len(lines) - 1, 0, -1):
            if lines[i].strip() == "```":
                end = i
                break
        text = "\n".join(lines[1:end])
    return json.loads(text)


# ---------------------------------------------------------------------------
# Session lifecycle
# ---------------------------------------------------------------------------


def pick_oa_question(conn: sqlite3.Connection) -> dict | None:
    """Pick an OA question, weighting toward categories the user hasn't seen recently."""
    rows = conn.execute("SELECT * FROM oa_questions").fetchall()
    if not rows:
        return None

    recent_ids = {
        r[0]
        for r in conn.execute(
            "SELECT oa_question_id FROM web_sessions ORDER BY started_at DESC LIMIT 5"
        ).fetchall()
        if r[0]
    }

    unseen = [dict(r) for r in rows if r["id"] not in recent_ids]
    pool = unseen if unseen else [dict(r) for r in rows]
    return random.choice(pool)


def pick_scenario(conn: sqlite3.Connection) -> dict | None:
    """Pick a scenario, avoiding recently used ones."""
    rows = conn.execute("SELECT * FROM scenarios").fetchall()
    if not rows:
        return None

    recent_ids = {
        r[0]
        for r in conn.execute(
            "SELECT scenario_id FROM web_sessions ORDER BY started_at DESC LIMIT 5"
        ).fetchall()
        if r[0]
    }

    unseen = [dict(r) for r in rows if r["id"] not in recent_ids]
    pool = unseen if unseen else [dict(r) for r in rows]
    return random.choice(pool)


def start_session(conn: sqlite3.Connection) -> str:
    """Create a new web session, pick OA question + scenario, return session id."""
    oa = pick_oa_question(conn)
    scenario = pick_scenario(conn)

    session_id = str(uuid.uuid4())
    now = datetime.now().isoformat()

    conn.execute(
        "INSERT INTO web_sessions (id, started_at, oa_question_id, scenario_id, status) "
        "VALUES (?, ?, ?, ?, 'started')",
        [session_id, now, oa["id"] if oa else None, scenario["id"] if scenario else None],
    )
    conn.commit()
    return session_id


def get_active_session(conn: sqlite3.Connection) -> dict | None:
    """Return the most recent non-completed session, or None."""
    row = conn.execute(
        "SELECT * FROM web_sessions WHERE status != 'completed' ORDER BY started_at DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row else None


def get_session(conn: sqlite3.Connection, session_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM web_sessions WHERE id = ?", [session_id]).fetchone()
    return dict(row) if row else None


def get_latest_completed_session(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute(
        "SELECT * FROM web_sessions WHERE status = 'completed' ORDER BY ended_at DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# OA evaluation
# ---------------------------------------------------------------------------


def evaluate_oa(
    conn: sqlite3.Connection,
    client: anthropic.Anthropic,
    session_id: str,
    user_answer: str,
) -> OAEvaluation:
    """Evaluate an OA answer and persist results. Idempotent (checks status first)."""
    session = get_session(conn, session_id)
    if not session:
        return OA_EVAL_FALLBACK
    if session["status"] != "started":
        existing = session.get("oa_evaluation")
        if existing:
            return OAEvaluation(**json.loads(existing))
        return OA_EVAL_FALLBACK

    oa_q = conn.execute(
        "SELECT * FROM oa_questions WHERE id = ?", [session["oa_question_id"]]
    ).fetchone()
    if not oa_q:
        return OA_EVAL_FALLBACK

    system_prompt = (
        f"You are a senior software engineer evaluating a coding answer.\n"
        f"Problem: {oa_q['title']}\n"
        f"Difficulty: {oa_q['difficulty']}\n"
        f"Description: {oa_q['description']}\n"
        f"Examples: {oa_q['examples']}\n\n"
        f"User's answer:\n{user_answer}\n\n"
        "Evaluate the answer and respond with a JSON object with these exact keys:\n"
        "- score (float 0.0-1.0)\n"
        "- approach_quality (string: brief assessment of the algorithm/approach)\n"
        "- correctness (string: correct/partially correct/incorrect)\n"
        "- time_complexity (string: e.g. 'O(n)')\n"
        "- space_complexity (string: e.g. 'O(n)')\n"
        "- mistakes (array of objects with 'category' and 'severity' (1-3) keys)\n"
        "  Categories: edge_case_miss, complexity_mismatch, bug, incomplete, wrong_approach\n"
        "- feedback (string: 1-2 sentence actionable feedback)\n"
        "Return ONLY the JSON object."
    )

    try:
        response = client.messages.create(
            model=_model(),
            max_tokens=1024,
            system=system_prompt,
            messages=[{"role": "user", "content": "Evaluate the answer."}],
        )
        data = _parse_json_response(response.content[0].text)
        result = OAEvaluation(**data)
    except Exception:
        result = OA_EVAL_FALLBACK

    conn.execute(
        "UPDATE web_sessions SET oa_answer = ?, oa_evaluation = ?, status = 'oa_evaluated' WHERE id = ?",
        [user_answer, result.model_dump_json(), session_id],
    )
    conn.commit()
    return result


# ---------------------------------------------------------------------------
# Scenario evaluation
# ---------------------------------------------------------------------------


def evaluate_scenario(
    conn: sqlite3.Connection,
    client: anthropic.Anthropic,
    session_id: str,
    user_answer: str,
) -> ScenarioEvaluation:
    """Evaluate a scenario answer on the 4 rubric dimensions. Idempotent."""
    session = get_session(conn, session_id)
    if not session:
        return SCENARIO_EVAL_FALLBACK
    if session["status"] != "oa_evaluated":
        existing = session.get("scenario_evaluation")
        if existing:
            return ScenarioEvaluation(**json.loads(existing))
        return SCENARIO_EVAL_FALLBACK

    scenario = conn.execute(
        "SELECT * FROM scenarios WHERE id = ?", [session["scenario_id"]]
    ).fetchone()
    if not scenario:
        return SCENARIO_EVAL_FALLBACK

    rubric = json.loads(scenario["rubric_dimensions"])
    rubric_text = "\n".join(f"- {k}: {v}" for k, v in rubric.items())

    system_prompt = (
        f"You are a senior AI/ML engineering manager evaluating a scenario response.\n"
        f"Scenario: {scenario['title']}\n"
        f"Description: {scenario['description']}\n\n"
        f"Evaluation rubric:\n{rubric_text}\n\n"
        f"User's response:\n{user_answer}\n\n"
        "Score each rubric dimension from 0.0 to 1.0 and respond with a JSON object:\n"
        "- problem_framing (float 0.0-1.0)\n"
        "- tradeoff_reasoning (float 0.0-1.0)\n"
        "- prod_constraints (float 0.0-1.0)\n"
        "- verification_plan (float 0.0-1.0)\n"
        "- strengths (array of strings: what was done well)\n"
        "- gaps (array of strings: what was missing or weak)\n"
        "- feedback (string: 2-3 sentence actionable feedback)\n"
        "Return ONLY the JSON object."
    )

    try:
        response = client.messages.create(
            model=_model(),
            max_tokens=1024,
            system=system_prompt,
            messages=[{"role": "user", "content": "Evaluate the response."}],
        )
        data = _parse_json_response(response.content[0].text)
        result = ScenarioEvaluation(**data)
    except Exception:
        result = SCENARIO_EVAL_FALLBACK

    conn.execute(
        "UPDATE web_sessions SET scenario_answer = ?, scenario_evaluation = ?, status = 'scenario_evaluated' WHERE id = ?",
        [user_answer, result.model_dump_json(), session_id],
    )
    conn.commit()
    return result


# ---------------------------------------------------------------------------
# Generate review artifacts (action items + gap card)
# ---------------------------------------------------------------------------


def generate_review(
    conn: sqlite3.Connection,
    client: anthropic.Anthropic,
    session_id: str,
) -> None:
    """Generate action items + gap card for a completed session. Idempotent."""
    session = get_session(conn, session_id)
    if not session or session["status"] == "completed":
        return

    oa_eval_raw = session.get("oa_evaluation") or "{}"
    scenario_eval_raw = session.get("scenario_evaluation") or "{}"
    oa_eval = json.loads(oa_eval_raw) if oa_eval_raw != "{}" else {}
    scenario_eval = json.loads(scenario_eval_raw) if scenario_eval_raw != "{}" else {}

    oa_q = conn.execute(
        "SELECT title, difficulty FROM oa_questions WHERE id = ?",
        [session["oa_question_id"]],
    ).fetchone()
    scenario_row = conn.execute(
        "SELECT title FROM scenarios WHERE id = ?", [session["scenario_id"]]
    ).fetchone()

    system_prompt = (
        "You are an AI engineering coach generating exactly 2 action items and 1 gap summary.\n\n"
        f"OA Problem: {oa_q['title'] if oa_q else 'unknown'} ({oa_q['difficulty'] if oa_q else 'unknown'})\n"
        f"OA Evaluation: {json.dumps(oa_eval)}\n\n"
        f"Scenario: {scenario_row['title'] if scenario_row else 'unknown'}\n"
        f"Scenario Evaluation: {json.dumps(scenario_eval)}\n\n"
        "Respond with a JSON object:\n"
        "{\n"
        '  "oa_action": {\n'
        '    "task": "string - specific practice task",\n'
        '    "done_criteria": "string - concrete measurable completion criteria",\n'
        '    "estimated_minutes": integer\n'
        "  },\n"
        '  "scenario_action": {\n'
        '    "task": "string - specific writing/analysis task",\n'
        '    "done_criteria": "string - concrete deliverable criteria",\n'
        '    "estimated_minutes": integer,\n'
        '    "artifact_expected": "string - e.g. tradeoff note, design doc"\n'
        "  },\n"
        '  "gap_summary": {\n'
        '    "oa_mistakes": [{"category": "string", "severity": 1-3}],\n'
        '    "scenario_rubric": {"problem_framing": 0.0-1.0, ...same 4 dimensions},\n'
        '    "summary": "string - 1-2 sentence gap summary"\n'
        "  }\n"
        "}\n"
        "Return ONLY the JSON object."
    )

    try:
        response = client.messages.create(
            model=_model(),
            max_tokens=1024,
            system=system_prompt,
            messages=[{"role": "user", "content": "Generate the review."}],
        )
        data = _parse_json_response(response.content[0].text)
    except Exception:
        data = {
            "oa_action": {
                "task": "Re-attempt the OA problem focusing on edge cases.",
                "done_criteria": "Pass all test cases within 30 minutes.",
                "estimated_minutes": 30,
            },
            "scenario_action": {
                "task": "Write a 1-page tradeoff analysis for the scenario.",
                "done_criteria": "Include cost, latency, and reliability tradeoffs.",
                "estimated_minutes": 45,
                "artifact_expected": "tradeoff note",
            },
            "gap_summary": {
                "oa_mistakes": oa_eval.get("mistakes", []),
                "scenario_rubric": {
                    k: scenario_eval.get(k, 0.5)
                    for k in ("problem_framing", "tradeoff_reasoning", "prod_constraints", "verification_plan")
                },
                "summary": "Review needed across both lanes.",
            },
        }

    oa_action = data.get("oa_action", {})
    scenario_action = data.get("scenario_action", {})
    gap = data.get("gap_summary", {})

    oa_item_id = str(uuid.uuid4())
    scenario_item_id = str(uuid.uuid4())
    gap_id = str(uuid.uuid4())

    conn.execute(
        "INSERT OR IGNORE INTO action_items (id, session_id, lane, task, done_criteria, estimated_minutes, status) "
        "VALUES (?, ?, 'oa', ?, ?, ?, 'todo')",
        [oa_item_id, session_id, oa_action.get("task", ""), oa_action.get("done_criteria", ""), oa_action.get("estimated_minutes")],
    )
    conn.execute(
        "INSERT OR IGNORE INTO action_items (id, session_id, lane, task, done_criteria, estimated_minutes, artifact_expected, status) "
        "VALUES (?, ?, 'scenario', ?, ?, ?, ?, 'todo')",
        [
            scenario_item_id,
            session_id,
            scenario_action.get("task", ""),
            scenario_action.get("done_criteria", ""),
            scenario_action.get("estimated_minutes"),
            scenario_action.get("artifact_expected"),
        ],
    )

    scenario_rubric = gap.get("scenario_rubric", {})
    conn.execute(
        "INSERT OR IGNORE INTO gap_cards (id, session_id, oa_mistakes, scenario_rubric, summary, next_actions) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [
            gap_id,
            session_id,
            json.dumps(gap.get("oa_mistakes", [])),
            json.dumps(scenario_rubric),
            gap.get("summary", ""),
            json.dumps([oa_item_id, scenario_item_id]),
        ],
    )

    now = datetime.now().isoformat()
    conn.execute(
        "UPDATE web_sessions SET status = 'completed', ended_at = ? WHERE id = ?",
        [now, session_id],
    )
    conn.commit()


# ---------------------------------------------------------------------------
# Read helpers
# ---------------------------------------------------------------------------


def get_session_review(conn: sqlite3.Connection, session_id: str) -> dict | None:
    """Load full session review data: session + action items + gap card."""
    session = get_session(conn, session_id)
    if not session:
        return None

    action_items = conn.execute(
        "SELECT * FROM action_items WHERE session_id = ? ORDER BY lane", [session_id]
    ).fetchall()

    gap_card = conn.execute(
        "SELECT * FROM gap_cards WHERE session_id = ?", [session_id]
    ).fetchone()

    oa_q = None
    if session["oa_question_id"]:
        oa_q = conn.execute(
            "SELECT * FROM oa_questions WHERE id = ?", [session["oa_question_id"]]
        ).fetchone()

    scenario = None
    if session["scenario_id"]:
        scenario = conn.execute(
            "SELECT * FROM scenarios WHERE id = ?", [session["scenario_id"]]
        ).fetchone()

    return {
        "session": session,
        "oa_question": dict(oa_q) if oa_q else None,
        "scenario": dict(scenario) if scenario else None,
        "action_items": [dict(a) for a in action_items],
        "gap_card": dict(gap_card) if gap_card else None,
        "oa_evaluation": json.loads(session["oa_evaluation"]) if session.get("oa_evaluation") else None,
        "scenario_evaluation": json.loads(session["scenario_evaluation"]) if session.get("scenario_evaluation") else None,
    }


def has_calibration(conn: sqlite3.Connection) -> bool:
    """Check if user has completed calibration (user_knowledge rows exist)."""
    row = conn.execute("SELECT COUNT(*) FROM user_knowledge").fetchone()
    return row[0] > 0


def web_calibrate(conn: sqlite3.Connection, ratings: dict[str, int]) -> None:
    """Apply calibration ratings from the web form. ratings: {category: 1|2|3}."""
    from .db import CATEGORY_RATING_MAP, CONCEPTS

    now = datetime.now().isoformat()
    for concept_id, _name, category, _prereqs in CONCEPTS:
        score = CATEGORY_RATING_MAP.get(ratings.get(category, 1), 0.2)
        conn.execute(
            "INSERT OR IGNORE INTO user_knowledge "
            "(concept_id, confidence_score, interval_days, next_review_date, last_updated) "
            "VALUES (?, ?, ?, ?, ?)",
            [concept_id, score, 1, now, now],
        )
    conn.commit()
