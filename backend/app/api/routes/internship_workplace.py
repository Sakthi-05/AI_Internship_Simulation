"""Authenticated Phase 4 workplace endpoints under internships-v2."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_student
from app.services import internship_workplace_chat as chat, internship_workplace_events as events, internship_workplace_responses as responses
from app.services.internship_submission_evidence import ZIP_BYTES, archive_evidence, document_evidence
from app.services.internship_workspace import owned_workspace

router = APIRouter(prefix="/api/internships-v2/workspaces/{workspace_id}/workplace", tags=["Phase 4 — Workplace"])


class TextResponse(BaseModel):
    request_id: UUID
    text: str = Field(min_length=1, max_length=100_000)


@router.get("/chat")
def get_chat(workspace_id: UUID, slot_id: UUID | None = None,
             db: Session = Depends(get_db), student: str = Depends(require_student)):
    return chat.chat_state(db, student, workspace_id, slot_id)


@router.post("/chat")
async def send_chat(workspace_id: UUID, payload: chat.ChatRequest, retry: bool = False,
                    db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await chat.send_chat(db, student, workspace_id, payload, retry=retry)


@router.get("/events")
def event_inbox(workspace_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return events.list_events(db, student, workspace_id)


@router.get("/notifications")
def workplace_notifications(workspace_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return events.pending_notifications(db, student, workspace_id)


@router.post("/events/prepare")
async def prepare_event(workspace_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await events.prepare_event(db, student, workspace_id)


@router.post("/events/{event_id}/retry")
async def retry_event(workspace_id: UUID, event_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await events.prepare_event(db, student, workspace_id, retry_id=event_id)


@router.post("/events/{event_id}/acknowledge")
def acknowledge(workspace_id: UUID, event_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return responses.acknowledge(db, student, workspace_id, event_id)


@router.get("/events/{event_id}/responses")
def response_history(workspace_id: UUID, event_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return responses.response_history(db, student, workspace_id, event_id)


@router.post("/events/{event_id}/responses/text")
def submit_text(workspace_id: UUID, event_id: UUID, payload: TextResponse,
                db: Session = Depends(get_db), student: str = Depends(require_student)):
    owned_workspace(db, student, workspace_id)
    event = events.owned_event(db, workspace_id, event_id)
    mode = "document" if event.mode == "technical_change" else "written"
    if mode == "written" and len(payload.text) > 6000:
        raise HTTPException(422, {"code": "WORKPLACE_RESPONSE_TOO_LONG"})
    return responses.submit_response(db, student, workspace_id, event_id, payload.request_id, document_evidence(payload.text), mode)


@router.post("/events/{event_id}/responses/zip")
async def submit_zip(workspace_id: UUID, event_id: UUID, request_id: UUID, request: Request,
                     db: Session = Depends(get_db), student: str = Depends(require_student)):
    owned_workspace(db, student, workspace_id)
    event = events.owned_event(db, workspace_id, event_id)
    if event.mode != "technical_change" or event.specification["change"]["format"] != "zip":
        raise HTTPException(409, {"code": "WORKPLACE_RESPONSE_FORMAT_MISMATCH"})
    db.commit()
    if request.headers.get("content-type", "").split(";")[0] != "application/zip":
        raise HTTPException(415, {"code": "ZIP_CONTENT_TYPE_REQUIRED"})
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > ZIP_BYTES:
            raise HTTPException(413, {"code": "ZIP_TOO_LARGE"})
        data.extend(chunk)
    return responses.submit_response(db, student, workspace_id, event_id, request_id, archive_evidence(bytes(data)), "zip")


@router.post("/events/{event_id}/responses/{response_id}/evaluate")
async def evaluate_response(workspace_id: UUID, event_id: UUID, response_id: UUID, retry: bool = False,
                            db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await responses.evaluate_response(db, student, workspace_id, event_id, response_id, retry=retry)
