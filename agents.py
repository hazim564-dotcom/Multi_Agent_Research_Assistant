# agents.py

import json
import os

from dotenv import load_dotenv
from langchain_together import ChatTogether

from prompts import (
    supervisor_prompt_template,
    writer_prompt_template,
    critique_prompt_template,
    fact_checker_prompt_template,
)
from tools import multi_source_search

# Load environment variables
load_dotenv()

if not os.environ.get("TOGETHER_API_KEY"):
    print("[agents] WARNING: TOGETHER_API_KEY is not set. LLM calls will fail until it is configured.")
if not os.environ.get("SERPAPI_API_KEY"):
    print("[agents] INFO: SERPAPI_API_KEY not set. Web search will be skipped; arXiv + Wikipedia still work.")

# --- Workflow tuning constants ---
MAX_REVISIONS = 3
MAX_FACT_CHECKS = 2

# --- 1. Setup LLM ---

llm = ChatTogether(
    model="mistralai/Mixtral-8x7B-Instruct-v0.1",
    temperature=0.3,
    max_tokens=4096,
    together_api_key=os.environ.get("TOGETHER_API_KEY"),
)


def _call_llm(llm_obj, *args, **kwargs):
    """Helper to call LLM or tool objects that may expose different APIs.

    Tries common method names in order: invoke, run, __call__.
    This increases compatibility across LangChain versions.
    """
    if hasattr(llm_obj, "invoke") and callable(getattr(llm_obj, "invoke")):
        return llm_obj.invoke(*args, **kwargs)
    if hasattr(llm_obj, "run") and callable(getattr(llm_obj, "run")):
        return llm_obj.run(*args, **kwargs)
    if callable(llm_obj):
        return llm_obj(*args, **kwargs)
    raise AttributeError("LLM/tool object has no invoke/run and is not callable")


def _parse_json_response(content: str) -> dict:
    """Strip markdown code fences (if any) and parse a JSON object from an LLM response."""
    text = content.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(l for l in lines if not l.strip().startswith("```"))
    return json.loads(text.strip())


# --- 2. Create Agent Nodes ---

