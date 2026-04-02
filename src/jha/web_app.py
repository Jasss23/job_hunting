"""FastAPI web application for the AI Coach.

Run with: uvicorn jha.web_app:app --reload
Or:       jha web
"""

import json
import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .db import CONCEPTS
from .web_db import get_connection, init_web_db
from .web_service import (
    evaluate_oa,
    evaluate_scenario,
    generate_review,
    get_active_session,
    get_latest_completed_session,
    get_session_review,
    has_calibration,
    start_session,
    web_calibrate,
)

load_dotenv()

BASE_DIR = Path(__file__).parent
app = FastAPI(title="Job Hunting AI Coach")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def _get_client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY", ""))


@app.on_event("startup")
def on_startup():
    conn = get_connection()
    try:
        init_web_db(conn)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    """Main page: shows the current session step or the start button."""
    conn = get_connection()
    try:
        if not has_calibration(conn):
            return RedirectResponse(url="/calibrate", status_code=303)

        session = get_active_session(conn)

        oa_question = None
        scenario = None
        oa_eval = None

        if session:
            if session["oa_question_id"]:
                row = conn.execute(
                    "SELECT * FROM oa_questions WHERE id = ?", [session["oa_question_id"]]
                ).fetchone()
                if row:
                    oa_question = dict(row)
                    oa_question["examples"] = json.loads(oa_question.get("examples", "[]"))
                    oa_question["hints"] = json.loads(oa_question.get("hints", "[]"))

            if session["scenario_id"]:
                row = conn.execute(
                    "SELECT * FROM scenarios WHERE id = ?", [session["scenario_id"]]
                ).fetchone()
                if row:
                    scenario = dict(row)

            if session.get("oa_evaluation"):
                oa_eval = json.loads(session["oa_evaluation"])

        return templates.TemplateResponse(
            request=request,
            name="today.html",
            context={
                "session": session,
                "oa_question": oa_question,
                "scenario": scenario,
                "oa_eval": oa_eval,
            },
        )
    finally:
        conn.close()


@app.get("/calibrate", response_class=HTMLResponse)
def calibrate_page(request: Request):
    """First-run calibration page."""
    conn = get_connection()
    try:
        if has_calibration(conn):
            return RedirectResponse(url="/", status_code=303)

        categories = sorted({c[2] for c in CONCEPTS})
        return templates.TemplateResponse(
            request=request,
            name="calibrate.html",
            context={"categories": categories},
        )
    finally:
        conn.close()


@app.post("/calibrate")
async def calibrate_submit(request: Request):
    """Process calibration form and redirect to main page."""
    form = await request.form()

    categories = sorted({c[2] for c in CONCEPTS})
    ratings = {}
    for cat in categories:
        val = form.get(cat)
        ratings[cat] = int(val) if val else 1

    conn = get_connection()
    try:
        web_calibrate(conn, ratings)
    finally:
        conn.close()

    return RedirectResponse(url="/", status_code=303)


@app.get("/review", response_class=HTMLResponse)
@app.get("/review/{session_id}", response_class=HTMLResponse)
def review_page(request: Request, session_id: str | None = None):
    """Session review page with action items and gap card."""
    conn = get_connection()
    try:
        if session_id:
            review = get_session_review(conn, session_id)
        else:
            latest = get_latest_completed_session(conn)
            review = get_session_review(conn, latest["id"]) if latest else None

        if review and review.get("gap_card"):
            gc = review["gap_card"]
            if isinstance(gc.get("oa_mistakes"), str):
                gc["oa_mistakes"] = json.loads(gc["oa_mistakes"])
            if isinstance(gc.get("scenario_rubric"), str):
                gc["scenario_rubric"] = json.loads(gc["scenario_rubric"])
            if isinstance(gc.get("next_actions"), str):
                gc["next_actions"] = json.loads(gc["next_actions"])

        if review and review.get("oa_evaluation"):
            oa_e = review["oa_evaluation"]
            if isinstance(oa_e.get("mistakes"), str):
                oa_e["mistakes"] = json.loads(oa_e["mistakes"])

        return templates.TemplateResponse(
            request=request,
            name="review.html",
            context={"review": review},
        )
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Actions (POST endpoints — all redirect back via PRG pattern)
# ---------------------------------------------------------------------------


@app.post("/session/start")
def session_start():
    """Create a new session, pick OA + scenario, redirect to main page."""
    conn = get_connection()
    try:
        start_session(conn)
    finally:
        conn.close()
    return RedirectResponse(url="/", status_code=303)


@app.post("/session/{session_id}/submit-oa")
def submit_oa(session_id: str, answer: str = Form(...)):
    """Evaluate OA answer and advance session to scenario step."""
    conn = get_connection()
    try:
        client = _get_client()
        evaluate_oa(conn, client, session_id, answer)
    finally:
        conn.close()
    return RedirectResponse(url="/", status_code=303)


@app.post("/session/{session_id}/submit-scenario")
def submit_scenario(session_id: str, answer: str = Form(...)):
    """Evaluate scenario answer, generate review, and complete session."""
    conn = get_connection()
    try:
        client = _get_client()
        evaluate_scenario(conn, client, session_id, answer)
        generate_review(conn, client, session_id)
    finally:
        conn.close()
    return RedirectResponse(url="/", status_code=303)
