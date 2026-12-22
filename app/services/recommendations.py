from __future__ import annotations

from pathlib import Path
from typing import Any

from app.services import ai_provider, catalog, compatibility


def _normalize(value: float, minimum: float, maximum: float) -> float:
    if maximum <= minimum:
        return 1.0
    return max(0.0, min(1.0, (value - minimum) / (maximum - minimum)))


def _profile_from_requirements(requirements: str) -> dict[str, Any]:
    text = requirements.lower()
    profiles: dict[str, dict[str, Any]] = {
        "gaming": {
            "weights": {
                "processor": 0.25,
                "motherboard": 0.0,
                "ram": 0.10,
                "storage": 0.09,
                "gpu": 0.40,
                "display": 0.09,
                "battery": 0.07,
            },
            "price_sensitivity": 0.22,
            "efficiency": 0.10,
        },
        "creator": {
            "weights": {
                "processor": 0.34,
                "motherboard": 0.0,
                "ram": 0.17,
                "storage": 0.14,
                "gpu": 0.25,
                "display": 0.07,
                "battery": 0.03,
            },
            "price_sensitivity": 0.22,
            "efficiency": 0.10,
        },
        "ai_ml": {
            "weights": {
                "processor": 0.18,
                "motherboard": 0.0,
                "ram": 0.22,
                "storage": 0.12,
                "gpu": 0.42,
                "display": 0.04,
                "battery": 0.02,
            },
            "price_sensitivity": 0.18,
            "efficiency": 0.10,
        },
        "programming": {
            "weights": {
                "processor": 0.32,
                "motherboard": 0.0,
                "ram": 0.22,
                "storage": 0.20,
                "gpu": 0.06,
                "display": 0.12,
                "battery": 0.08,
            },
            "price_sensitivity": 0.30,
            "efficiency": 0.35,
        },
        "office": {
            "weights": {
                "processor": 0.20,
                "motherboard": 0.0,
                "ram": 0.14,
                "storage": 0.20,
                "gpu": 0.03,
                "display": 0.15,
                "battery": 0.28,
            },
            "price_sensitivity": 0.45,
            "efficiency": 0.65,
        },
        "balanced": {
            "weights": {
                "processor": 0.24,
                "motherboard": 0.0,
                "ram": 0.13,
                "storage": 0.14,
                "gpu": 0.22,
                "display": 0.14,
                "battery": 0.13,
            },
            "price_sensitivity": 0.30,
            "efficiency": 0.35,
        },
    }

    gaming_keywords = ("gaming", "game", "gamer", "fps", "esports")
    creator_keywords = ("video", "editing", "render", "3d", "blender", "cad", "photo", "creator", "stream")
    ai_keywords = ("ai ", " ai", "machine learning", "deep learning", "llm", "neural", "data science")
    programming_keywords = ("programming", "coding", "developer", "software", "compile", "devops")
    office_keywords = ("office", "student", "study", "browsing", "email", "basic", "light", "travel")

    if any(keyword in text for keyword in ai_keywords):
        profile_name = "ai_ml"
    elif any(keyword in text for keyword in gaming_keywords):
        profile_name = "gaming"
    elif any(keyword in text for keyword in creator_keywords):
        profile_name = "creator"
    elif any(keyword in text for keyword in programming_keywords):
        profile_name = "programming"
    elif any(keyword in text for keyword in office_keywords):
        profile_name = "office"
    else:
        profile_name = "balanced"

    profile = {
        "name": profile_name,
        "weights": dict(profiles[profile_name]["weights"]),
        "price_sensitivity": profiles[profile_name]["price_sensitivity"],
        "efficiency": profiles[profile_name]["efficiency"],
    }

    if any(keyword in text for keyword in ("battery", "portable", "travel", "long battery")):
        profile["weights"]["battery"] += 0.08
        profile["efficiency"] = min(1.0, profile["efficiency"] + 0.2)
    if any(keyword in text for keyword in ("4k", "oled", "color accurate", "high refresh")):
        profile["weights"]["display"] += 0.08
    if any(keyword in text for keyword in ("budget", "cheap", "affordable", "value")):
        profile["price_sensitivity"] = min(0.8, profile["price_sensitivity"] + 0.2)
    if any(keyword in text for keyword in ("high end", "premium", "powerful", "max performance")):
        profile["price_sensitivity"] = max(0.05, profile["price_sensitivity"] * 0.5)

    weight_total = sum(profile["weights"].values())
    if weight_total > 0:
        profile["weights"] = {
            category: weight / weight_total
            for category, weight in profile["weights"].items()
        }
    return profile


