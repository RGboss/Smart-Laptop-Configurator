from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from app.database.seed import normalize_category
from app.services import catalog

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


def _issue(rule: str, message: str, components: list[str] | None = None) -> dict[str, Any]:
    return {"rule": rule, "message": message, "components": components or []}


def required_battery_wh(cpu_tdp_w: float, gpu_tdp_w: float = 0) -> int:
    required = 45 + (10 if cpu_tdp_w >= 100 else 0)
    if gpu_tdp_w > 0:
        required = max(required, 45 + 0.2 * gpu_tdp_w)
    return math.ceil(required)


def evaluate_configuration(
    selected: dict[str, dict[str, Any]],
    budget_inr: float | None = None,
) -> dict[str, Any]:
    normalized: dict[str, dict[str, Any]] = {}
    for category, component in selected.items():
        key = normalize_category(category) or category
        normalized[key] = component

    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    for category in REQUIRED_CATEGORIES:
        if category not in normalized:
            errors.append(
                _issue(
                    "missing_component",
                    f"Required category '{category}' is not selected.",
                    [category],
                )
            )

    total_price = sum(
        int(component.get("price_inr", 0)) for component in normalized.values()
    )

    cpu = normalized.get("processor")
    motherboard = normalized.get("motherboard")
    ram = normalized.get("ram")
    storage = normalized.get("storage")
    gpu = normalized.get("gpu")
    battery = normalized.get("battery")

    cpu_attrs = cpu.get("attributes", {}) if cpu else {}
    mb_attrs = motherboard.get("attributes", {}) if motherboard else {}
    ram_attrs = ram.get("attributes", {}) if ram else {}
    storage_attrs = storage.get("attributes", {}) if storage else {}
    gpu_attrs = gpu.get("attributes", {}) if gpu else {}
    battery_attrs = battery.get("attributes", {}) if battery else {}

    if cpu and motherboard and cpu_attrs.get("platform") != mb_attrs.get("platform"):
        errors.append(
            _issue(
                "cpu_motherboard_platform",
                (
                    f"Processor '{cpu['name']}' requires platform "
                    f"{cpu_attrs.get('platform')}, but motherboard "
                    f"'{motherboard['name']}' uses {mb_attrs.get('platform')}."
                ),
                ["processor", "motherboard"],
            )
        )

    if ram:
        ram_type = ram_attrs.get("ram_type")
        if motherboard and ram_type != mb_attrs.get("ram_type"):
            errors.append(
                _issue(
                    "ram_type",
                    (
                        f"RAM '{ram['name']}' is {ram_type}, but motherboard "
                        f"'{motherboard['name']}' requires {mb_attrs.get('ram_type')}."
                    ),
                    ["ram", "motherboard"],
                )
            )
        supported_cpu_ram = cpu_attrs.get("supported_ram_types") or []
        if (
            cpu
            and supported_cpu_ram
            and ram_type not in supported_cpu_ram
            and not (
                motherboard and ram_type != mb_attrs.get("ram_type")
            )
        ):
            errors.append(
                _issue(
                    "ram_type",
                    (
                        f"RAM type {ram_type} is not supported by processor "
                        f"'{cpu['name']}'."
                    ),
                    ["ram", "processor"],
                )
            )

    if ram and motherboard:
        capacity = ram_attrs.get("capacity_gb", 0)
        max_capacity = mb_attrs.get("max_ram_gb", 0)
        if capacity > max_capacity:
            errors.append(
                _issue(
                    "max_ram_capacity",
                    (
                        f"RAM capacity {capacity}GB exceeds motherboard "
                        f"'{motherboard['name']}' maximum of {max_capacity}GB."
                    ),
                    ["ram", "motherboard"],
                )
            )
        modules = ram_attrs.get("modules", 1)
        slots = mb_attrs.get("ram_slots", 0)
        if slots and modules > slots:
            errors.append(
                _issue(
                    "ram_slots",
                    (
                        f"RAM kit uses {modules} modules, but motherboard "
                        f"'{motherboard['name']}' has only {slots} RAM slots."
                    ),
                    ["ram", "motherboard"],
                )
            )

    if gpu and motherboard:
        gpu_tdp = gpu_attrs.get("tdp_w", 0)
        max_gpu_tdp = mb_attrs.get("max_gpu_tdp_w", 0)
        if max_gpu_tdp and gpu_tdp > max_gpu_tdp:
            errors.append(
                _issue(
                    "gpu_power",
                    (
                        f"GPU '{gpu['name']}' draws {gpu_tdp}W, exceeding "
                        f"motherboard '{motherboard['name']}' limit of {max_gpu_tdp}W."
                    ),
                    ["gpu", "motherboard"],
                )
            )
        gpu_length = gpu_attrs.get("length_mm", 0)
        max_gpu_length = mb_attrs.get("max_gpu_length_mm", 0)
        if max_gpu_length and gpu_length > max_gpu_length:
            warnings.append(
                _issue(
                    "gpu_clearance",
                    (
                        f"GPU length {gpu_length}mm exceeds the motherboard's "
                        f"recommended clearance of {max_gpu_length}mm."
                    ),
                    ["gpu", "motherboard"],
                )
            )

    if battery and cpu:
        cpu_tdp = cpu_attrs.get("tdp_w", 0)
        gpu_tdp = gpu_attrs.get("tdp_w", 0) if gpu else 0
        required_wh = required_battery_wh(cpu_tdp, gpu_tdp)
        battery_wh = battery_attrs.get("capacity_wh", 0)
        if battery_wh < required_wh:
            component_names = ["battery", "processor"]
            if gpu:
                component_names.append("gpu")
            errors.append(
                _issue(
                    "battery_capacity",
                    (
                        f"Battery capacity {battery_wh}Wh is below the "
                        f"required {required_wh}Wh for this processor/GPU combination."
                    ),
                    component_names,
                )
            )

    if storage and motherboard:
        interface = storage_attrs.get("interface")
        supported_interfaces = mb_attrs.get("storage_interfaces", [])
        if interface not in supported_interfaces:
            errors.append(
                _issue(
                    "storage_interface",
                    (
                        f"Storage '{storage['name']}' uses {interface}, but "
                        f"motherboard '{motherboard['name']}' supports "
                        f"{', '.join(supported_interfaces) or 'no listed interfaces'}."
                    ),
                    ["storage", "motherboard"],
                )
            )

    if cpu and not gpu and not cpu_attrs.get("integrated_graphics", False):
        warnings.append(
            _issue(
                "integrated_graphics",
                (
                    f"No GPU is selected and processor '{cpu['name']}' has no "
                    "integrated graphics; a discrete GPU is required for display output."
                ),
                ["processor", "gpu"],
            )
        )

    if budget_inr is not None:
        if total_price > budget_inr:
            errors.append(
                _issue(
                    "budget_inr",
                    (
                        f"Total price INR {total_price} exceeds the budget of "
                        f"INR {int(budget_inr)} by INR {int(round(total_price - budget_inr))}."
                    ),
                    ["budget"],
                )
            )
        elif budget_inr > 0 and total_price >= 0.95 * budget_inr:
            warnings.append(
                _issue(
                    "budget_headroom",
                    (
                        f"Configuration uses {round(100 * total_price / budget_inr, 1)}% "
                        "of the budget; little headroom remains."
                    ),
                    ["budget"],
                )
            )

    ordered_components = {
        category: normalized[category]
        for category in ALL_CATEGORIES
        if category in normalized
    }
    return {
        "valid": len(errors) == 0,
        "selected_components": ordered_components,
        "total_price_inr": total_price,
        "compatibility_errors": errors,
        "warnings": warnings,
    }


def validate_configuration(
    component_ids: dict[str, int],
    budget_inr: float | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    selected: dict[str, dict[str, Any]] = {}
    loader_errors: list[dict[str, Any]] = []

    for raw_category, component_id in component_ids.items():
        category = normalize_category(raw_category)
        if category is None or category not in ALL_CATEGORIES:
            loader_errors.append(
                _issue(
                    "invalid_category",
                    f"Unknown component category '{raw_category}'.",
                    [raw_category],
                )
            )
            continue
        component = catalog.get_component(int(component_id), db_path=db_path)
        if component is None:
            loader_errors.append(
                _issue(
                    "unknown_component",
                    f"Component id {component_id} for category '{category}' was not found.",
                    [category],
                )
            )
            continue
        if component["category"] != category:
            loader_errors.append(
                _issue(
                    "component_category_mismatch",
                    (
                        f"Component id {component_id} is a {component['category']}, "
                        f"not a {category}."
                    ),
                    [category],
                )
            )
            continue
        selected[category] = component

    result = evaluate_configuration(selected, budget_inr)
    result["compatibility_errors"] = loader_errors + result["compatibility_errors"]
    result["valid"] = len(result["compatibility_errors"]) == 0
    return result
