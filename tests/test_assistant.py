import json
import urllib.error

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import ai_provider, recommendations

client = TestClient(app)


def component_ids_by_name() -> dict[str, int]:
    components = client.get("/components").json()
    return {component["name"]: component["id"] for component in components}


def base_ai_selection() -> dict[str, int]:
    ids = component_ids_by_name()
    return {
        "processor": ids["Intel Core i5-12400F"],
        "motherboard": ids["MSI PRO B760M-A WIFI DDR5"],
        "ram": ids["Kingston Fury Beast 16GB DDR5-5200"],
        "storage": ids["WD Blue SN580 1TB NVMe SSD"],
        "gpu": ids["NVIDIA GeForce RTX 3050 8GB"],
        "display": ids["15.6-inch FHD IPS 60Hz Display"],
        "battery": ids["4-cell 72Wh Li-ion Battery"],
    }


def recommend(requirements: str, budget_inr: float) -> dict:
    response = client.post(
        "/assistant/recommend",
        json={"requirements": requirements, "budget_inr": budget_inr},
    )
    assert response.status_code == 200
    return response.json()


def test_assistant_falls_back_when_ai_is_unavailable(monkeypatch):
    def failing_ai(prompt, timeout=None):
        raise ai_provider.AIProviderError("simulated offline")

    monkeypatch.setattr(ai_provider, "call_cloud_ai", failing_ai)
    result = recommend("gaming laptop", 120000)

    assert result["ai_used"] is False
    assert result["provider"] == "deterministic-fallback"
    assert "simulated offline" in result["fallback_reason"]
    assert result["valid"] is True
    assert result["total_price_inr"] <= 120000
    assert "processor" in result["selected_components"]
    assert "gpu" in result["selected_components"]

    validation = client.post(
        "/configurations/validate",
        json={
            "components": {
                category: component["id"]
                for category, component in result["selected_components"].items()
            },
            "budget_inr": 120000,
        },
    )
    assert validation.status_code == 200
    assert validation.json()["valid"] is True


def test_assistant_uses_valid_mocked_ai_selection(monkeypatch):
    selection = base_ai_selection()

    def fake_ai(prompt, timeout=None):
        assert "gaming" in prompt
        assert "100000" in prompt
        return json.dumps(
            {
                "selected_components": selection,
                "rationale": "Mocked AI rationale for a balanced gaming build.",
            }
        )

    monkeypatch.setattr(ai_provider, "call_cloud_ai", fake_ai)
    result = recommend("gaming laptop", 100000)

    assert result["ai_used"] is True
    assert result["provider"] == "cloud-ai"
    assert result["fallback_reason"] is None
    assert result["valid"] is True
    assert result["total_price_inr"] == 71200
    assert result["rationale"] == "Mocked AI rationale for a balanced gaming build."
    assert {
        category: component["id"]
        for category, component in result["selected_components"].items()
    } == selection


def test_assistant_parses_fenced_json_from_mocked_ai(monkeypatch):
    selection = base_ai_selection()

    def fake_ai(prompt, timeout=None):
        return "```json\n" + json.dumps({"selected_components": selection}) + "\n```"

    monkeypatch.setattr(ai_provider, "call_cloud_ai", fake_ai)
    result = recommend("office work", 100000)

    assert result["ai_used"] is True
    assert result["valid"] is True
    assert result["rationale"]


def test_assistant_rejects_incompatible_ai_selection_and_falls_back(monkeypatch):
    ids = component_ids_by_name()
    selection = base_ai_selection()
    selection["ram"] = ids["Corsair Vengeance LPX 16GB DDR4-3200"]

    def fake_ai(prompt, timeout=None):
        return json.dumps({"selected_components": selection})

    monkeypatch.setattr(ai_provider, "call_cloud_ai", fake_ai)
    result = recommend("gaming laptop", 100000)

    assert result["ai_used"] is False
    assert result["provider"] == "deterministic-fallback"
    assert "ram_type" in result["fallback_reason"]
    assert result["valid"] is True
    assert result["selected_components"]["ram"]["id"] != selection["ram"]


def test_assistant_falls_back_when_ai_returns_malformed_text(monkeypatch):
    monkeypatch.setattr(ai_provider, "call_cloud_ai", lambda prompt, timeout=None: "not json")

    result = recommend("programming laptop", 90000)
    assert result["ai_used"] is False
    assert result["provider"] == "deterministic-fallback"
    assert result["valid"] is True