def _component_metrics(
    catalog_by_category: dict[str, list[dict[str, Any]]],
    efficiency_weight: float,
) -> dict[str, dict[int, float]]:
    metrics: dict[str, dict[int, float]] = {}

    processors = catalog_by_category.get("processor", [])
    if processors:
        perf_values = [item["attributes"].get("performance_score", 0) for item in processors]
        tdp_values = [item["attributes"].get("tdp_w", 0) for item in processors]
        min_perf, max_perf = min(perf_values), max(perf_values)
        min_tdp, max_tdp = min(tdp_values), max(tdp_values)
        metrics["processor"] = {}
        for item in processors:
            attrs = item["attributes"]
            perf = _normalize(attrs.get("performance_score", 0), min_perf, max_perf)
            efficiency = 1.0 - _normalize(attrs.get("tdp_w", 0), min_tdp, max_tdp)
            metrics["processor"][item["id"]] = (
                1.0 - efficiency_weight
            ) * perf + efficiency_weight * efficiency

    gpus = catalog_by_category.get("gpu", [])
    if gpus:
        perf_values = [item["attributes"].get("performance_score", 0) for item in gpus]
        tdp_values = [item["attributes"].get("tdp_w", 0) for item in gpus]
        min_perf, max_perf = min(perf_values), max(perf_values)
        min_tdp, max_tdp = min(tdp_values), max(tdp_values)
        metrics["gpu"] = {}
        for item in gpus:
            attrs = item["attributes"]
            perf = _normalize(attrs.get("performance_score", 0), min_perf, max_perf)
            efficiency = 1.0 - _normalize(attrs.get("tdp_w", 0), min_tdp, max_tdp)
            metrics["gpu"][item["id"]] = (
                1.0 - efficiency_weight
            ) * perf + efficiency_weight * efficiency

    rams = catalog_by_category.get("ram", [])
    if rams:
        capacities = [item["attributes"].get("capacity_gb", 0) for item in rams]
        speeds = [item["attributes"].get("speed_mt_s", 0) for item in rams]
        latencies = [item["attributes"].get("latency_cl", 0) for item in rams]
        metrics["ram"] = {}
        for item in rams:
            attrs = item["attributes"]
            capacity = _normalize(attrs.get("capacity_gb", 0), min(capacities), max(capacities))
            speed = _normalize(attrs.get("speed_mt_s", 0), min(speeds), max(speeds))
            latency = 1.0 - _normalize(attrs.get("latency_cl", 0), min(latencies), max(latencies))
            metrics["ram"][item["id"]] = 0.5 * capacity + 0.35 * speed + 0.15 * latency

    storage_items = catalog_by_category.get("storage", [])
    if storage_items:
        capacities = [item["attributes"].get("capacity_gb", 0) for item in storage_items]
        read_speeds = [item["attributes"].get("read_mb_s", 0) for item in storage_items]
        metrics["storage"] = {}
        for item in storage_items:
            attrs = item["attributes"]
            capacity = _normalize(attrs.get("capacity_gb", 0), min(capacities), max(capacities))
            read_speed = _normalize(attrs.get("read_mb_s", 0), min(read_speeds), max(read_speeds))
            nvme_bonus = 1.0 if attrs.get("interface") == "NVMe" else 0.0
            metrics["storage"][item["id"]] = (
                0.35 * capacity + 0.45 * read_speed + 0.20 * nvme_bonus
            )

    displays = catalog_by_category.get("display", [])
    if displays:
        pixels = [
            item["attributes"].get("width_px", 0) * item["attributes"].get("height_px", 0)
            for item in displays
        ]
        refreshes = [item["attributes"].get("refresh_rate_hz", 0) for item in displays]
        brightness = [item["attributes"].get("brightness_nits", 0) for item in displays]
        metrics["display"] = {}
        for item in displays:
            attrs = item["attributes"]
            resolution = _normalize(
                attrs.get("width_px", 0) * attrs.get("height_px", 0),
                min(pixels),
                max(pixels),
            )
            refresh = _normalize(attrs.get("refresh_rate_hz", 0), min(refreshes), max(refreshes))
            panel = 1.0 if attrs.get("panel_type") == "OLED" else 0.65
            nits = _normalize(attrs.get("brightness_nits", 0), min(brightness), max(brightness))
            metrics["display"][item["id"]] = (
                0.35 * resolution + 0.35 * refresh + 0.20 * panel + 0.10 * nits
            )

    batteries = catalog_by_category.get("battery", [])
    if batteries:
        capacities = [item["attributes"].get("capacity_wh", 0) for item in batteries]
        weights = [item["attributes"].get("weight_g", 0) for item in batteries]
        metrics["battery"] = {}
        for item in batteries:
            attrs = item["attributes"]
            capacity = _normalize(
                attrs.get("capacity_wh", 0), min(capacities), max(capacities)
            )
            lightness = 1.0 - _normalize(attrs.get("weight_g", 0), min(weights), max(weights))
            metrics["battery"][item["id"]] = 0.8 * capacity + 0.2 * lightness

    for category in ("motherboard", "processor", "ram", "storage", "gpu", "display", "battery"):
        metrics.setdefault(category, {})
    return metrics


