"""All 7 LangGraph node functions, returned as closures from make_nodes()."""

import json
import random
import sqlite3
from datetime import datetime, timedelta
from typing import Any

import anthropic
from langgraph.types import interrupt
from rich.console import Console
from rich.live import Live

from .models import EVAL_FALLBACK, EvalResult, UserState

console = Console()


def make_nodes(db_conn: sqlite3.Connection, anthropic_client: Any):
    """
    Return a dict of node functions, each closed over db_conn and anthropic_client.
    """

    # ------------------------------------------------------------------
    # select_concept
    # ------------------------------------------------------------------
    def select_concept(state: UserState) -> dict:
        """Pick the next concept using prereq gate + SM-2 + deadlock escape hatch."""
        now = datetime.now().isoformat()

        rows = db_conn.execute(
            """SELECT c.id, c.name, c.prerequisites,
                      uk.confidence_score, uk.interval_days, uk.next_review_date
               FROM concepts c
               JOIN user_knowledge uk ON uk.concept_id = c.id"""
        ).fetchall()

        # Build a lookup for confidence scores
        confidence: dict[str, float] = {r[0]: r[3] for r in rows}
        interval: dict[str, int] = {r[0]: r[4] for r in rows}

        eligible = []
        for concept_id, name, prereqs_json, conf, interval_days, next_review in rows:
            prereqs = json.loads(prereqs_json)

            # Prereq gate: all prereqs must have confidence >= 0.4
            prereqs_met = all(confidence.get(p, 0.0) >= 0.4 for p in prereqs)

            # Deadlock escape hatch: 3+ reviews (interval_days >= 8: 1→2→4→8) and still < 0.4
            deadlock_escape = (not prereqs_met) and (interval_days >= 8) and (conf < 0.4)

            if prereqs_met or deadlock_escape or not prereqs:
                eligible.append(
                    {
                        "id": concept_id,
                        "name": name,
                        "confidence": conf,
                        "interval_days": interval_days,
                        "next_review": next_review,
                    }
                )

        if not eligible:
            # Fallback: just pick lowest confidence from all concepts
            eligible = [
                {"id": r[0], "name": r[1], "confidence": r[3], "interval_days": r[4], "next_review": r[5]}
                for r in rows
            ]

        # Filter to overdue concepts (next_review <= now)
        overdue = [c for c in eligible if c["next_review"] <= now]

        if overdue:
            # Tiebreaker: lowest confidence_score
            chosen = min(overdue, key=lambda c: (c["next_review"], c["confidence"]))
        else:
            # Nothing due: pick lowest confidence regardless of schedule
            chosen = min(eligible, key=lambda c: c["confidence"])

        # Set difficulty_level based on confidence
        conf = chosen["confidence"]
        if conf < 0.4:
            difficulty = "beginner"
        elif conf <= 0.7:
            difficulty = "intermediate"
        else:
            difficulty = "advanced"

        return {
            "current_concept": chosen["id"],
            "difficulty_level": difficulty,
        }

    # ------------------------------------------------------------------
    # explain_concept
    # ------------------------------------------------------------------
    def explain_concept(state: UserState) -> dict:
        """Claude explains the current concept at the appropriate difficulty level."""
        concept_id = state["current_concept"]
        difficulty = state["difficulty_level"]
        session_history = state.get("session_history", [])

        # Look up human-readable name
        row = db_conn.execute("SELECT name FROM concepts WHERE id=?", [concept_id]).fetchone()
        concept_name = row[0] if row else concept_id

        history_text = ""
        if session_history:
            history_text = "\n".join(
                f"{m['role'].capitalize()}: {m['content']}" for m in session_history[-10:]
            )

        system_prompt = (
            f"You are an AI engineering mentor. Explain the concept '{concept_name}' "
            f"to a student at {difficulty} level.\n"
            "- beginner: use analogies, avoid math, 2-3 paragraphs\n"
            "- intermediate: include implementation details, 3-4 paragraphs\n"
            "- advanced: focus on tradeoffs, edge cases, and production concerns, 4-5 paragraphs"
        )
        if history_text:
            system_prompt += f"\n\nContext from this session:\n{history_text}"

        console.print(f"\n[bold green]Concept:[/bold green] {concept_name} ({difficulty})\n")

        full_text = ""
        try:
            with anthropic_client.messages.stream(
                model=_get_model(),
                max_tokens=1024,
                system=system_prompt,
                messages=[{"role": "user", "content": f"Please explain {concept_name}."}],
            ) as stream:
                with Live(console=console, refresh_per_second=10) as live:
                    for chunk in stream:
                        if hasattr(chunk, "delta") and hasattr(chunk.delta, "text") and chunk.delta.text:
                            full_text += chunk.delta.text
                            live.update(full_text)
        except Exception:
            # Fallback: non-streaming call
            response = anthropic_client.messages.create(
                model=_get_model(),
                max_tokens=1024,
                system=system_prompt,
                messages=[{"role": "user", "content": f"Please explain {concept_name}."}],
            )
            full_text = response.content[0].text

        console.print()  # newline after explanation

        # Update session_history (rolling window, max 10)
        new_history = list(session_history)
        new_history.append({"role": "assistant", "content": f"[Explanation of {concept_name}] {full_text}"})
        if len(new_history) > 10:
            new_history = new_history[-10:]

        return {"session_history": new_history}

    # ------------------------------------------------------------------
    # generate_quiz
    # ------------------------------------------------------------------
    def generate_quiz(state: UserState) -> dict:
        """Claude generates one quiz question; stores it in state.quiz_question."""
        concept_id = state["current_concept"]
        difficulty = state["difficulty_level"]

        row = db_conn.execute("SELECT name FROM concepts WHERE id=?", [concept_id]).fetchone()
        concept_name = row[0] if row else concept_id

        # Question type selection based on difficulty
        if difficulty == "beginner":
            question_type = "conceptual/definition"
        elif difficulty == "intermediate":
            question_type = random.choice(["fill-in-the-blank code", "how would you implement X"])
        else:  # advanced
            question_type = random.choice(["tradeoff analysis", "debug this broken snippet"])

        system_prompt = (
            f"You are an AI engineering interviewer. Generate ONE question about "
            f"'{concept_name}' appropriate for {difficulty} level.\n"
            f"Question type for this difficulty: {question_type}.\n"
            "Output: just the question, no preamble."
        )

        try:
            response = anthropic_client.messages.create(
                model=_get_model(),
                max_tokens=256,
                system=system_prompt,
                messages=[{"role": "user", "content": "Generate the question."}],
            )
            question = response.content[0].text.strip()
        except Exception as e:
            question = f"Explain the key aspects of {concept_name} and its role in AI systems."

        console.print(f"\n[bold yellow]Question:[/bold yellow] {question}\n")

        return {"quiz_question": question}

    # ------------------------------------------------------------------
    # collect_answer
    # ------------------------------------------------------------------
    def collect_answer(state: UserState) -> dict:
        """ONLY calls interrupt() — no code before it (safe on LangGraph resume)."""
        user_answer = interrupt("Your answer: ")
        return {"user_answer": user_answer}

    # ------------------------------------------------------------------
    # evaluate_answer
    # ------------------------------------------------------------------
    def evaluate_answer(state: UserState) -> dict:
        """Claude returns EvalResult using structured output. Fallback on error."""
        concept_id = state["current_concept"]
        quiz_question = state["quiz_question"]
        user_answer = state["user_answer"]

        row = db_conn.execute("SELECT name FROM concepts WHERE id=?", [concept_id]).fetchone()
        concept_name = row[0] if row else concept_id

        system_prompt = (
            f"Evaluate this answer to the question about '{concept_name}'.\n"
            f"Question: {quiz_question}\n"
            f"Answer: {user_answer}\n"
            "Score the answer from 0.0 to 1.0. 0.7+ = acceptable, below = needs work.\n"
            "Respond with a JSON object with keys: score (float), correct_elements (list of strings), "
            "missing_elements (list of strings), feedback (string)."
        )

        try:
            response = anthropic_client.messages.create(
                model=_get_model(),
                max_tokens=512,
                system=system_prompt,
                messages=[{"role": "user", "content": "Please evaluate the answer."}],
            )
            raw = response.content[0].text.strip()
            # Strip markdown code fences if present
            if raw.startswith("```"):
                lines = raw.split("\n")
                raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
            data = json.loads(raw)
            eval_result = EvalResult(**data)
        except Exception:
            eval_result = EVAL_FALLBACK

        # Display feedback to user
        score_color = "green" if eval_result.score >= 0.7 else "yellow" if eval_result.score >= 0.4 else "red"
        console.print(f"\n[bold {score_color}]Score: {eval_result.score:.1f}[/bold {score_color}]")
        if eval_result.correct_elements:
            console.print("[green]Correct:[/green] " + ", ".join(eval_result.correct_elements))
        if eval_result.missing_elements:
            console.print("[yellow]Missing:[/yellow] " + ", ".join(eval_result.missing_elements))
        console.print(f"[cyan]Feedback:[/cyan] {eval_result.feedback}\n")

        # Update session_history
        new_history = list(state.get("session_history", []))
        new_history.append({"role": "user", "content": user_answer})
        new_history.append({"role": "assistant", "content": eval_result.feedback})
        if len(new_history) > 10:
            new_history = new_history[-10:]

        return {
            "last_score": eval_result.score,
            "session_history": new_history,
        }

    # ------------------------------------------------------------------
    # update_and_persist
    # ------------------------------------------------------------------
    def update_and_persist(state: UserState) -> dict:
        """Apply EMA + SM-2, flush to SQL. Wrapped in try/except."""
        concept_id = state["current_concept"]
        eval_score = state["last_score"]

        # Reload from SQL (source of truth)
        row = db_conn.execute(
            "SELECT confidence_score, interval_days FROM user_knowledge WHERE concept_id=?",
            [concept_id],
        ).fetchone()

        if row is None:
            # Should not happen, but graceful fallback
            console.print("[yellow]Warning: concept not found in user_knowledge, skipping update.[/yellow]")
            concepts_covered = list(state.get("concepts_covered", []))
            if concept_id not in concepts_covered:
                concepts_covered.append(concept_id)
            return {"concepts_covered": concepts_covered}

        old_score, current_interval = row[0], row[1]

        # EMA
        new_score = 0.7 * old_score + 0.3 * eval_score

        # SM-2
        if eval_score >= 0.7:
            new_interval = current_interval * 2
        else:
            new_interval = 1

        new_next_review = (datetime.now() + timedelta(days=new_interval)).isoformat()
        now_str = datetime.now().isoformat()

        try:
            db_conn.execute(
                """UPDATE user_knowledge
                   SET confidence_score=?, interval_days=?, next_review_date=?, last_updated=?
                   WHERE concept_id=?""",
                [new_score, new_interval, new_next_review, now_str, concept_id],
            )
            db_conn.commit()
        except sqlite3.Error as e:
            console.print(f"[yellow]Warning: progress not saved ({e})[/yellow]")

        # Append to concepts_covered
        concepts_covered = list(state.get("concepts_covered", []))
        if concept_id not in concepts_covered:
            concepts_covered.append(concept_id)

        return {"concepts_covered": concepts_covered}

    # ------------------------------------------------------------------
    # session_summary
    # ------------------------------------------------------------------
    def session_summary(state: UserState) -> dict:
        """Print weak concepts ordered by confidence ascending; update sessions row."""
        session_id = state.get("session_id", "unknown")
        concepts_covered = state.get("concepts_covered", [])
        session_history = state.get("session_history", [])

        # Query weak concepts (confidence < 0.4), ordered ascending
        weak_rows = db_conn.execute(
            """SELECT c.name, uk.confidence_score
               FROM user_knowledge uk
               JOIN concepts c ON c.id = uk.concept_id
               WHERE uk.confidence_score < 0.4
               ORDER BY uk.confidence_score ASC"""
        ).fetchall()

        console.print("\n[bold]Session Complete![/bold]")
        console.print(f"Concepts covered: {len(concepts_covered)}")

        if weak_rows:
            console.print("\n[bold red]Weak Areas (confidence < 0.4):[/bold red]")
            for name, score in weak_rows:
                console.print(f"  • {name}: {score:.3f}")
        else:
            console.print("\n[bold green]No weak areas — great work![/bold green]")

        # Update sessions row
        now_str = datetime.now().isoformat()
        try:
            db_conn.execute(
                """INSERT OR REPLACE INTO sessions
                   (id, started_at, ended_at, concepts_covered, transcript)
                   VALUES (
                       ?,
                       COALESCE((SELECT started_at FROM sessions WHERE id=?), ?),
                       ?,
                       ?,
                       ?
                   )""",
                [
                    session_id,
                    session_id,
                    now_str,
                    now_str,
                    json.dumps(concepts_covered),
                    json.dumps(session_history[-10:]),
                ],
            )
            db_conn.commit()
        except sqlite3.Error as e:
            console.print(f"[yellow]Warning: session record not saved ({e})[/yellow]")

        return {}

    return {
        "select_concept": select_concept,
        "explain_concept": explain_concept,
        "generate_quiz": generate_quiz,
        "collect_answer": collect_answer,
        "evaluate_answer": evaluate_answer,
        "update_and_persist": update_and_persist,
        "session_summary": session_summary,
    }


def _get_model() -> str:
    import os
    return os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6")
