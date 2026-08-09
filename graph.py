# graph.py

import operator
from typing import Annotated, List, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from agents import (
    create_critique_chain,
    create_fact_checker_chain,
    create_researcher_agent,
    create_supervisor_chain,
    create_writer_chain,
)

# --- 1. Define the State ---


class ResearchState(TypedDict):
    """State for the research workflow.

    `research_findings` and `sources` accumulate across the whole graph run
    via the `operator.add` reducer. `conversation_history` accumulates
    *across turns* on the same thread (see MemorySaver below) so a follow-up
    question like "Compare it with classical computing" can be answered with
    the earlier "quantum computing" research still in context.
    """

    main_task: str
    research_findings: Annotated[List[str], operator.add]
    sources: Annotated[List[dict], operator.add]
    draft: str
    critique_notes: str
    fact_check_verdict: str
    fact_check_notes: str
    fact_check_number: int
    fact_check_followup_query: str
    revision_number: int
    next_step: str
    current_sub_task: str
    conversation_history: Annotated[List[str], operator.add]
    # Set True by the caller when posting a new topic onto an existing
    # thread, so the supervisor still triggers fresh research even though
    # research_findings/sources already has content from earlier turns.
    # research_node clears it back to False once it has run once.
    force_new_research: bool


# --- 2. Initialize Chains and Agents ---

supervisor_chain = create_supervisor_chain()
researcher_agent = create_researcher_agent()
writer_chain = create_writer_chain()
fact_checker_chain = create_fact_checker_chain()
critique_chain = create_critique_chain()

# --- 3. Define Graph Nodes ---


def supervisor_node(state: ResearchState) -> dict:
    """Supervisor decides the next step."""
    print("\n=== SUPERVISOR ===")

    decision = supervisor_chain(state)

    result = {
        "next_step": decision.get("next_step", "researcher"),
        "current_sub_task": decision.get("task_description", "Continue work"),
    }
    # The supervisor appends a session summary to conversation_history when it ends the run
    if "conversation_history" in decision:
        result["conversation_history"] = decision["conversation_history"]

    print(f"Decision: {result['next_step']}")
    print(f"Task: {result['current_sub_task']}")

    return result


def research_node(state: ResearchState) -> dict:
    """Research node that gathers information via the free-tier search stack."""
    print("\n=== RESEARCHER ===")

    sub_task = state.get("current_sub_task") or state.get("main_task")
    print(f"Researching: {sub_task}")

    try:
        result = researcher_agent({"input": sub_task})
        findings = result.get("output", "Research completed")
        sources = result.get("sources", [])
        print(f"Found: {str(findings)[:100]}... ({len(sources)} sources)")
    except Exception as e:
        print(f"Research error: {e}")
        findings = f"Research on {sub_task} - information gathered"
        sources = []

    return {
        "research_findings": [findings],
        "sources": sources,
        # New research invalidates any prior fact-check verdict about the
        # (not-yet-updated) draft - the writer needs to incorporate it first.
        "fact_check_verdict": "",
        "force_new_research": False,
    }


def write_node(state: ResearchState) -> dict:
    """Writer node that creates or revises the draft."""
    print("\n=== WRITER ===")

    draft = writer_chain(state)
    print(f"Draft created: {len(draft)} characters")

    return {
        "draft": draft,
        "revision_number": state.get("revision_number", 0) + 1,
        # A changed draft invalidates the previous quality critique.
        "critique_notes": "",
    }


def fact_checker_node(state: ResearchState) -> dict:
    """Fact-Checker node: verifies every claim in the draft against the
    original sources gathered by the Researcher. Unsupported claims route
    the workflow back to the Researcher (see supervisor rule 5)."""
    print("\n=== FACT-CHECKER ===")

    result = fact_checker_chain(state)
    verdict = result.get("verdict", "APPROVED")
    claims = result.get("unsupported_claims", [])
    follow_up_query = result.get("follow_up_query", "")

    if verdict == "APPROVED":
        notes = "APPROVED - All material claims are supported by the gathered sources."
        print("Fact-check: APPROVED")
    else:
        notes = "NEEDS_RESEARCH - Unsupported claims: " + "; ".join(claims)
        print(f"Fact-check: NEEDS_RESEARCH ({len(claims)} unsupported claim(s)) -> {follow_up_query}")

    return {
        "fact_check_verdict": verdict,
        "fact_check_notes": notes,
        "fact_check_number": state.get("fact_check_number", 0) + 1,
        "fact_check_followup_query": follow_up_query,
    }


def critique_node(state: ResearchState) -> dict:
    """Critique node that reviews the (fact-checked) draft for quality."""
    print("\n=== CRITIQUER ===")

    critique = critique_chain(state)
    is_approved = "APPROVED" in critique.upper()
    print("Draft APPROVED" if is_approved else "Revisions needed")

    return {"critique_notes": critique}


# --- 4. Build the Graph ---


def build_graph():
    """Constructs and compiles the LangGraph workflow.

    Fixed edges: researcher -> supervisor, writer -> fact_checker ->
    supervisor, critiquer -> supervisor. The supervisor is the sole router
    for what happens next, based on the deterministic priority rules in
    agents.create_supervisor_chain.

    Compiled with a MemorySaver checkpointer so a `thread_id` in the run
    config persists state (including research_findings, sources and
    conversation_history) across separate invocations - giving the system
    memory of previous research topics within a conversation.
    """
    workflow = StateGraph(ResearchState)

    workflow.add_node("supervisor", supervisor_node)
    workflow.add_node("researcher", research_node)
    workflow.add_node("writer", write_node)
    workflow.add_node("fact_checker", fact_checker_node)
    workflow.add_node("critiquer", critique_node)

    workflow.set_entry_point("supervisor")

    workflow.add_edge("researcher", "supervisor")
    workflow.add_edge("writer", "fact_checker")
    workflow.add_edge("fact_checker", "supervisor")
    workflow.add_edge("critiquer", "supervisor")

    workflow.add_conditional_edges(
        "supervisor",
        lambda state: state.get("next_step", "researcher"),
        {
            "researcher": "researcher",
            "writer": "writer",
            "critiquer": "critiquer",
            "END": END,
        },
    )

    checkpointer = MemorySaver()
    return workflow.compile(checkpointer=checkpointer)


# Create the compiled graph
app = build_graph()
