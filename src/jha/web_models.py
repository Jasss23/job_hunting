"""Pydantic models for the web coach."""

from pydantic import BaseModel, Field


class OAEvaluation(BaseModel):
    """AI evaluation of an OA coding answer."""

    score: float = Field(ge=0.0, le=1.0)
    approach_quality: str
    correctness: str
    time_complexity: str
    space_complexity: str
    mistakes: list[dict] = Field(default_factory=list)
    feedback: str


class ScenarioEvaluation(BaseModel):
    """AI evaluation of a scenario answer, scored on 4 rubric dimensions."""

    problem_framing: float = Field(ge=0.0, le=1.0)
    tradeoff_reasoning: float = Field(ge=0.0, le=1.0)
    prod_constraints: float = Field(ge=0.0, le=1.0)
    verification_plan: float = Field(ge=0.0, le=1.0)
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    feedback: str = ""


class ActionItemOut(BaseModel):
    """Action item returned to the template."""

    id: str
    lane: str
    task: str
    done_criteria: str
    estimated_minutes: int | None = None
    artifact_expected: str | None = None
    status: str = "todo"


class GapCardOut(BaseModel):
    """Gap card returned to the template."""

    id: str
    oa_mistakes: list[dict] = Field(default_factory=list)
    scenario_rubric: dict = Field(default_factory=dict)
    summary: str = ""


OA_EVAL_FALLBACK = OAEvaluation(
    score=0.5,
    approach_quality="Could not evaluate approach.",
    correctness="Unknown",
    time_complexity="Unknown",
    space_complexity="Unknown",
    mistakes=[],
    feedback="Evaluation failed. Try rephrasing your answer.",
)

SCENARIO_EVAL_FALLBACK = ScenarioEvaluation(
    problem_framing=0.5,
    tradeoff_reasoning=0.5,
    prod_constraints=0.5,
    verification_plan=0.5,
    strengths=[],
    gaps=[],
    feedback="Evaluation failed. Try rephrasing your answer.",
)
