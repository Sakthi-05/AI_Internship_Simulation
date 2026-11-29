from app.models.company import Company  # noqa: F401
from app.models.manager import Manager  # noqa: F401
from app.models.project import Project  # noqa: F401
from app.models.sprint import Sprint  # noqa: F401
from app.models.task import Task, TaskDependency  # noqa: F401
from app.models.team_member import TeamMember  # noqa: F401
from app.models.message import Message  # noqa: F401
from app.models.notification import Notification  # noqa: F401
from app.models.event import Event  # noqa: F401
from app.models.activity_log import ActivityLog  # noqa: F401
from app.models.project_state import ProjectState  # noqa: F401
from app.models.meeting import MeetingSchedule, SprintReview  # noqa: F401
from app.models.submission import Submission, SubmissionVersion, AIReview, ReviewHistory  # noqa: F401
from app.models.simulation import Simulation, Scenario, ScenarioTask, WorkflowEvent  # noqa: F401
from app.models.task_path import SimulationTaskPath  # noqa: F401
from app.models.simulation_interaction import SimulationInteraction  # noqa: F401
from app.models.intelligence import StudentProfile, InteractionEvaluation, FeedbackReport, ReadinessSnapshot, EarlyWarningAlert, Certificate  # noqa: F401
from app.models.user import User  # noqa: F401
from app.models.assessment import (  # noqa: F401
    AssessmentAnswer,
    AssessmentAttempt,
    AssessmentQuestion,
    Skill,
    StudentSkill,
)
from app.models.technical_domain_rating import StudentTechnicalTechnologyRating  # noqa: F401
from app.models.technical_profile import (  # noqa: F401
    ApplicableSkillSnapshot,
    ApplicableSkillSnapshotEntry,
    ConfirmedTechnologyStack,
    TechnicalAdditionalInput,
    TechnicalProfileRevision,
    TechnicalSkillRating,
    TechnicalTechnologyPreference,
    TechnologyStackCandidate,
    TechnologyStackValidation,
)
from app.models.soft_skill import SoftSkillEvidence  # noqa: F401
from app.models.criteria_version import AcceptanceCriteriaVersion  # noqa: F401
from app.models.company_template import CompanyTemplate  # noqa: F401
from app.models.internship_blueprint import InternshipBlueprint  # noqa: F401
from app.models.internship_workspace import InternshipProgressionEvent, InternshipSlot, InternshipSprint, InternshipWorkspace  # noqa: F401
from app.models.internship_artifact import InternshipArtifact, InternshipArtifactVersion  # noqa: F401
from app.models.internship_task import InternshipTaskOperation, InternshipTaskSpec  # noqa: F401
from app.models.internship_submission import InternshipEvaluation, InternshipSubmission, InternshipSubmissionDraft  # noqa: F401
from app.models.internship_defence import InternshipDefence  # noqa: F401
from app.models.internship_final import InternshipFinal  # noqa: F401
from app.models.internship_timing import InternshipAdminAction, InternshipAIRequest, InternshipClockEvent, StudentSuspension
from app.models.internship_workplace import WorkplaceAgent, WorkplaceEvent, WorkplaceEvidence, WorkplaceMessage, WorkplaceResponse  # noqa: F401