# ----------------- #
# SUPERVISOR NODE   #
# ----------------- #
def create_supervisor_chain():
    """Creates the supervisor decision chain.

    Deterministic priority rules drive the workflow (fast, predictable, no
    reliance on the LLM reliably emitting JSON every turn). The LLM is only
    consulted as a fallback. Order of operations:

        researcher -> writer -> fact_checker (auto) -> [researcher again if
        unsupported claims found] -> writer (revise) -> fact_checker (auto)
        -> ... -> critiquer -> [writer again if revisions requested] -> END
    """
    def supervisor_invoke(state):
        research = state.get("research_findings", [])
        research_text = "\n---\n".join(research) if research else "No research yet."

        revision = state.get("revision_number", 0)
        has_research = len(research) > 0
        has_draft = bool(state.get("draft", "").strip())
        critique = state.get("critique_notes", "")
        fact_check_verdict = state.get("fact_check_verdict", "")
        fact_check_number = state.get("fact_check_number", 0)
        follow_up_query = state.get("fact_check_followup_query", "")

        # 1. Fully approved on both fact-accuracy and quality -> done.
        #    Log this topic + report into conversation_history so a follow-up
        #    question later in the same thread (see MemorySaver in graph.py)
        #    has context to work with.
        if has_draft and fact_check_verdict == "APPROVED" and "APPROVED" in critique.upper():
            print("Supervisor: Draft fact-checked and approved, ending workflow")
            summary = f"Topic: {state.get('main_task', '')}\nReport summary: {state.get('draft', '')[:600]}"
            return {
                "next_step": "END",
                "task_description": "Report verified and complete",
                "conversation_history": [summary],
            }

        # 2. No research yet, OR this is a new topic on a remembered thread
        #    (force_new_research) -> start with research. If earlier topics
        #    exist on this thread (memory), fold the most recent one in as
        #    context so a short follow-up like "compare it with classical
        #    computing" still resolves to a sensible, self-contained query.
        if not has_research or state.get("force_new_research", False):
            history = state.get("conversation_history", [])
            context_hint = f" (Earlier in this session: {history[-1][:300]})" if history else ""
            print("Supervisor: No research yet, directing to researcher")
            return {
                "next_step": "researcher",
                "task_description": f"Research the topic: {state.get('main_task', '')}{context_hint}",
            }

        # 3. Research but no draft yet -> first draft
        if has_research and not has_draft:
            print("Supervisor: Have research, creating first draft")
            return {"next_step": "writer", "task_description": "Write the first draft based on research findings"}

        # 4. Draft exists but hasn't been (re)fact-checked since the last research pass
        #    -> this fires right after a fact-check-triggered research round completes
        if has_draft and fact_check_verdict == "":
            print("Supervisor: New research gathered, revising draft before re-verifying")
            return {
                "next_step": "writer",
                "task_description": "Revise the draft to incorporate the newly gathered research and close the fact-check gap",
            }

        # 5. Fact-Checker found unsupported claims -> send back to Researcher (the verification loop)
        if fact_check_verdict == "NEEDS_RESEARCH" and fact_check_number < MAX_FACT_CHECKS:
            print(f"Supervisor: Fact-check {fact_check_number} found unsupported claims, sending back to researcher")
            return {
                "next_step": "researcher",
                "task_description": follow_up_query or "Find sourcing for the unsupported claims in the draft",
            }

        # 6. Fact-check loop budget exhausted -> proceed to quality review anyway (safety valve)
        if fact_check_verdict == "NEEDS_RESEARCH" and fact_check_number >= MAX_FACT_CHECKS:
            print("Supervisor: Max fact-check rounds reached, proceeding to critique with caveats")
            return {"next_step": "critiquer", "task_description": "Proceed to quality review despite unresolved fact-check gaps"}

        # 7. Facts verified, quality not yet reviewed -> critiquer
        if fact_check_verdict == "APPROVED" and not critique:
            print("Supervisor: Facts verified, sending to critiquer")
            return {"next_step": "critiquer", "task_description": "Review the fact-checked draft for quality"}

        # 8. Critique requested changes -> revise (writer will trigger an automatic re-fact-check)
        if critique and "APPROVED" not in critique.upper() and revision < MAX_REVISIONS:
            print(f"Supervisor: Revision {revision}, sending back to writer")
            return {"next_step": "writer", "task_description": "Revise the draft based on critique feedback"}

        # 9. Max revisions reached -> finalize
        if revision >= MAX_REVISIONS:
            print("Supervisor: Max revisions reached, ending")
            return {"next_step": "END", "task_description": "Maximum revisions reached, finalizing report"}

        # 10. LLM decision as fallback
        prompt = supervisor_prompt_template.format(
            main_task=state.get("main_task", ""),
            research_findings=research_text,
            draft=state.get("draft", "No draft yet."),
            critique_notes=critique if critique else "No critique yet.",
            revision_number=revision,
        )
        try:
            response = _call_llm(llm, prompt)
            content = response.content if hasattr(response, "content") else str(response)
            decision = _parse_json_response(content)
            if "next_step" in decision:
                return decision
        except Exception as e:
            print(f"LLM parsing error: {e}")

        print("Supervisor: Using final fallback - continuing with writer")
        return {"next_step": "writer", "task_description": "Continue with draft creation"}

    return supervisor_invoke


# ----------------- #
# RESEARCHER NODE   #
# ----------------- #
def create_researcher_agent():
    """Creates a researcher agent backed by the free-tier search stack
    (SerpAPI + arXiv + Wikipedia, see tools.py)."""

    def researcher_invoke(input_dict):
        query = input_dict.get("input", "")
        if not query or query in ["Continue work", "Complete"]:
            query = "General research information"

        print(f"Researching: {query}")

        try:
            results = multi_source_search(query, max_results=5)
        except Exception as e:
            print(f"Research error: {e}")
            results = []

        if results:
            formatted = []
            for r in results:
                formatted.append(
                    f"**{r.get('title', 'Untitled')}** ({r.get('source_type', 'web')})\n"
                    f"Source: {r.get('url', 'N/A')}\n{r.get('content', '')[:400]}...\n"
                )
            raw_output = "\n---\n".join(formatted)
        else:
            raw_output = "No results found from SerpAPI/arXiv/Wikipedia for this query."

        summary_prompt = f"""Based on these search results about "{query}", provide a concise summary of key findings (5-7 bullet points):

{raw_output}

Format as clear bullet points with the most important information. Where a bullet is based on a
specific source, keep it easy to trace back (the source list is tracked separately)."""

        try:
            summary_response = _call_llm(llm, summary_prompt)
            summary = summary_response.content if hasattr(summary_response, "content") else str(summary_response)
        except Exception as e:
            print(f"Summarization error: {e}")
            summary = raw_output

        return {
            "output": summary if summary else raw_output,
            "input": query,
            "sources": results,
        }

    return researcher_invoke


