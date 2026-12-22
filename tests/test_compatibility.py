from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def all_components_by_name() -> dict[str, dict]:
    response = client.get("/components")
    assert response.status_code == 200
    return {component["name"]: component for component in response.json()}


def base_valid_components() -> dict[str, int]:
    components = all_components_by_name()
    return {
        "processor": components["Intel Core i5-12400F"]["id"],
        "motherboard": components["MSI PRO B760M-A WIFI DDR5"]["id"],
        "ram": components["Kingston Fury Beast 16GB DDR5-5200"]["id"],
        "storage": components["WD Blue SN580 1TB NVMe SSD"]["id"],
        "gpu": components["NVIDIA GeForce RTX 3050 8GB"]["id"],
        "display": components["15.6-inch FHD IPS 60Hz Display"]["id"],
        "battery": components["4-cell 72Wh Li-ion Battery"]["id"],
    }


def validate(components: dict[str, int], budget_inr: float | None = None) -> dict:
    payload = {"components": components}
    if budget_inr is not None:
        payload["budget_inr"] = budget_inr
    response = client.post("/configurations/validate", json=payload)
    assert response.status_code == 200
    return response.json()


def error_rules(result: dict) -> set[str]:
    return {error["rule"] for error in result["compatibility_errors"]}


def test_valid_configuration_passes():
    components = base_valid_components()
    result = validate(components)

    assert result["valid"] is True
    assert result["compatibility_errors"] == []
    assert result["warnings"] == []
    assert set(result["selected_components"]) == set(components)
    assert result["total_price_inr"] == 71200
    assert (
        result["selected_components"]["processor"]["name"] == "Intel Core i5-12400F"
    )
    assert result["selected_components"]["processor"]["attributes"]["platform"] == "LGA1700"


def test_valid_configuration_within_budget():
    result = validate(base_valid_components(), budget_inr=80000)
    assert result["valid"] is True
    assert result["compatibility_errors"] == []


def test_budget_exceeded_rule():
    result = validate(base_valid_components(), budget_inr=60000)
    assert result["valid"] is False
    assert "budget_inr" in error_rules(result)
    budget_error = next(
        error for error in result["compatibility_errors"] if error["rule"] == "budget_inr"
    )
    assert "11200" in budget_error["message"]


def test_tight_budget_warning():
    result = validate(base_valid_components(), budget_inr=72000)
    assert result["valid"] is True
    warning_rules = {warning["rule"] for warning in result["warnings"]}
    assert "budget_headroom" in warning_rules


def test_cpu_motherboard_platform_mismatch():
    components = all_components_by_name()
    payload = base_valid_components()
    payload["motherboard"] = components["Gigabyte B650M DS3H"]["id"]
    result = validate(payload)

    assert result["valid"] is False
    assert "cpu_motherboard_platform" in error_rules(result)


def test_ram_type_mismatch():
    components = all_components_by_name()
    payload = base_valid_components()
    payload["ram"] = components["Corsair Vengeance LPX 16GB DDR4-3200"]["id"]
    result = validate(payload)

    assert result["valid"] is False
    assert "ram_type" in error_rules(result)


def test_ram_ddr4_valid_with_ddr4_motherboard():
    components = all_components_by_name()
    payload = base_valid_components()
    payload["motherboard"] = components["ASRock B760M-HDV/M.2 D4"]["id"]
    payload["ram"] = components["Corsair Vengeance LPX 16GB DDR4-3200"]["id"]
    result = validate(payload)

    assert result["valid"] is True
    assert result["compatibility_errors"] == []


def test_max_ram_capacity_rule():
    components = all_components_by_name()
    payload = base_valid_components()
    payload["motherboard"] = components["Gigabyte H610M S2 DDR4"]["id"]
    payload["ram"] = components["Corsair Vengeance 64GB DDR4-3600"]["id"]
    payload["gpu"] = components["Intel Arc A380 6GB"]["id"]
    payload["battery"] = components["4-cell 60Wh Li-ion Battery"]["id"]
    result = validate(payload)

    assert result["valid"] is False
    assert "max_ram_capacity" in error_rules(result)


def test_ram_slots_rule():
    components = all_components_by_name()
    payload = base_valid_components()
    payload["motherboard"] = components["ASRock B760M-HDV/M.2 D4"]["id"]
    payload["ram"] = components["TeamGroup T-Force Vulcan Z 32GB DDR4-3200"]["id"]
    payload["gpu"] = components["Intel Arc A380 6GB"]["id"]
    payload["battery"] = components["4-cell 60Wh Li-ion Battery"]["id"]
    result = validate(payload)

    assert result["valid"] is False
    assert error_rules(result) == {"ram_slots"}


def test_gpu_power_rule():
    components = all_components_by_name()
    payload = base_valid_components()
    payload["gpu"] = components["NVIDIA GeForce RTX 4070 Super 12GB"]["id"]
    payload["battery"] = components["6-cell 99Wh Li-ion Battery"]["id"]
    result = validate(payload)

    assert result["valid"] is False
    assert error_rules(result) == {"gpu_power"}
    warning_rules = {warning["rule"] for warning in result["warnings"]}
    assert "gpu_clearance" in warning_rules


def test_battery_capacity_rule():
    components = all_components_by_name()
    payload = base_valid_components()
    payload["battery"] = components["4-cell 60Wh Li-ion Battery"]["id"]
    result = validate(payload)

    assert result["valid"] is False
    assert error_rules(result) == {"battery_capacity"}
    error = result["compatibility_errors"][0]
    assert "71Wh" in error["message"]


def test_storage_interface_rule():
    components = all_components_by_name()
    payload = base_valid_components()
    payload["storage"] = components["Micron 7450 PRO 3.84TB U.2 NVMe"]["id"]
    result = validate(payload)

    assert result["valid"] is False
    assert error_rules(result) == {"storage_interface"}


def test_no_gpu_without_integrated_graphics_warns():
    payload = base_valid_components()
    payload.pop("gpu")
    result = validate(payload)

    assert result["valid"] is True
    warning_rules = {warning["rule"] for warning in result["warnings"]}
    assert "integrated_graphics" in warning_rules
    assert "gpu" not in result["selected_components"]


def test_missing_required_components():
    result = validate({})
    assert result["valid"] is False
    missing = [
        error for error in result["compatibility_errors"] if error["rule"] == "missing_component"
    ]
    assert len(missing) == 6


def test_unknown_component_category_mismatch_and_invalid_category():
    components = all_components_by_name()
    ram_id = components["Kingston Fury Beast 16GB DDR5-5200"]["id"]

    unknown_result = validate({"processor": 999999})
    assert "unknown_component" in error_rules(unknown_result)

    mismatch_result = validate({"processor": ram_id})
    assert "component_category_mismatch" in error_rules(mismatch_result)

    invalid_category_result = validate({"bogus": ram_id})
    assert "invalid_category" in error_rules(invalid_category_result)


def test_category_aliases_are_normalized():
    components = all_components_by_name()
    payload = base_valid_components()
    aliased = {
        "cpu": payload["processor"],
        "mobo": payload["motherboard"],
        "memory": payload["ram"],
        "storage": payload["storage"],
        "gpu": payload["gpu"],
        "screen": payload["display"],
        "battery": payload["battery"],
    }
    result = validate(aliased)
    assert result["valid"] is True
    assert result["selected_components"]["processor"]["id"] == components["Intel Core i5-12400F"]["id"]
