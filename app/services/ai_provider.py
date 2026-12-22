from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

from app.database.seed import normalize_category

DEFAULT_AI_ENDPOINT = "https://text.pollinations.ai/openai"
DEFAULT_AI_MODEL = "openai"
DEFAULT_TIMEOUT_SECONDS = 12.0


class AIProviderError(RuntimeError):
    pass


def _ai_disabled() -> bool:
    return os.getenv("AI_DISABLED", "").strip().lower() in {"1", "true", "yes", "on"}


def _timeout_seconds(timeout: float | None = None) -> float:
    if timeout is not None:
        return timeout
    raw = os.getenv("AI_TIMEOUT_SECONDS")
    if raw:
        try:
            return float(raw)
        except ValueError:
            pass
    return DEFAULT_TIMEOUT_SECONDS


def build_prompt(
    requirements: str,
    budget_inr: float,
    catalog_by_category: dict[str, list[dict[str, Any]]],
) -> str:
    compact_catalog: dict[str, list[dict[str, Any]]] = {}
    for category, components in catalog_by_category.items():
        compact_catalog[category] = [
            {
                "id": component["id"],
                "name": component["name"],
                "price_inr": component["price_inr"],
                "attributes": component["attributes"],
            }
            for component in components
        ]
    catalog_json = json.dumps(compact_catalog, separators=(",", ":"))
    return (
        "You are a laptop component configuration assistant. "
        "Select exactly one component id for each category: processor, motherboard, ram, "
        "storage, display, battery. A gpu id is optional. "
        "The total price must be less than or equal to the budget in INR. "
        "Components must be compatible: CPU and motherboard platform must match, RAM type "
        "must match the motherboard, RAM capacity and modules must fit, storage interface "
        "must be supported, GPU power must be within the motherboard limit, and battery "
        "capacity must be sufficient. "
        "Use only component ids from the catalog below. "
        "Return strict JSON only, with this shape: "
        '{"selected_components":{"processor":id,"motherboard":id,"ram":id,'
        '"storage":id,"gpu":id,"display":id,"battery":id},"rationale":"short explanation"}. '
        f"Requirements: {requirements}\n"
        f"Budget INR: {budget_inr}\n"
        f"Catalog: {catalog_json}"
    )


def call_cloud_ai(prompt: str, timeout: float | None = None) -> str:
    if _ai_disabled():
        raise AIProviderError("Cloud AI is disabled via AI_DISABLED.")
    endpoint = os.getenv("AI_ENDPOINT", DEFAULT_AI_ENDPOINT)
    model = os.getenv("AI_MODEL", DEFAULT_AI_MODEL)
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": "Respond with strict JSON only. No markdown fences.",
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "ai-product-configuration-assistant/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=_timeout_seconds(timeout)) as response:
            raw_body = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise AIProviderError(f"Cloud AI HTTP error {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AIProviderError(f"Cloud AI request failed: {exc}") from exc

    if not raw_body.strip():
        raise AIProviderError("Cloud AI returned an empty response.")
    try:
        parsed = json.loads(raw_body)
    except json.JSONDecodeError:
        return raw_body.strip()

    if isinstance(parsed, dict):
        choices = parsed.get("choices")
        if isinstance(choices, list) and choices:
            message = choices[0].get("message", {})
            content = message.get("content")
            if isinstance(content, list):
                content = "".join(
                    part.get("text", "") if isinstance(part, dict) else str(part)
                    for part in content
                )
            if isinstance(content, str):
                return content.strip()
        for key in ("response", "text", "content"):
            value = parsed.get(key)
            if isinstance(value, str):
                return value.strip()
    return raw_body.strip()


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        cleaned = fenced.group(1).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise AIProviderError("AI response did not contain a JSON object.")
    candidate = cleaned[start : end + 1]
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise AIProviderError(f"AI response contained invalid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise AIProviderError("AI response JSON root must be an object.")
    return parsed


def _coerce_component_id(value: Any, category: str) -> int:
    if isinstance(value, bool):
        raise AIProviderError(f"AI returned an invalid id for {category}.")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    if isinstance(value, dict):
        for key in ("id", "component_id"):
            if key in value:
                return _coerce_component_id(value[key], category)
    raise AIProviderError(f"AI returned an invalid id for {category}.")


def parse_ai_selection(
    text: str,
    catalog_by_category: dict[str, list[dict[str, Any]]],
) -> tuple[dict[str, int], str | None]:
    parsed = _extract_json_object(text)
    raw_selection = parsed.get("selected_components")
    if raw_selection is None:
        raw_selection = parsed.get("components")
    if raw_selection is None:
        raw_selection = {
            key: value
            for key, value in parsed.items()
            if normalize_category(key) is not None
        }
    if not isinstance(raw_selection, dict):
        raise AIProviderError("AI response did not include a selected_components mapping.")

    catalog_ids = {
        category: {component["id"] for component in components}
        for category, components in catalog_by_category.items()
    }
    selection: dict[str, int] = {}
    for raw_category, raw_value in raw_selection.items():
        category = normalize_category(str(raw_category))
        if category is None:
            raise AIProviderError(f"AI selected unknown category '{raw_category}'.")
        component_id = _coerce_component_id(raw_value, category)
        if component_id not in catalog_ids.get(category, set()):
            raise AIProviderError(
                f"AI selected component id {component_id}, which is not a valid {category}."
            )
        selection[category] = component_id

    required = ("processor", "motherboard", "ram", "storage", "display", "battery")
    missing = [category for category in required if category not in selection]
    if missing:
        raise AIProviderError(
            "AI selection is missing required categories: " + ", ".join(missing) + "."
        )

    rationale = parsed.get("rationale") or parsed.get("explanation")
    if rationale is not None and not isinstance(rationale, str):
        rationale = str(rationale)
    return selection, rationale


def generate_ai_selection(
    requirements: str,
    budget_inr: float,
    catalog_by_category: dict[str, list[dict[str, Any]]],
) -> tuple[dict[str, int], str | None]:
    prompt = build_prompt(requirements, budget_inr, catalog_by_category)
    response_text = call_cloud_ai(prompt)
    return parse_ai_selection(response_text, catalog_by_category)
