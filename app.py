# app.py

import streamlit as st
import os
import uuid
from dotenv import load_dotenv
from graph import app
import time

# Load environment variables
load_dotenv()

# --- Page Configuration ---
st.set_page_config(
    page_title="Multi-Agent Research Assistant 🤖",
    page_icon="🧠",
    layout="wide"
)

# --- Check for API Keys ---
def check_api_keys():
    """Check if required API keys are present."""
    together_key = os.environ.get("TOGETHER_API_KEY")
    serpapi_key = os.environ.get("SERPAPI_API_KEY")

    if not together_key:
        st.error("🚨 TOGETHER_API_KEY not found! Please set it in your .env file.")
        return False

    if not serpapi_key:
        st.info("ℹ️ SERPAPI_API_KEY not set — web search will be skipped, but arXiv + Wikipedia still work.")
    else:
        st.success("✅ API keys loaded successfully.")
    return True

# --- Header ---
st.title("Multi-Agent Research Assistant 🤖🧠")
st.markdown("""
Welcome to your intelligent research assistant!
Enter a research topic, and a team of AI agents will collaborate to produce a fact-checked report.
This session remembers earlier topics, so you can ask follow-ups like *"compare it with classical computing"*.

**Agent Team:**
- 🎯 **Supervisor**: Manages the workflow and coordinates tasks
- 🔍 **Researcher**: Gathers information from SerpAPI, arXiv, and Wikipedia (free tier)
- ✍️ **Writer**: Creates and revises the research report
- ✅ **Fact-Checker**: Verifies every claim against the original sources, looping back to the Researcher when a claim is unsupported
- 🔎 **Critiquer**: Reviews drafts for quality and provides feedback
""")

st.divider()


# --- Check API Keys ---
if not check_api_keys():
    st.stop()

# --- Thread ID for LangGraph memory (persists across topics in this session) ---
if "thread_id" not in st.session_state:
    st.session_state.thread_id = str(uuid.uuid4())

# --- Main Application ---
st.header("🚀 Start Your Research")

# User input
topic = st.text_input(
    "Enter your research topic:",
    placeholder="e.g., Impact of quantum computing on cybersecurity",
    key="topic_input"
)

# Sidebar configuration
with st.sidebar:
    st.header("⚙️ Configuration")
    max_iterations = st.slider(
        "Max Workflow Iterations",
        min_value=5,
        max_value=25,
        value=15,
        help="Maximum number of agent interactions"
    )
    
    st.divider()
    st.subheader("📋 How it works")
    st.markdown("""
    1. **Supervisor** analyzes the task
    2. **Researcher** gathers information
    3. **Writer** creates a draft
    4. **Fact-Checker** verifies every claim against sources (loops back to Researcher if unsupported)
    5. **Critiquer** reviews quality
    6. Loop continues until approved
    """)

    st.divider()
    if st.button("🆕 New Conversation (forget context)", use_container_width=True):
        st.session_state.thread_id = str(uuid.uuid4())
        st.rerun()
    st.caption(f"Thread: `{st.session_state.thread_id[:8]}…` — follow-up topics in this thread remember earlier research.")

