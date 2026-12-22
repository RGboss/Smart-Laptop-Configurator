from fastapi import APIRouter

from app.models import AssistantRequest, AssistantResponse
from app.services import recommendations

router = APIRouter(tags=["assistant"])


@router.post("/assistant/recommend", response_model=AssistantResponse)
def recommend(request: AssistantRequest):
    return recommendations.recommend_configuration(
        requirements=request.requirements,
        budget_inr=request.budget_inr,
    )
