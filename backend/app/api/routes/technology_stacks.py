"""Authenticated catalogue and candidate validation endpoints."""

from fastapi import APIRouter, Depends, HTTPException

from app.core.security import CurrentUser, get_current_user
from app.schemas.technical_catalogue import SelfRatingLevel
from app.schemas.technology_stacks import (
    RoleTechnologies, RoleTemplates, StackPreferences, StackRecommendations,
    StackValidationRequest, StackValidationResponse,
)
from app.services.technical_skill_catalogue import SELF_RATING_SCALE
from app.services.technology_catalogue import (
    TECHNOLOGY_CATALOGUE_VERSION, domain_id_for_role, technologies_for_role, templates_for_role,
)
from app.services.technology_stack_service import recommend_stacks, technology_view, template_view
from app.services.technology_stack_validation import RecoverableStackReviewError, validate_stack


router = APIRouter(prefix="/api/technical-catalogue", tags=["Module 1 — Technology stacks"])


def _require_role(role_id: str) -> None:
    if domain_id_for_role(role_id) is None:
        raise HTTPException(404, "Unknown internship role")


@router.get("/roles/{role_id}/technologies", response_model=RoleTechnologies)
def role_technologies(role_id: str, user: CurrentUser = Depends(get_current_user)):
    _require_role(role_id)
    return RoleTechnologies(
        technology_catalogue_version=TECHNOLOGY_CATALOGUE_VERSION,
        role_id=role_id,
        technologies=[technology_view(item) for item in technologies_for_role(role_id)],
        self_rating_scale=[SelfRatingLevel(value=value, description=label) for value, label in SELF_RATING_SCALE],
    )


@router.get("/roles/{role_id}/recommended-stacks", response_model=RoleTemplates)
def role_templates(role_id: str, user: CurrentUser = Depends(get_current_user)):
    _require_role(role_id)
    return RoleTemplates(
        technology_catalogue_version=TECHNOLOGY_CATALOGUE_VERSION,
        role_id=role_id,
        stacks=[template_view(item) for item in templates_for_role(role_id)],
    )


@router.post("/stack-recommendations", response_model=StackRecommendations)
def stack_recommendations(payload: StackPreferences, user: CurrentUser = Depends(get_current_user)):
    return recommend_stacks(payload)


@router.post("/validate-stack", response_model=StackValidationResponse)
async def validate_stack_candidate(payload: StackValidationRequest, user: CurrentUser = Depends(get_current_user)):
    try:
        return await validate_stack(payload)
    except RecoverableStackReviewError as exc:
        raise HTTPException(503, detail={"code": exc.state.value, "message": str(exc), "retryable": True}) from exc
