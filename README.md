# Job Hunting Assistant

AI coaching engine for AI Engineer / MLE job preparation. Two modes:

- **CLI** — concept-by-concept study sessions (11 AI/ML concepts, spaced repetition)
- **Web Coach** — dual-lane sessions: LeetCode OA practice + real-world AI/MLE scenario judgment, with AI evaluation, action items, and gap analysis

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY
```

### Web Coach (recommended)

```bash
jha web                      # start at http://127.0.0.1:8000
jha web --port 3000          # custom port
jha web --reload             # auto-reload during development
```

The web coach walks you through:
1. **OA lane** — solve a LeetCode easy/medium problem (20 seeded questions covering arrays, DP, graphs, trees, design)
2. **Scenario lane** — defend a real-world AI/MLE tradeoff (7 seeded scenarios: model serving, RAG, A/B testing, drift debugging, etc.)
3. **Review** — AI-generated action items (exactly 2) with done criteria + gap card with rubric scores

### CLI

```bash
jha init          # create DB, seed concepts, calibrate starting scores
jha study         # start a study session (5 concepts, then gap summary)
jha status        # show your current knowledge scores
```

## Architecture

The system is built on LangGraph with a stateful graph that loops over 7 nodes.
LangGraph provides: conditional edges for routing, `SqliteSaver` checkpointing
for mid-session resume, streaming, and human-in-the-loop via `interrupt()`.

### Graph Topology

```mermaid
graph TD
    START --> select_concept
    select_concept --> explain_concept
    explain_concept --> generate_quiz
    generate_quiz --> collect_answer
    collect_answer -->|done/quit| session_summary
    collect_answer --> evaluate_answer
    evaluate_answer --> update_and_persist
    update_and_persist -->|concepts_covered < 5| select_concept
    update_and_persist -->|concepts_covered >= 5| session_summary
    session_summary --> END
```

### State Design

`UserState` holds only session-scoped data. All persistent user progress lives
exclusively in the `user_knowledge` SQL table (two-source-of-truth elimination).
LangGraph `SqliteSaver` checkpoints graph execution state for mid-session resume
but never duplicates what the SQL tables own.

### Two SQLite Files

| File | Purpose |
|------|---------|
| `~/.job_hunting/app.db` | User data: concepts, user_knowledge, sessions |
| `~/.job_hunting/checkpoints.db` | LangGraph checkpoint state only |

### Nodes

| Node | What it does |
|------|-------------|
| `select_concept` | Reads app.db, applies prereq gate + SM-2 + deadlock escape hatch |
| `explain_concept` | Claude explains concept at difficulty level with streaming output |
| `generate_quiz` | Claude generates one question based on difficulty level |
| `collect_answer` | Calls `interrupt()` only — no code before it (safe on resume) |
| `evaluate_answer` | Claude structured output → EvalResult (with fallback on error) |
| `update_and_persist` | EMA + SM-2 flush to SQL, wrapped in try/except |
| `session_summary` | Prints weak concepts, updates sessions row |

### Closure Injection Pattern

All nodes are closures returned by `make_graph(db_conn, anthropic_client)`.
This makes testing trivial: pass `db_conn=sqlite3.connect(":memory:")` and
`anthropic_client=MagicMock()` in tests — no real API key needed.

### Adaptive Learning

- **SM-2 spaced repetition**: Each concept has `interval_days`. Correct answer
  (score >= 0.7) doubles the interval. Wrong answer resets to 1.
- **EMA scoring**: `new_score = 0.7 * old_score + 0.3 * eval_score` — smooths
  out single-session noise.
- **Difficulty from confidence**: <0.4 → beginner, 0.4-0.7 → intermediate, >0.7 → advanced.
- **Prereq gate**: can't study `transformer_attention` until `embeddings` >= 0.4.
- **Deadlock escape**: if stuck on a concept for 3+ reviews, it unlocks anyway.

## Concept DAG (11 concepts)

```
embeddings               [architecture]
  └── transformer_attention
        └── transformer_architecture
              ├── fine_tuning        [training]
              └── rlhf               [training]

vector_databases         [systems]
  └── rag_pipelines

llm_tool_use             [systems]
  └── agent_design

model_evaluation         [safety]
safety_alignment         [safety]
```

## Running Tests

```bash
pytest tests/ -v
```

No real API key needed — all tests use a mock Anthropic client.