def _rank_deterministic_candidates(
    requirements: str,
    budget_inr: float,
    catalog_by_category: dict[str, list[dict[str, Any]]],
) -> tuple[
    list[tuple[float, int, dict[str, int]]],
    tuple[int, dict[str, int]] | None,
    dict[str, Any],
]:
    profile = _profile_from_requirements(requirements)
    weights = profile["weights"]
    price_sensitivity = profile["price_sensitivity"]
    metrics = _component_metrics(catalog_by_category, profile["efficiency"])

    processors = catalog_by_category.get("processor", [])
    motherboards = catalog_by_category.get("motherboard", [])
    rams = catalog_by_category.get("ram", [])
    storages = catalog_by_category.get("storage", [])
    gpus = catalog_by_category.get("gpu", [])
    displays = catalog_by_category.get("display", [])
    batteries = catalog_by_category.get("battery", [])

    def score_configuration(
        selected: dict[str, dict[str, Any]], total_price: float
    ) -> float:
        performance = sum(
            weights.get(category, 0.0) * metrics.get(category, {}).get(component["id"], 0.0)
            for category, component in selected.items()
        )
        price_penalty = price_sensitivity * (total_price / max(budget_inr, 1.0))
        return performance - price_penalty

    candidates: list[tuple[float, int, dict[str, int]]] = []
    cheapest_valid: tuple[int, dict[str, int]] | None = None

    for cpu in processors:
        cpu_attrs = cpu["attributes"]
        for motherboard in motherboards:
            mb_attrs = motherboard["attributes"]
            if cpu_attrs.get("platform") != mb_attrs.get("platform"):
                continue
            base_cpu_mb = cpu["price_inr"] + motherboard["price_inr"]
            for ram in rams:
                ram_attrs = ram["attributes"]
                if ram_attrs.get("ram_type") != mb_attrs.get("ram_type"):
                    continue
                supported_cpu_ram = cpu_attrs.get("supported_ram_types") or []
                if supported_cpu_ram and ram_attrs.get("ram_type") not in supported_cpu_ram:
                    continue
                if ram_attrs.get("capacity_gb", 0) > mb_attrs.get("max_ram_gb", 0):
                    continue
                if mb_attrs.get("ram_slots") and ram_attrs.get("modules", 1) > mb_attrs.get("ram_slots", 0):
                    continue
                base_ram = base_cpu_mb + ram["price_inr"]
                for storage in storages:
                    storage_attrs = storage["attributes"]
                    if storage_attrs.get("interface") not in mb_attrs.get("storage_interfaces", []):
                        continue
                    base_storage = base_ram + storage["price_inr"]
                    for gpu in [None, *gpus]:
                        if gpu is not None:
                            gpu_attrs = gpu["attributes"]
                            if gpu_attrs.get("tdp_w", 0) > mb_attrs.get("max_gpu_tdp_w", 0):
                                continue
                            gpu_tdp = gpu_attrs.get("tdp_w", 0)
                            base_gpu = base_storage + gpu["price_inr"]
                        else:
                            if not cpu_attrs.get("integrated_graphics", False):
                                continue
                            gpu_tdp = 0
                            base_gpu = base_storage
                        required_wh = compatibility.required_battery_wh(
                            cpu_attrs.get("tdp_w", 0), gpu_tdp
                        )
                        for battery in batteries:
                            if battery["attributes"].get("capacity_wh", 0) < required_wh:
                                continue
                            base_battery = base_gpu + battery["price_inr"]
                            for display in displays:
                                total_price = base_battery + display["price_inr"]
                                selected: dict[str, dict[str, Any]] = {
                                    "processor": cpu,
                                    "motherboard": motherboard,
                                    "ram": ram,
                                    "storage": storage,
                                    "display": display,
                                    "battery": battery,
                                }
                                if gpu is not None:
                                    selected["gpu"] = gpu
                                component_ids = {
                                    category: item["id"] for category, item in selected.items()
                                }
                                if cheapest_valid is None or total_price < cheapest_valid[0]:
                                    cheapest_valid = (total_price, component_ids)
                                if total_price > budget_inr:
                                    continue
                                score = score_configuration(selected, total_price)
                                candidates.append((score, total_price, component_ids))

    candidates.sort(
        key=lambda item: (
            -item[0],
            item[1],
            tuple(sorted(item[2].items())),
        )
    )
    return candidates, cheapest_valid, profile