def test_assistant_falls_back_when_ai_selects_unknown_component(monkeypatch):
    selection = base_ai_selection()
    selection["processor"] = 999999
    monkeypatch.setattr(
        ai_provider,
        "call_cloud_ai",
        lambda prompt, timeout=None: json.dumps({"selected_components": selection}),
    )

    result = recommend("office laptop", 80000)
    assert result["ai_used"] is False
    assert result["provider"] == "deterministic-fallback"
    assert result["valid"] is True


def test_deterministic_office_profile_prefers_portable_valid_config(monkeypatch):
    monkeypatch.setattr(
        ai_provider,
        "call_cloud_ai",
        lambda prompt, timeout=None: (_ for _ in ()).throw(
            ai_provider.AIProviderError("disabled")
        ),
    )
    result = recommend("office student laptop with long battery life", 60000)

    assert result["valid"] is True
    assert result["total_price_inr"] <= 60000
    selected = result["selected_components"]
    if "gpu" not in selected:
        assert selected["processor"]["attributes"]["integrated_graphics"] is True
    assert selected["battery"]["attributes"]["capacity_wh"] >= 60


def test_deterministic_too_low_budget_reports_budget_error(monkeypatch):
    monkeypatch.setattr(
        ai_provider,
        "call_cloud_ai",
        lambda prompt, timeout=None: (_ for _ in ()).throw(
            ai_provider.AIProviderError("disabled")
        ),
    )
    result = recommend("gaming", 1000)

    assert result["valid"] is False
    assert result["provider"] == "deterministic-fallback"
    assert any(
        error["rule"] == "budget_inr" for error in result["compatibility_errors"]
    )


def test_assistant_request_validation():
    empty_requirements = client.post(
        "/assistant/recommend", json={"requirements": "", "budget_inr": 50000}
    )
    assert empty_requirements.status_code == 422

    invalid_budget = client.post(
        "/assistant/recommend", json={"requirements": "gaming", "budget_inr": 0}
    )
    assert invalid_budget.status_code == 422


def test_call_cloud_ai_uses_free_endpoint_without_env_vars(monkeypatch):
    monkeypatch.delenv("AI_DISABLED", raising=False)
    monkeypatch.delenv("AI_ENDPOINT", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self):
            return json.dumps(
                {"choices": [{"message": {"content": '{"ok": true}'}}]}
            ).encode("utf-8")

    def fake_urlopen(request, timeout=None):
        captured["url"] = request.full_url
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(ai_provider.urllib.request, "urlopen", fake_urlopen)
    result = ai_provider.call_cloud_ai("hello")

    assert result == '{"ok": true}'
    assert captured["url"] == ai_provider.DEFAULT_AI_ENDPOINT
    assert captured["payload"]["model"] == ai_provider.DEFAULT_AI_MODEL
    assert captured["timeout"] == ai_provider.DEFAULT_TIMEOUT_SECONDS


def test_call_cloud_ai_disabled_and_network_error(monkeypatch):
    monkeypatch.setenv("AI_DISABLED", "1")
    with pytest.raises(ai_provider.AIProviderError):
        ai_provider.call_cloud_ai("hello")

    monkeypatch.delenv("AI_DISABLED", raising=False)

    def failing_urlopen(request, timeout=None):
        raise urllib.error.URLError("network unreachable")

    monkeypatch.setattr(ai_provider.urllib.request, "urlopen", failing_urlopen)
    with pytest.raises(ai_provider.AIProviderError):
        ai_provider.call_cloud_ai("hello")


def test_parse_ai_selection_errors():
    catalog_by_category = {
        "processor": [{"id": 1}],
        "motherboard": [{"id": 2}],
        "ram": [{"id": 3}],
        "storage": [{"id": 4}],
        "display": [{"id": 5}],
        "battery": [{"id": 6}],
        "gpu": [{"id": 7}],
    }
    with pytest.raises(ai_provider.AIProviderError):
        ai_provider.parse_ai_selection("not json at all", catalog_by_category)
    with pytest.raises(ai_provider.AIProviderError):
        ai_provider.parse_ai_selection(
            json.dumps({"selected_components": {"processor": 999}}),
            catalog_by_category,
        )
    with pytest.raises(ai_provider.AIProviderError):
        ai_provider.parse_ai_selection(
            json.dumps({"selected_components": {"processor": 1}}),
            catalog_by_category,
        )


def test_recommendation_function_direct_call(monkeypatch):
    monkeypatch.setattr(
        ai_provider,
        "call_cloud_ai",
        lambda prompt, timeout=None: (_ for _ in ()).throw(
            ai_provider.AIProviderError("offline")
        ),
    )
    result = recommendations.recommend_configuration("creator video editing 4k", 150000)
    assert result["valid"] is True
    assert result["total_price_inr"] <= 150000
    assert result["selected_components"]["ram"]["attributes"]["capacity_gb"] >= 16
