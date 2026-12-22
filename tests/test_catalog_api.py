from fastapi.testclient import TestClient

from app.main import app
from app.services import catalog

client = TestClient(app)


def test_seed_catalog_has_required_component_counts(isolated_database):
    catalog.ensure_database(isolated_database)
    counts = catalog.catalog_counts(isolated_database)
    assert counts["processor"] >= 4
    assert counts["ram"] >= 4
    assert counts["storage"] >= 4
    assert counts["gpu"] >= 3
    assert counts["display"] >= 3
    assert counts["battery"] >= 3
    assert counts["motherboard"] >= 1


def test_products_endpoint_returns_full_catalog():
    response = client.get("/products")
    assert response.status_code == 200
    products = response.json()
    assert len(products) >= 24
    categories = {product["category"] for product in products}
    assert {
        "processor",
        "motherboard",
        "ram",
        "storage",
        "gpu",
        "display",
        "battery",
    } <= categories
    assert all(product["price_inr"] > 0 for product in products)


def test_components_endpoint_and_category_filter():
    all_response = client.get("/components")
    assert all_response.status_code == 200
    all_components = all_response.json()

    ram_response = client.get("/components", params={"category": "ram"})
    assert ram_response.status_code == 200
    ram_components = ram_response.json()
    assert len(ram_components) >= 4
    assert all(component["category"] == "ram" for component in ram_components)
    assert len(ram_components) < len(all_components)
    assert all("ram_type" in component["attributes"] for component in ram_components)


def test_component_detail_and_not_found():
    ram_components = client.get("/components", params={"category": "ram"}).json()
    component_id = ram_components[0]["id"]

    detail_response = client.get(f"/components/{component_id}")
    assert detail_response.status_code == 200
    detail = detail_response.json()
    assert detail["id"] == component_id
    assert detail["category"] == "ram"
    assert "capacity_gb" in detail["attributes"]
    assert isinstance(detail["attributes"], dict)

    missing_response = client.get("/components/999999")
    assert missing_response.status_code == 404


def test_component_compatibility_attributes_are_seeded():
    processors = client.get("/components", params={"category": "processor"}).json()
    motherboards = client.get("/components", params={"category": "motherboard"}).json()
    storage = client.get("/components", params={"category": "storage"}).json()
    gpus = client.get("/components", params={"category": "gpu"}).json()
    batteries = client.get("/components", params={"category": "battery"}).json()

    assert all("platform" in item["attributes"] for item in processors)
    assert all("max_ram_gb" in item["attributes"] for item in motherboards)
    assert all("interface" in item["attributes"] for item in storage)
    assert all("tdp_w" in item["attributes"] for item in gpus)
    assert all("capacity_wh" in item["attributes"] for item in batteries)


def test_max_price_filter():
    response = client.get("/components", params={"category": "battery", "max_price_inr": 5000})
    assert response.status_code == 200
    items = response.json()
    assert items
    assert all(item["price_inr"] <= 5000 for item in items)
