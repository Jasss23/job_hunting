"""LangGraph graph factory: make_graph(db_conn, anthropic_client)."""

import sqlite3
from typing import Any

import anthropic as anthropic_module
from langgraph.graph import END, START, StateGraph

from .models import UserState
from .nodes import make_nodes


def make_graph(db_conn: sqlite3.Connection, anthropic_client: Any = None):
    """
    Build and return the compiled LangGraph StateGraph.

    All nodes are closures that capture db_conn and anthropic_client,
    making the graph fully testable without real API calls.
    """
    if anthropic_client is None:
        anthropic_client = anthropic_module.Anthropic()

    nodes = make_nodes(db_conn=db_conn, anthropic_client=anthropic_client)

    builder = StateGraph(UserState)

    # Add all 7 nodes
    builder.add_node("select_concept", nodes["select_concept"])
    builder.add_node("explain_concept", nodes["explain_concept"])
    builder.add_node("generate_quiz", nodes["generate_quiz"])
    builder.add_node("collect_answer", nodes["collect_answer"])
    builder.add_node("evaluate_answer", nodes["evaluate_answer"])
    builder.add_node("update_and_persist", nodes["update_and_persist"])
    builder.add_node("session_summary", nodes["session_summary"])

    # Linear edges
    builder.add_edge(START, "select_concept")
    builder.add_edge("select_concept", "explain_concept")
    builder.add_edge("explain_concept", "generate_quiz")
    builder.add_edge("generate_quiz", "collect_answer")

    # Conditional edge from collect_answer: done/quit → session_summary, else → evaluate_answer
    def after_collect_answer(state: UserState) -> str:
        answer = state.get("user_answer", "")
        if answer.lower().strip() in ("done", "quit"):
            return "session_summary"
        return "evaluate_answer"

    builder.add_conditional_edges(
        "collect_answer",
        after_collect_answer,
        {"session_summary": "session_summary", "evaluate_answer": "evaluate_answer"},
    )

    builder.add_edge("evaluate_answer", "update_and_persist")

    # Conditional edge from update_and_persist: loop or end
    def after_update_and_persist(state: UserState) -> str:
        if len(state.get("concepts_covered", [])) >= 5:
            return "session_summary"
        return "select_concept"

    builder.add_conditional_edges(
        "update_and_persist",
        after_update_and_persist,
        {"session_summary": "session_summary", "select_concept": "select_concept"},
    )

    builder.add_edge("session_summary", END)

    return builder
