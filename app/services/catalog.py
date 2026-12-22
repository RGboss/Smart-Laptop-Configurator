from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.database.connection import PROJECT_ROOT, connect, get_db_path, init_db
from app.database.seed import normalize_category, seed_catalog

REQUIRED_CATEGORIES = (
    "processor",
    "motherboard",
    "ram",
    "storage",
    "display",
    "battery",
)
OPTIONAL_CATEGORIES = ("gpu",)
ALL_CATEGORIES = REQUIRED_CATEGORIES + OPTIONAL_CATEGORIES


_ENSURED_PATHS: set[str] = set()


def ensure_database(db_path: str | Path | None = None) -> None:
    resolved = Path(db_path) if db_path is not None else get_db_path()
    if not resolved.is_absolute():
        resolved = PROJECT_ROOT / resolved
    key = str(resolved)
    if key in _ENSURED_PATHS and resolved.exists():
        return
    init_db(db_path)
    connection = connect(db_path)
    try:
        count = connection.execute("SELECT COUNT(*) FROM components").fetchone()[0]
        if not count:
            seed_catalog(connection)
    finally:
        connection.close()
    _ENSURED_PATHS.add(key)


def _row_to_component(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "category": row["category"],
        "name": row["name"],
        "brand": row["brand"],
        "price_inr": row["price_inr"],
        "attributes": json.loads(row["attributes"]),
    }


def list_components(
    category: str | None = None,
    max_price_inr: int | None = None,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    ensure_database(db_path)
    query = "SELECT * FROM components"
    clauses: list[str] = []
    params: list[Any] = []

    if category is not None:
        normalized = normalize_category(category)
        clauses.append("category = ?")
        params.append(normalized or category.strip().lower())
    if max_price_inr is not None:
        clauses.append("price_inr <= ?")
        params.append(max_price_inr)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY category, price_inr, id"

    connection = connect(db_path)
    try:
        rows = connection.execute(query, params).fetchall()
        return [_row_to_component(row) for row in rows]
    finally:
        connection.close()


def get_component(component_id: int, db_path: str | Path | None = None) -> dict[str, Any] | None:
    ensure_database(db_path)
    connection = connect(db_path)
    try:
        row = connection.execute(
            "SELECT * FROM components WHERE id = ?", (component_id,)
        ).fetchone()
        return _row_to_component(row) if row else None
    finally:
        connection.close()


def get_catalog_by_category(db_path: str | Path | None = None) -> dict[str, list[dict[str, Any]]]:
    catalog: dict[str, list[dict[str, Any]]] = {category: [] for category in ALL_CATEGORIES}
    for component in list_components(db_path=db_path):
        catalog.setdefault(component["category"], []).append(component)
    return catalog


def catalog_counts(db_path: str | Path | None = None) -> dict[str, int]:
    return {
        category: len(components)
        for category, components in get_catalog_by_category(db_path=db_path).items()
    }
