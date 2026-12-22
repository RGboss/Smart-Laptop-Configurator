import pytest


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    db_path = tmp_path / "catalog.db"
    monkeypatch.setenv("PRODUCT_DB_PATH", str(db_path))
    monkeypatch.delenv("CATALOG_DB_PATH", raising=False)
    yield db_path