def _deterministic_rationale(
    profile: dict[str, Any],
    validation: dict[str, Any],
    rank: int | None = None,
) -> str:
    selected = validation["selected_components"]
    names = ", ".join(f"{category}: {component['name']}" for category, component in selected.items())
    if not names:
        return "No compatible configuration could be assembled from the synthetic catalog."
    prefix = f"Rank {rank} " if rank is not None else ""
    return (
        f"{prefix}deterministic '{profile['name']}' profile selection: {names}. "
        f"Total INR {validation['total_price_inr']}. "
        f"Matches the requested {profile['name']} profile and fits the budget."
    )


def _recommendation_item(
    validation: dict[str, Any],
    rationale: str,
    score: float | None = None,
) -> dict[str, Any]:
    return {
        "selected_components": validation["selected_components"],
        "total_price_inr": validation["total_price_inr"],
        "valid": validation["valid"],
        "compatibility_errors": validation["compatibility_errors"],
        "warnings": validation["warnings"],
        "rationale": rationale,
        "score": round(score, 6) if score is not None else None,
    }


def _build_response(
    *,
    requirements: str,
    budget_inr: float,
    provider: str,
    ai_used: bool,
    fallback_reason: str | None,
    validation: dict[str, Any],
    rationale: str,
    recommendations: list[dict[str, Any]] | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    return {
        "requirements": requirements,
        "budget_inr": budget_inr,
        "provider": provider,
        "ai_used": ai_used,
        "fallback_reason": fallback_reason,
        "selected_components": validation["selected_components"],
        "total_price_inr": validation["total_price_inr"],
        "valid": validation["valid"],
        "compatibility_errors": validation["compatibility_errors"],
        "warnings": validation["warnings"],
        "rationale": rationale,
        "recommendations": recommendations or [],
        "reason": reason,
    }


def recommend_configuration(
    requirements: str,
    budget_inr: float,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    catalog.ensure_database(db_path)
    catalog_by_category = catalog.get_catalog_by_category(db_path)

    fallback_reason: str | None = None
    try:
        ai_selection, ai_rationale = ai_provider.generate_ai_selection(
            requirements,
            budget_inr,
            catalog_by_category,
        )
        ai_validation = compatibility.validate_configuration(
            ai_selection,
            budget_inr=budget_inr,
            db_path=db_path,
        )
        if ai_validation["valid"]:
            rationale = (
                ai_rationale.strip()
                if isinstance(ai_rationale, str) and ai_rationale.strip()
                else "Cloud AI selected a configuration that passed deterministic validation."
            )
            return _build_response(
                requirements=requirements,
                budget_inr=budget_inr,
                provider="cloud-ai",
                ai_used=True,
                fallback_reason=None,
                validation=ai_validation,
                rationale=rationale,
                recommendations=[_recommendation_item(ai_validation, rationale)],
            )
        violated_rules = {
            error["rule"] for error in ai_validation["compatibility_errors"]
        }
        fallback_reason = (
            "AI selection failed compatibility validation: "
            + ", ".join(sorted(violated_rules))
        )
    except Exception as exc:
        fallback_reason = f"AI provider unavailable or returned invalid output: {exc}"

    candidates, cheapest_valid, profile = _rank_deterministic_candidates(
        requirements,
        budget_inr,
        catalog_by_category,
    )

    recommendations: list[dict[str, Any]] = []
    top_validation: dict[str, Any] | None = None
    top_rationale = ""
    for score, _, candidate_ids in candidates:
        validation = compatibility.validate_configuration(
            candidate_ids,
            budget_inr=budget_inr,
            db_path=db_path,
        )
        if not validation["valid"] or validation["compatibility_errors"]:
            continue
        rationale = _deterministic_rationale(
            profile,
            validation,
            rank=len(recommendations) + 1,
        )
        if top_validation is None:
            top_validation = validation
            top_rationale = rationale
        recommendations.append(_recommendation_item(validation, rationale, score=score))
        if len(recommendations) == 3:
            break

    if recommendations and top_validation is not None:
        return _build_response(
            requirements=requirements,
            budget_inr=budget_inr,
            provider="deterministic-fallback",
            ai_used=False,
            fallback_reason=fallback_reason,
            validation=top_validation,
            rationale=top_rationale,
            recommendations=recommendations,
        )

    if cheapest_valid is not None:
        validation = compatibility.validate_configuration(
            cheapest_valid[1],
            budget_inr=budget_inr,
            db_path=db_path,
        )
        reason = (
            "No compatible configuration could be assembled within the "
            f"INR {int(budget_inr)} budget. The closest compatible configuration "
            f"costs INR {cheapest_valid[0]} and exceeds the budget."
        )
    else:
        validation = compatibility.validate_configuration(
            {},
            budget_inr=budget_inr,
            db_path=db_path,
        )
        reason = "No compatible configuration could be assembled from the synthetic catalog."

    return _build_response(
        requirements=requirements,
        budget_inr=budget_inr,
        provider="deterministic-fallback",
        ai_used=False,
        fallback_reason=fallback_reason,
        validation=validation,
        rationale=reason,
        recommendations=[],
        reason=reason,
    )
