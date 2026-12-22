from urllib.parse import urlparse

from fastapi.testclient import TestClient

from app.main import app
from app.services import ai_provider
from ui import streamlit_app

client = TestClient(app)


def component_ids_by_name() -> dict[str, int]:
    response = client.get("/components")
    assert response.status_code == 200
    return {component["name"]: component["id"] for component in response.json()}


def valid_payload() -> dict[str, int]:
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


def test_regression_valid_and_invalid_configuration_use_processor_field():
    valid = client.post(
        "/configurations/validate",
        json={"components": valid_payload(), "budget_inr": 80000},
    )
    assert valid.status_code == 200
    valid_result = valid.json()
    assert valid_result["valid"] is True
    assert valid_result["compatibility_errors"] == []
    assert "processor" in valid_result["selected_components"]

    invalid_payload = valid_payload()
    ids = component_ids_by_name()
    invalid_payload["motherboard"] = ids["Gigabyte B650M DS3H"]
    invalid = client.post(
        "/configurations/validate",
        json={"components": invalid_payload, "budget_inr": 80000},
    )
    assert invalid.status_code == 200
    invalid_result = invalid.json()
    assert invalid_result["valid"] is False
    assert any(
        error["rule"] == "cpu_motherboard_platform"
        for error in invalid_result["compatibility_errors"]
    )


def test_regression_recommendation_under_75000_without_ai_key(monkeypatch):
    monkeypatch.setenv("AI_DISABLED", "1")
    monkeypatch.delenv("AI_ENDPOINT", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    response = client.post(
        "/assistant/recommend",
        json={"requirements": "gaming laptop", "budget_inr": 75000},
    )
    assert response.status_code == 200
    result = response.json()

    assert result["provider"] == "deterministic-fallback"
    assert result["ai_used"] is False
    assert result["fallback_reason"]
    assert result["valid"] is True
    assert result["compatibility_errors"] == []
    assert result["total_price_inr"] <= 75000
    assert 1 <= len(result["recommendations"]) <= 3
    assert result["recommendations"][0]["selected_components"] == result["selected_components"]
    for recommendation in result["recommendations"]:
        assert recommendation["valid"] is True
        assert recommendation["compatibility_errors"] == []
        assert recommendation["total_price_inr"] <= 75000
        assert recommendation["rationale"]
        assert "processor" in recommendation["selected_components"]


def test_regression_recommendation_explicit_reason_when_budget_too_low(monkeypatch):
    monkeypatch.setenv("AI_DISABLED", "1")
    result = client.post(
        "/assistant/recommend",
        json={"requirements": "gaming laptop", "budget_inr": 1000},
    ).json()

    assert result["provider"] == "deterministic-fallback"
    assert result["recommendations"] == []
    assert result["valid"] is False
    assert result["reason"]
    assert any(
        error["rule"] == "budget_inr" for error in result["compatibility_errors"]
    )


def test_regression_streamlit_to_fastapi_integration(monkeypatch):
    monkeypatch.setenv("AI_DISABLED", "1")

    def fake_httpx_request(method, url, json=None, timeout=None):
        path = urlparse(url).path
        return client.request(method, path, json=json)

    monkeypatch.setattr(streamlit_app.httpx, "request", fake_httpx_request)

    components = streamlit_app.api_request("GET", "http://testserver", "/components")
    assert components
    components_by_category: dict[str, list[dict]] = {}
    for component in components:
        components_by_category.setdefault(component["category"], []).append(component)
    assert "processor" in components_by_category

    selection = {
        "processor": next(c for c in components if c["name"] == "Intel Core i5-12400F")["id"],
        "motherboard": next(
            c for c in components if c["name"] == "MSI PRO B760M-A WIFI DDR5"
        )["id"],
        "ram": next(
            c for c in components if c["name"] == "Kingston Fury Beast 16GB DDR5-5200"
        )["id"],
        "storage": next(
            c for c in components if c["name"] == "WD Blue SN580 1TB NVMe SSD"
        )["id"],
        "gpu": next(c for c in components if c["name"] == "NVIDIA GeForce RTX 3050 8GB")["id"],
        "display": next(
            c for c in components if c["name"] == "15.6-inch FHD IPS 60Hz Display"
        )["id"],
        "battery": next(
            c for c in components if c["name"] == "4-cell 72Wh Li-ion Battery"
        )["id"],
    }
    validation = streamlit_app.api_request(
        "POST",
        "http://testserver",
        "/configurations/validate",
        {"components": selection, "budget_inr": 80000},
    )
    assert validation["valid"] is True
    assert validation["compatibility_errors"] == []

    recommendation = streamlit_app.api_request(
        "POST",
        "http://testserver",
        "/assistant/recommend",
        {"requirements": "gaming laptop", "budget_inr": 75000},
    )
    assert recommendation["provider"] == "deterministic-fallback"
    assert recommendation["valid"] is True
    assert recommendation["total_price_inr"] <= 75000
    assert recommendation["recommendations"]

    export = streamlit_app.build_export_payload(
        requirements="gaming laptop",
        budget_inr=75000,
        selected_ids={
            category: component["id"]
            for category, component in recommendation["selected_components"].items()
        },
        validation=validation,
        recommendation=recommendation,
        components_by_category=components_by_category,
    )
    assert export["validation"]["valid"] is True
    assert export["recommendation"]["provider"] == "deterministic-fallback"
