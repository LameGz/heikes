"""赴面·南京后端领域契约。"""

from .cards import ActionCardBundle, Card, PlanResponse, StageCards
from .claim import Extraction, ExtractedClaim, RawPostInput
from .experience import ExperienceInput, ExperienceListResponse, SceneResponse
from .policy import Catalog
from .verdict import ProviderBundle, VerificationVerdict
from .visit import Eligibility, VisitContext

__all__ = [
    "ActionCardBundle",
    "Card",
    "Catalog",
    "Eligibility",
    "ExperienceInput",
    "ExperienceListResponse",
    "Extraction",
    "ExtractedClaim",
    "PlanResponse",
    "ProviderBundle",
    "RawPostInput",
    "SceneResponse",
    "StageCards",
    "VerificationVerdict",
    "VisitContext",
]