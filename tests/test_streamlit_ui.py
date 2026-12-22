import json

from ui.streamlit_app import (
    build_alternatives,
    build_export_payload,
    component_label,
    format_specs,
)


def sample_components():
    return {
        "processor": [
            {
                "id": 1,
                "category": "processor",
                "name": "Example CPU",
                "brand": "Example",
                "price_inr": 10000,
                "attributes": {
                    "platform": "LGA1700",
                    "cores": 6,
                    "threads": 12,
                    "tdp_w": 65,
                    "integrated_graphics": False,
                },
            },
            {
                "id": 2,
                "category": "processor",
                "name": "Alternative CPU",
                "brand": "Example",
                "price_inr": 12000,
                "attributes": {
                    "platform": "LGA1700",
                    "cores": 8,
                    "threads": 16,
                    "tdp_w": 65,
                    "integrated_graphics": True,
                },
            },
        ],
        "ram": [
            {
                "id": 3,
                "category": "ram",
                "name": "Example RAM",
                "brand": "Example",
                "price_inr": 5000,
                "attributes": {
                    "ram_type": "DDR5",
                    "capacity_gb": 16,
                    "speed_mt_s": 5200,
                    "modules": 2,
                },
            },
            {
                "id": 4,
                "category": "ram",
                "name": "Bigger RAM",
                "brand": "Example",
                "price_inr": 9000,
                "attributes": {
                    "ram_type": "DDR5",
                    "capacity_gb": 32,
                    "speed_mt_s": 6000,
                    "modules": 2,
                },
            },
        ],
    }


def test_ui_formats_specs_and_labels():
    processor = sample_components()["processor"][0]
    specs = format_specs("processor", processor["attributes"])
    assert "LGA1700" in specs
    assert "65W" in specs
    label = component_label(processor)
    assert "Example CPU" in label
    assert "INR 10,000" in label


def test_ui_builds_alternatives_excluding_selected():
    components = sample_components()
    alternatives = build_alternatives(components, {"processor": 1, "ram": 3})
    assert [item["id"] for item in alternatives["processor"]] == [2]
    assert alternatives["processor"][0]["price_difference_inr"] == 2000
    assert [item["id"] for item in alternatives["ram"]] == [4]


def test_ui_json_export_payload_is_serializable():
    components = sample_components()
    payload = build_export_payload(
        requirements="gaming",
        budget_inr=70000,
        selected_ids={"processor": 1, "ram": 3},
        validation={"valid": True, "total_price_inr": 15000},
        recommendation=None,
        components_by_category=components,
    )
    encoded = json.dumps(payload)
    decoded = json.loads(encoded)
    assert decoded["requirements"] == "gaming"
    assert decoded["selected_component_ids"]["processor"] == 1
    assert "alternatives" in decoded
    assert "synthetic" in decoded["data_notice"].lower()
