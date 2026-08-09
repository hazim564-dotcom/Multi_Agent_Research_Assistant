# backend/routers/research.py

import asyncio
import json
import queue
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

import graph
from backend import models, schemas
from backend.database import SessionLocal, get_db
from backend.deps import get_current_user
from backend.events import event_bus
from backend.security import decode_access_token

router = APIRouter(prefix="/research", tags=["research"])

AGENT_LABELS = {
    "supervisor": "Supervisor thinking...",
    "researcher": "Researcher searching...",
    "writer": "Writer drafting...",
    "fact_checker": "Fact-Checker verifying claims...",
    "critiquer": "Critiquer reviewing quality...",
}


def _run_research_job(session_id: str, topic: str, thread_id: str) -> None:
    """Runs the LangGraph workflow to completion, publishing a live status
    event after every node so the WebSocket can relay it to the frontend.
    Executed in a worker thread via asyncio.to_thread (LangGraph's .stream()
    here is a blocking call - it makes real LLM/search requests)."""
    db = SessionLocal()
    try:
        config = {"recursion_limit": 25, "configurable": {"thread_id": thread_id}}

        existing = graph.app.get_state(config).values
        is_followup = bool(existing.get("conversation_history"))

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

        for step in graph.app.stream(initial_state, config=config):
            node_name = next(iter(step))
            node_output = step[node_name]
            event_bus.publish(session_id, {
                "type": "agent_step",
                "node": node_name,
                "label": AGENT_LABELS.get(node_name, node_name),
                "detail": {
                    "next_step": node_output.get("next_step"),
                    "task": node_output.get("current_sub_task"),
                    "fact_check_verdict": node_output.get("fact_check_verdict"),
                    "critique_notes": (node_output.get("critique_notes") or "")[:300],
                },
            })

        final_state = graph.app.get_state(config).values

        session = db.query(models.ResearchSession).filter(models.ResearchSession.id == session_id).first()
        if session:
            session.status = "completed"
            session.draft = final_state.get("draft", "")
            session.sources = final_state.get("sources", [])
            session.fact_check_notes = final_state.get("fact_check_notes", "")
            session.critique_notes = final_state.get("critique_notes", "")
            session.revision_number = final_state.get("revision_number", 0)
            session.completed_at = datetime.now(timezone.utc)
            db.add(session)
            db.commit()

        event_bus.publish(session_id, {
            "type": "done",
            "report": final_state.get("draft", ""),
            "sources": final_state.get("sources", []),
        })
    except Exception as e:
        db.rollback()
        session = db.query(models.ResearchSession).filter(models.ResearchSession.id == session_id).first()
        if session:
            session.status = "failed"
            session.error = str(e)
            db.add(session)
            db.commit()
        event_bus.publish(session_id, {"type": "error", "message": str(e)})
    finally:
        db.close()
        event_bus.close(session_id)


@router.post("", response_model=schemas.ResearchSessionOut, status_code=202)
async def start_research(
    payload: schemas.ResearchRequest,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    thread_id = payload.conversation_id or str(uuid.uuid4())

    session = models.ResearchSession(
        user_id=current_user.id,
        thread_id=thread_id,
        topic=payload.topic,
        status="running",
        sources=[],
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    # Fire-and-forget: the client tracks progress over the WebSocket below.
    asyncio.create_task(asyncio.to_thread(_run_research_job, session.id, payload.topic, thread_id))

    return session


@router.get("/{session_id}", response_model=schemas.ResearchSessionOut)
def get_research_session(
    session_id: str,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = (
        db.query(models.ResearchSession)
        .filter(models.ResearchSession.id == session_id, models.ResearchSession.user_id == current_user.id)
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Research session not found")
    return session


@router.websocket("/ws/{session_id}")
async def research_status_ws(websocket: WebSocket, session_id: str, token: str):
    """Live agent status feed. Browsers can't set custom headers on a
    WebSocket handshake, so the JWT is passed as a query param instead:
    `/research/ws/{session_id}?token=...`."""
    user_id = decode_access_token(token)
    if not user_id:
        await websocket.close(code=4401)
        return

    db = SessionLocal()
    session = (
        db.query(models.ResearchSession)
        .filter(models.ResearchSession.id == session_id, models.ResearchSession.user_id == user_id)
        .first()
    )
    db.close()
    if not session:
        await websocket.close(code=4404)
        return

    await websocket.accept()

    # The job may have already finished before the client connected (e.g. a
    # page refresh) - the event queue for it is gone, so replay the
    # persisted result once instead of hanging on a queue nothing will ever
    # publish to again.
    if session.status in ("completed", "failed"):
        if session.status == "completed":
            await websocket.send_text(json.dumps({"type": "done", "report": session.draft, "sources": session.sources}))
        else:
            await websocket.send_text(json.dumps({"type": "error", "message": session.error or "Research failed"}))
        await websocket.close()
        return

    try:
        while True:
            try:
                event = await asyncio.to_thread(event_bus.get_blocking, session_id, 30.0)
            except queue.Empty:
                await websocket.send_text(json.dumps({"type": "ping"}))
                continue

            if event is None:
                await websocket.send_text(json.dumps({"type": "closed"}))
                break

            await websocket.send_text(json.dumps(event))
            if event.get("type") in ("done", "error"):
                break
    except WebSocketDisconnect:
        pass
    finally:
        try:
            await websocket.close()
        except RuntimeError:
            pass  # already closed
