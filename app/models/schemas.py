from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class Component(BaseModel):
    id: int
    category: str
    name: str
    brand: str
    price_inr: int
    attributes: dict[str, Any]


class ConfigurationRequest(BaseModel):
    components: dict[str, int] = Field(
        default_factory=dict,
        description=(
            "Mapping of canonical category (processor, motherboard, ram, storage, gpu, "
            "display, battery) to component id. Use 'processor' as the canonical CPU field."
        ),
        json_schema_extra={
            "examples": [
                {
                    "processor": 1,
                    "motherboard": 8,
                    "ram": 17,
                    "storage": 23,
                    "gpu": 27,
                    "display": 30,
                    "battery": 36,
                }
            ]
        },
    )
    budget_inr: float | None = Field(default=None, ge=0)


class CompatibilityError(BaseModel):
    rule: str
    message: str
    components: list[str] = Field(default_factory=list)


class CompatibilityWarning(BaseModel):
    rule: str
    message: str
    components: list[str] = Field(default_factory=list)


class ValidationResponse(BaseModel):
    valid: bool
    selected_components: dict[str, Component] = Field(default_factory=dict)
    total_price_inr: int
    compatibility_errors: list[CompatibilityError] = Field(default_factory=list)
    warnings: list[CompatibilityWarning] = Field(default_factory=list)


class AssistantRequest(BaseModel):
    requirements: str = Field(min_length=1, description="Natural-language requirements.")
    budget_inr: float = Field(gt=0, description="Maximum budget in INR.")


class Recommendation(BaseModel):
    selected_components: dict[str, Component] = Field(default_factory=dict)
    total_price_inr: int
    valid: bool
    compatibility_errors: list[CompatibilityError] = Field(default_factory=list)
    warnings: list[CompatibilityWarning] = Field(default_factory=list)
    rationale: str
    score: float | None = None


class AssistantResponse(BaseModel):
    requirements: str
    budget_inr: float
    provider: str
    ai_used: bool
    fallback_reason: str | None = None
    selected_components: dict[str, Component] = Field(default_factory=dict)
    total_price_inr: int
    valid: bool
    compatibility_errors: list[CompatibilityError] = Field(default_factory=list)
    warnings: list[CompatibilityWarning] = Field(default_factory=list)
    rationale: str
    recommendations: list[Recommendation] = Field(default_factory=list)
    reason: str | None = None
