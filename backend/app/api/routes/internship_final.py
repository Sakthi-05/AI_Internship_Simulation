"""Owner-only final assessment and PDF."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_student
from app.services import internship_final as final

router = APIRouter(prefix="/api/internships-v2/workspaces/{workspace_id}/final", tags=["Final internship assessment"])


@router.get("")
def status(workspace_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return final.get_final(db, student, workspace_id)


@router.post("")
async def generate(workspace_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student)):
    return await final.generate(db, student, workspace_id)


@router.get("/pdf")
def pdf(workspace_id: UUID, db: Session = Depends(get_db), student: str = Depends(require_student),
        format: Literal["performance", "published"] = "performance"):
    published = format == "published"
    report_id, content = final.download(db, student, workspace_id, published=published)
    suffix = "-published" if published else ""
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="internship-{report_id}{suffix}.pdf"',
        "Cache-Control": "private, no-store",
    })
