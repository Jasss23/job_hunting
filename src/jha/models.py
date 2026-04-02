"""Pydantic models and TypedDicts for the job hunting assistant."""

from typing import TypedDict

from pydantic import BaseModel


class UserState(TypedDict):
    """Session-scoped state. Persistent progress lives in user_knowledge SQL table."""

    current_concept: str
    difficulty_level: str  # "beginner" | "intermediate" | "advanced"
    session_history: list[dict]  # rolling window, max 10 messages [{role, content}]
    session_id: str  # UUID, set at session start
    concepts_covered: list[str]  # concept_ids visited this session
    last_score: float  # score from most recent evaluate_answer (0.0–1.0)
    quiz_question: str  # set by generate_quiz, read by evaluate_answer
    user_answer: str  # populated by collect_answer (interrupt return value)


class EvalResult(BaseModel):
    """Structured output from evaluate_answer node."""

    score: float  # 0.0 to 1.0
    correct_elements: list[str]  # what the answer got right
    missing_elements: list[str]  # key points not mentioned
    feedback: str  # 1-2 sentence actionable feedback


# Fallback when Claude returns malformed/refused structured output
EVAL_FALLBACK = EvalResult(
    score=0.5,
    correct_elements=[],
    missing_elements=[],
    feedback="Could not evaluate — try rephrasing your answer.",
)
