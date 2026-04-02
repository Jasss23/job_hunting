"""CLI entry points: jha study, jha status, jha init."""

import json
import os
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

import click
from dotenv import load_dotenv
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from rich.console import Console
from rich.table import Table

from .db import (
    DB_DIR,
    calibrate,
    create_tables,
    get_app_db_path,
    get_checkpoints_db_path,
    has_user_knowledge,
    seed_concepts,
)
from .graph import make_graph

load_dotenv()

console = Console()


@click.group()
def main():
    """Job Hunting Assistant — AI engineering knowledge + practice engine."""
    pass


@main.command()
def init():
    """Create DB tables, seed concepts, and calibrate starting scores."""
    db_path = get_app_db_path()
    conn = sqlite3.connect(str(db_path))
    try:
        create_tables(conn)
        seed_concepts(conn)
        console.print("[green]Tables created and concepts seeded.[/green]")
        if not has_user_knowledge(conn):
            calibrate(conn)
        else:
            console.print("[yellow]User knowledge already exists — skipping calibration.[/yellow]")
            console.print("Run [bold]jha status[/bold] to see your current scores.")
    finally:
        conn.close()


@main.command()
def status():
    """Show your current knowledge scores as a rich table."""
    db_path = get_app_db_path()
    if not db_path.exists():
        console.print("[red]Database not found. Run [bold]jha init[/bold] first.[/red]")
        return

    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            """SELECT c.name, c.category, uk.confidence_score, uk.interval_days, uk.next_review_date
               FROM user_knowledge uk
               JOIN concepts c ON c.id = uk.concept_id
               ORDER BY c.category, uk.confidence_score ASC"""
        ).fetchall()

        if not rows:
            console.print("[yellow]No knowledge data found. Run [bold]jha init[/bold] first.[/yellow]")
            return

        table = Table(title="Knowledge Status", show_header=True, header_style="bold cyan")
        table.add_column("Concept", style="white")
        table.add_column("Category", style="dim")
        table.add_column("Confidence", justify="center")
        table.add_column("Interval (days)", justify="center")
        table.add_column("Next Review", style="dim")

        for name, category, confidence, interval_days, next_review in rows:
            if confidence < 0.4:
                score_str = f"[red]{confidence:.3f}[/red]"
            elif confidence <= 0.7:
                score_str = f"[yellow]{confidence:.3f}[/yellow]"
            else:
                score_str = f"[green]{confidence:.3f}[/green]"

            # Trim ISO date for display
            next_review_display = next_review[:10] if next_review else "—"
            table.add_row(name, category, score_str, str(interval_days), next_review_display)

        console.print(table)
    finally:
        conn.close()


@main.command()
def study():
    """Start an AI engineering study session (5 concepts, then gap summary)."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        console.print(
            "[red]Set ANTHROPIC_API_KEY in your environment or .env file.[/red]"
        )
        raise SystemExit(1)

    db_path = get_app_db_path()
    if not db_path.exists():
        console.print("[red]Database not found. Run [bold]jha init[/bold] first.[/red]")
        raise SystemExit(1)

    conn = sqlite3.connect(str(db_path))

    # Ensure user knowledge is calibrated
    if not has_user_knowledge(conn):
        console.print("[yellow]No calibration data found. Running init...[/yellow]")
        create_tables(conn)
        seed_concepts(conn)
        calibrate(conn)

    session_id = str(uuid.uuid4())
    now_str = datetime.now().isoformat()

    # Insert session row BEFORE graph.invoke() — prevents double-INSERT on resume
    conn.execute(
        "INSERT OR IGNORE INTO sessions (id, started_at, concepts_covered, transcript) VALUES (?, ?, '[]', '[]')",
        [session_id, now_str],
    )
    conn.commit()

    import anthropic as anthropic_module

    client = anthropic_module.Anthropic(api_key=api_key)
    checkpoints_path = get_checkpoints_db_path()

    builder = make_graph(db_conn=conn, anthropic_client=client)

    with SqliteSaver.from_conn_string(str(checkpoints_path)) as memory:
        graph = builder.compile(checkpointer=memory)
        config = {"configurable": {"thread_id": session_id}}

        initial_state: dict = {
            "current_concept": "",
            "difficulty_level": "beginner",
            "session_history": [],
            "session_id": session_id,
            "concepts_covered": [],
            "last_score": 0.0,
            "quiz_question": "",
            "user_answer": "",
        }

        console.print(f"\n[bold cyan]Starting session {session_id[:8]}...[/bold cyan]\n")

        try:
            result = graph.invoke(initial_state, config=config)

            # Handle interrupts (collect_answer)
            while True:
                # Check if we're waiting for user input
                state_snapshot = graph.get_state(config)
                if not state_snapshot.next:
                    break  # graph is done

                # We're interrupted — prompt for input
                user_input = console.input(
                    "[bold cyan]Your answer (or 'done' to quit):[/bold cyan] "
                )
                result = graph.invoke(Command(resume=user_input), config=config)

        except anthropic_module.APIError as e:
            console.print(f"[red]API error — your progress is saved, restart the session ({e})[/red]")
        except Exception as e:
            console.print(f"[red]Unexpected error: {e}[/red]")
            raise
        finally:
            conn.close()


@main.command()
@click.option("--host", default="127.0.0.1", help="Bind address")
@click.option("--port", default=8000, type=int, help="Port number")
@click.option("--reload", is_flag=True, help="Auto-reload on code changes")
def web(host: str, port: int, reload: bool):
    """Start the web coach UI (FastAPI + Uvicorn)."""
    import uvicorn

    console.print(f"\n[bold cyan]Starting web coach at http://{host}:{port}[/bold cyan]\n")
    uvicorn.run("jha.web_app:app", host=host, port=port, reload=reload)


if __name__ == "__main__":
    main()
