from fastapi import APIRouter

from app.models import ConfigurationRequest, ValidationResponse
from app.services import compatibility

router = APIRouter(tags=["configurations"])


@router.post("/configurations/validate", response_model=ValidationResponse)
def validate_configuration(request: ConfigurationRequest):
    return compatibility.validate_configuration(
        request.components,
        budget_inr=request.budget_inr,
    )