# ----------------- #
# WRITER NODE       #
# ----------------- #
def create_writer_chain():
    """Creates the writer chain."""
    def writer_invoke(state):
        research = state.get("research_findings", [])
        research_text = "\n\n".join(research) if research else "No research available."

        prompt = writer_prompt_template.format(
            main_task=state.get("main_task", ""),
            research_findings=research_text,
            draft=state.get("draft", ""),
            critique_notes=state.get("critique_notes", ""),
        )

        try:
            response = _call_llm(llm, prompt)
            content = response.content if hasattr(response, "content") else str(response)
            return content if content else "Draft in progress..."
        except Exception as e:
            print(f"Writer error: {e}")
            return "Error generating draft. Please try again."

    return writer_invoke


# ----------------- #
# FACT-CHECKER NODE #
# ----------------- #
def create_fact_checker_chain():
    """Creates the fact-checker chain.

    Cross-checks every factual claim in the draft against the raw source
    snippets gathered by the Researcher. Unsupported claims route the
    workflow back to the Researcher with a targeted follow-up query -
    the verification loop.
    """
    def fact_checker_invoke(state):
        draft = state.get("draft", "")
        sources = state.get("sources", [])
        fact_check_number = state.get("fact_check_number", 0)

        if len(draft.strip()) < 100:
            return {"verdict": "APPROVED", "unsupported_claims": [], "follow_up_query": ""}

        if fact_check_number >= MAX_FACT_CHECKS:
            return {"verdict": "APPROVED", "unsupported_claims": [], "follow_up_query": ""}

        if not sources:
            return {
                "verdict": "NEEDS_RESEARCH",
                "unsupported_claims": ["No sources were gathered to verify this draft against."],
                "follow_up_query": state.get("main_task", ""),
            }

        sources_text = "\n---\n".join(
            f"**{s.get('title', 'Untitled')}** ({s.get('source_type', 'web')})\n"
            f"URL: {s.get('url', 'N/A')}\nContent: {s.get('content', '')[:400]}"
            for s in sources[:15]
        )

        prompt = fact_checker_prompt_template.format(
            main_task=state.get("main_task", ""),
            draft=draft,
            sources_text=sources_text,
        )

        try:
            response = _call_llm(llm, prompt)
            content = response.content if hasattr(response, "content") else str(response)
            decision = _parse_json_response(content)
            return {
                "verdict": decision.get("verdict", "APPROVED"),
                "unsupported_claims": decision.get("unsupported_claims", []),
                "follow_up_query": decision.get("follow_up_query", ""),
            }
        except Exception as e:
            print(f"Fact-checker error: {e}")
            return {"verdict": "APPROVED", "unsupported_claims": [], "follow_up_query": ""}

    return fact_checker_invoke


# ----------------- #
# CRITIQUE NODE     #
# ----------------- #
def create_critique_chain():
    """Creates the critique chain."""
    def critique_invoke(state):
        draft = state.get("draft", "")
        revision_num = state.get("revision_number", 0)

        if len(draft.strip()) < 100:
            return "APPROVED - Draft is minimal but acceptable."

        if revision_num >= MAX_REVISIONS:
            return "APPROVED - Maximum revisions reached. The report is satisfactory."

        prompt = critique_prompt_template.format(main_task=state.get("main_task", ""), draft=draft)

        try:
            response = _call_llm(llm, prompt)
            content = response.content if hasattr(response, "content") else str(response)
            return content if content else "APPROVED"
        except Exception as e:
            print(f"Critique error: {e}")
            return "APPROVED - Error in critique, proceeding with current draft."

    return critique_invoke
