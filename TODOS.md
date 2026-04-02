# TODOS

## v2: Interview Simulator

**What:** Add an AI mock interviewer for one question type (AI systems design).
The interviewer follows a structured rubric: problem scoping → architecture →
tradeoffs → failure modes. Produces a scored debrief artifact.

**Why:** The debrief output is the portfolio demo — you show it in an interview and
the interviewer watches an AI evaluate you. This was the original "coolest version"
from the design session.

**Pros:** Transforms the tool from study aid to interview simulator. The debrief
is a showable artifact that doesn't require live demo setup.

**Cons:** M/L scope (1-2 weeks). Gap tracking from v1 feeds the simulator —
don't start until v1 has been used for 5+ sessions.

**Context:** The v1 knowledge engine builds the longitudinal user model (concept
confidence scores). The simulator reads that model to know which concepts to focus on
in the interview. Building v1 first is the correct order.

**Depends on:** v1 shipped, used for at least 5 real sessions.

---

## v2: Company-specific question banks

**What:** Curated question sets modeled on actual AI engineer interview patterns at
specific companies. Starting target: one company (whichever you're most targeting).

Examples:
- Anthropic: heavy on safety/alignment, constitutional AI, RLHF, interpretability
- OpenAI: large-scale inference systems, GPT architecture tradeoffs, fine-tuning at scale
- Google DeepMind: research-flavored, Gemini architecture, JAX/TPU workflows
- Meta AI: distributed training, LLaMA architecture, production ML systems

**Why:** Generalist curriculum gets you to 70%. Company-specific prep gets you to 95%
for a specific target. Higher ROI as you get closer to a specific interview.

**Cons:** Requires research per company. Patterns change over time (company re-orgs,
new models). Higher maintenance than the concept DAG.

**Context:** Start with one company, not all four. The architecture (hardcoded concept DAG
with AI-generated questions) makes adding a new "curriculum module" straightforward.

**Depends on:** v1 curriculum proven useful in practice.

---

## v3: Hiring readiness score + shareable link

**What:** Generate a hiring readiness score (0-100) from `user_knowledge` table
(weighted average of confidence_scores, weighted by concept category). Expose as a
shareable URL showing the score and breakdown by category.

**Why:** Transforms private practice data into a public signal. Makes the tool visible
beyond personal use. "GitHub contribution graph for AI engineering readiness."

**Pros:** Portfolio multiplier. Candidates share in applications. Makes the app visible
to potential other users organically.

**Cons:** Requires deployment (even minimal). Privacy: exposes knowledge gaps publicly.
User controls when/if to share.

**Context:** v1 CLI calculates the score locally (`jha status`). v2 web UI makes
the shareable link much easier. v3 is really "add a public endpoint to the v2 web UI."

**Depends on:** v1 shipped, v2 web UI built.