# Start button
if st.button("🚀 Start Research", type="primary", use_container_width=True):
    if not topic:
        st.error("⚠️ Please enter a research topic.")
    else:
        # Has this thread already produced a report? If so this is a follow-up
        # turn: reset the per-report fields but force a fresh research pass
        # (see graph.py's force_new_research) while keeping accumulated
        # research_findings/sources/conversation_history for memory.
        existing_state = app.get_state({"configurable": {"thread_id": st.session_state.thread_id}}).values
        is_followup = bool(existing_state.get("conversation_history"))

        initial_state = {
            "main_task": topic,
            "draft": "",
            "critique_notes": "",
            "fact_check_verdict": "",
            "fact_check_notes": "",
            "fact_check_number": 0,
            "fact_check_followup_query": "",
            "revision_number": 0,
            "next_step": "",
            "current_sub_task": "",
            "force_new_research": is_followup,
        }
        if not is_followup:
            initial_state.update({"research_findings": [], "sources": [], "conversation_history": []})

        # Configuration - thread_id ties this run to the MemorySaver checkpoint
        # so a later topic entered in the same session remembers this one.
        config = {
            "recursion_limit": max_iterations,
            "configurable": {"thread_id": st.session_state.thread_id},
        }

        st.info("🤖 Agents are starting their work...")

        # Create containers for live updates
        progress_bar = st.progress(0)
        status_placeholder = st.empty()

        # Container for step-by-step progress
        progress_container = st.container()

        step_count = 0

        try:
            # Stream the graph execution
            with progress_container:
                st.subheader("🔄 Agent Activity Log")
                
                for step in app.stream(initial_state, config=config):
                    step_count += 1
                    progress_bar.progress(min(step_count / max_iterations, 1.0))
                    
                    # Get node name and output. Note: `node_output` is only the
                    # partial dict that node returned, not the full merged
                    # state - use app.get_state(config) after the loop for that.
                    node_name = list(step.keys())[0]
                    node_output = step[node_name]

                    # Display node output with expandable previews
                    with st.container():
                        col1, col2 = st.columns([3, 1])
                        
                        with col1:
                            st.markdown(f"### 🤖 Agent: `{node_name.upper()}`")
                        
                        with col2:
                            st.caption(f"Step {step_count}")
                        
                        if node_name == "supervisor":
                            next_step = node_output.get('next_step', 'N/A')
                            task = node_output.get('current_sub_task', 'N/A')
                            st.markdown(f"**Decision:** {next_step}")
                            st.markdown(f"**Task:** {task}")
                        
                        elif node_name == "researcher":
                            findings = node_output.get('research_findings', [])
                            if findings:
                                latest = findings[-1]
                                st.success("✓ Research completed")
                                
                                # Preview with "Show More" button
                                preview_length = 300
                                if len(latest) > preview_length:
                                    st.markdown("**Research Preview:**")
                                    st.info(latest[:preview_length] + "...")
                                    
                                    # Unique key for each expander
                                    with st.expander(f"📖 Show Full Research (Step {step_count})"):
                                        st.markdown(latest)
                                else:
                                    st.markdown("**Research:**")
                                    st.info(latest)
                        
                        elif node_name == "writer":
                            draft = node_output.get('draft', '')
                            revision = node_output.get('revision_number', 0)
                            st.success(f"✓ Draft {revision} generated ({len(draft)} chars)")
                            
                            # Preview with "Show More" button
                            preview_length = 400
                            if len(draft) > preview_length:
                                st.markdown("**Draft Preview:**")
                                st.info(draft[:preview_length] + "...")
                                
                                # Unique key for each expander
                                with st.expander(f"📖 Show Full Draft (Step {step_count})"):
                                    st.markdown(draft)
                            else:
                                st.markdown("**Draft:**")
                                st.info(draft)

                        elif node_name == "fact_checker":
                            verdict = node_output.get('fact_check_verdict', '')
                            notes = node_output.get('fact_check_notes', '')
                            if verdict == "APPROVED":
                                st.success("✅ All claims verified against sources")
                            else:
                                st.warning("🔁 Unsupported claim found — looping back to Researcher")
                            st.markdown("**Fact-Check Notes:**")
                            st.info(notes)

                        elif node_name == "critiquer":
                            critique = node_output.get('critique_notes', '')
                            if "APPROVED" in critique.upper():
                                st.success("✅ Draft APPROVED!")
                            else:
                                st.warning("📝 Revisions requested")
                            
                            # Preview with "Show More" button
                            preview_length = 300
                            if len(critique) > preview_length:
                                st.markdown("**Critique Preview:**")
                                st.info(critique[:preview_length] + "...")
                                
                                # Unique key for each expander
                                with st.expander(f"📖 Show Full Critique (Step {step_count})"):
                                    st.markdown(critique)
                            else:
                                st.markdown("**Critique:**")
                                st.info(critique)
                        
                        st.divider()
                    
                    time.sleep(0.3)
            
            # Update status when done
            status_placeholder.success("✅ Research Complete!")
            progress_bar.progress(1.0)
            final_state = app.get_state(config).values

        except Exception as e:
            status_placeholder.error("❌ Error occurred")
            st.error(f"An error occurred: {str(e)}")
            st.exception(e)
            final_state = app.get_state(config).values if step_count > 0 else None

        # Display final report
        st.divider()

        final_draft = final_state.get("draft", "") if final_state else ""

        if final_draft and len(final_draft.strip()) > 50:
            st.header("📄 Final Research Report")
            
            # Display report in a nice container
            with st.container():
                st.markdown(final_draft)
            
            st.divider()
            
            # Display metadata
            col1, col2 = st.columns(2)
            
            with col1:
                st.subheader("📊 Report Statistics")
                revision_count = final_state.get("revision_number", 0) if isinstance(final_state, dict) else 0
                research_count = len(final_state.get("research_findings", [])) if isinstance(final_state, dict) else 0
                word_count = len(final_draft.split())
                
                st.metric("Revisions", revision_count)
                st.metric("Research Sources", research_count)
                st.metric("Word Count", word_count)
                st.metric("Character Count", len(final_draft))
            
            with col2:
                st.subheader("🔍 Research Findings")
                if final_state.get("research_findings"):
                    with st.expander("View all research data", expanded=False):
                        for idx, finding in enumerate(final_state.get("research_findings", []), 1):
                            st.markdown(f"**Finding {idx}:**")
                            st.write(finding)
                            if idx < len(final_state.get("research_findings", [])):
                                st.divider()
                else:
                    st.info("No research findings available")

            st.divider()
            st.subheader("📚 Sources (clickable citations)")
            sources = final_state.get("sources", [])
            if sources:
                for s in sources:
                    st.markdown(f"- [{s.get('title', 'Untitled')}]({s.get('url', '#')}) — _{s.get('source_type', 'web')}_")
            else:
                st.info("No sources recorded for this report.")

            fact_check_notes = final_state.get("fact_check_notes", "")
            if fact_check_notes:
                st.caption(f"Fact-check status: {fact_check_notes}")

            # Download button
            st.download_button(
                label="📥 Download Report",
                data=final_draft,
                file_name=f"research_report_{topic.replace(' ', '_')}.txt",
                mime="text/plain",
                use_container_width=True
            )
        else:
            st.error("❌ No report was generated. Please try again.")
            if final_state:
                with st.expander("🔍 Debug: View Final State"):
                    st.json(final_state)

# Footer
st.divider()
st.markdown("""
<div style='text-align: center; color: gray;'>
    <p>Powered by LangChain, LangGraph, Together AI, SerpAPI, arXiv & Wikipedia</p>
</div>
""", unsafe_allow_html=True)