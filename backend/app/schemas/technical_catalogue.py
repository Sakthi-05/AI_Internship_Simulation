"""Public response contract for the canonical internship catalogue."""

from pydantic import BaseModel, ConfigDict

from app.services.technical_skill_catalogue import SkillImportance, SkillSource


class CatalogueEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    active: bool
    display_order: int


class CatalogueDomain(CatalogueEntry):
    role_ids: list[str]


class CatalogueRole(CatalogueEntry):
    domain_id: str


class TechnicalCatalogueResponse(BaseModel):
    catalogue_version: str
    domains: list[CatalogueDomain]
    roles: list[CatalogueRole]


class CatalogueSkill(CatalogueEntry):
    role_id: str
    source: SkillSource
    importance: SkillImportance
    assessment_weight: int


class SelfRatingLevel(BaseModel):
    value: int
    description: str


class RoleSkillsResponse(BaseModel):
    skill_catalogue_version: str
    role_id: str
    skills: list[CatalogueSkill]
    importance_weights: dict[SkillImportance, int]
    self_rating_scale: list[SelfRatingLevel]
