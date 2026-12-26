"""
AI Workflow Simulation Engine — backend entrypoint.

Phase 1: DB schema, generators, Kanban/task REST APIs.
Phase 2: (frontend, separate app).
Phase 3: AI Project Manager + AI Teammates chat, WebSockets, Dynamic
Events Engine, Stateful Workflow rules, Meetings, Notifications,
Activity Log, Timeline, and a real APScheduler background job.
"""
import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    activity, assessments, auth, baseline, chat, companies, events, generate, internship_defence, internship_final,
    internship_admin, internship_submissions, internship_timing, internship_workplace, internships, meetings,
    notifications, projects, reviews, simulation, sprints, stack_first_onboarding, students, submissions, tasks, team, technical_onboarding, technology_stacks,
    timeline, ws, intelligence, admin,
)
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.agents.specialists.technical_review_agent import create_technical_review_orchestrator
from app.agents.specialists.competency_agent import register_competency_agent
from app.agents.specialists.adaptation_agent import register_adaptation_agent
from app.agents.specialists.career_insights_agent import register_career_insights_agent
from app.agents.specialists.manager_agent import register_manager_agent
from app.services.manager_progress import check_active_progress
from app.services.scheduler_jobs import check_high_stress_projects, send_proactive_workplace_messages

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


def reconcile_baseline_deadlines():
    from app.core.database import SessionLocal
    from app.services.baseline_lifecycle import reconcile_pending
    from app.services.internship_defence import expire_due

    with SessionLocal() as db:
        reconcile_pending(db)
        expire_due(db)


def reconcile_internship_timing():
    from sqlalchemy import select
    from app.core.database import SessionLocal
    from app.models import InternshipWorkspace, User
    from app.services.internship_timing import reconcile_workplace

    with SessionLocal() as db:
        workspace_ids = db.scalars(select(InternshipWorkspace.id).where(
            InternshipWorkspace.status == "active")).all()
        db.rollback()
        for workspace_id in workspace_ids:
            student = db.scalar(select(User.student_id).join(
                InternshipWorkspace, InternshipWorkspace.student_id == User.student_id,
            ).where(InternshipWorkspace.id == workspace_id).with_for_update(of=User, skip_locked=True))
            if student:
                reconcile_workplace(db, db.get(InternshipWorkspace, workspace_id), enqueue=True)
            db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler.add_job(check_high_stress_projects, "interval", seconds=60, id="high_stress_checkin")
    scheduler.add_job(send_proactive_workplace_messages, "interval", seconds=90, id="proactive_workplace_chat")
    scheduler.add_job(reconcile_baseline_deadlines, "interval", seconds=30, id="baseline_expiry", max_instances=1)
    scheduler.add_job(reconcile_internship_timing, "interval", seconds=60, id="internship_timing", max_instances=1)
    scheduler.add_job(check_active_progress, "interval", seconds=30, id="manager_progress", max_instances=1)
    scheduler.start()
    logger.info("Application startup complete")
    yield
    scheduler.shutdown(wait=False)
    logger.info("Application shutdown complete")


app = FastAPI(
    title="AI Workflow Simulation Engine",
    description=(
        "Simulates a real software company internship: generates a company, "
        "project, sprints, and tasks, then drives task/Kanban state, AI "
        "manager/teammate chat, dynamic events, meetings, and notifications "
        "through a persistent PostgreSQL-backed workflow."
    ),
    version="0.3.0-phase3",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# The registry and agent instance are application-owned. Request-scoped DB and
# provider dependencies are bound only for the duration of each review call.
app.state.agent_orchestrator = create_technical_review_orchestrator()
register_competency_agent(app.state.agent_orchestrator.registry)
register_manager_agent(app.state.agent_orchestrator.registry)
register_career_insights_agent(app.state.agent_orchestrator.registry)
register_adaptation_agent(app.state.agent_orchestrator.registry,
                          orchestrator=app.state.agent_orchestrator)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_origin_regex=None if settings.ENVIRONMENT.lower() == "production" else settings.CORS_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
)

# Register exception handlers
register_exception_handlers(app)

app.include_router(auth.router)
app.include_router(students.router)
app.include_router(technical_onboarding.router)
app.include_router(stack_first_onboarding.router)
app.include_router(technology_stacks.router)
app.include_router(assessments.router)
app.include_router(baseline.router)
app.include_router(internships.router)
app.include_router(internship_submissions.router)
app.include_router(internship_workplace.router)
app.include_router(internship_defence.router)
app.include_router(internship_final.router)
app.include_router(internship_timing.router)
app.include_router(internship_admin.router)
app.include_router(generate.router)
app.include_router(companies.router)
app.include_router(projects.router)
app.include_router(sprints.router)
app.include_router(tasks.router)
app.include_router(simulation.router)
app.include_router(chat.router)
app.include_router(team.router)
app.include_router(notifications.router)
app.include_router(events.router)
app.include_router(activity.router)
app.include_router(meetings.router)
app.include_router(timeline.router)
app.include_router(submissions.router)
app.include_router(reviews.router)
app.include_router(ws.router)
app.include_router(intelligence.router)
app.include_router(admin.router)


@app.get("/health", tags=["System"])
def health_check():
    return {"status": "ok", "environment": settings.ENVIRONMENT}
