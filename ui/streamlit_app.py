from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import httpx
import streamlit as st

CATEGORY_ORDER = [
    "processor",
    "motherboard",
    "ram",
    "storage",
    "gpu",
    "display",
    "battery",
]
CATEGORY_LABELS = {
    "processor": "Processor (CPU)",
    "motherboard": "Motherboard",
    "ram": "Memory (RAM)",
    "storage": "Storage",
    "gpu": "Graphics (GPU, optional)",
    "display": "Display",
    "battery": "Battery",
}


def format_specs(category: str, attributes: dict) -> str:
    if category == "processor":
        igpu = "iGPU" if attributes.get("integrated_graphics") else "no iGPU"
        return (
            f"{attributes.get('platform')} | {attributes.get('cores')}C/"
            f"{attributes.get('threads')}T | {attributes.get('tdp_w')}W | {igpu}"
        )
    if category == "motherboard":
        interfaces = "/".join(attributes.get("storage_interfaces", []))
        return (
            f"{attributes.get('platform')} | {attributes.get('ram_type')} | "
            f"max {attributes.get('max_ram_gb')}GB | {attributes.get('form_factor')} | "
            f"{interfaces}"
        )
    if category == "ram":
        return (
            f"{attributes.get('ram_type')} | {attributes.get('capacity_gb')}GB | "
            f"{attributes.get('speed_mt_s')} MT/s | {attributes.get('modules')} module(s)"
        )
    if category == "storage":
        return (
            f"{attributes.get('interface')} | {attributes.get('capacity_gb')}GB | "
            f"{attributes.get('read_mb_s')} MB/s read"
        )
    if category == "gpu":
        return (
            f"{attributes.get('vram_gb')}GB VRAM | {attributes.get('tdp_w')}W | "
            f"{attributes.get('length_mm')}mm"
        )
    if category == "display":
        return (
            f"{attributes.get('size_inches')}\" | {attributes.get('resolution')} | "
            f"{attributes.get('refresh_rate_hz')}Hz | {attributes.get('panel_type')}"
        )
    if category == "battery":
        return (
            f"{attributes.get('capacity_wh')}Wh | {attributes.get('cells')} cells | "
            f"{attributes.get('weight_g')}g"
        )
    return ""


def component_label(component: dict) -> str:
    specs = format_specs(component["category"], component["attributes"])
    return f"{component['name']} — INR {component['price_inr']:,} — {specs}"


def api_request(
    method: str,
    base_url: str,
    path: str,
    payload: dict | None = None,
) -> dict | list:
    url = f"{base_url.rstrip('/')}{path}"
    try:
        response = httpx.request(method, url, json=payload, timeout=30.0)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text
        try:
            detail = exc.response.json().get("detail", detail)
        except ValueError:
            pass
        raise RuntimeError(f"API error {exc.response.status_code}: {detail}") from exc
    except httpx.RequestError as exc:
        raise RuntimeError(f"Could not reach FastAPI at {url}: {exc}") from exc


def build_alternatives(
    components_by_category: dict[str, list[dict]],
    selected_ids: dict[str, int],
) -> dict[str, list[dict]]:
    alternatives: dict[str, list[dict]] = {}
    for category in CATEGORY_ORDER:
        components = components_by_category.get(category, [])
        selected_id = selected_ids.get(category)
        selected_price = next(
            (item["price_inr"] for item in components if item["id"] == selected_id),
            0,
        )
        options = []
        for component in components:
            if component["id"] == selected_id:
                continue
            options.append(
                {
                    "id": component["id"],
                    "name": component["name"],
                    "price_inr": component["price_inr"],
                    "price_difference_inr": component["price_inr"] - selected_price,
                    "specs": format_specs(category, component["attributes"]),
                }
            )
        options.sort(key=lambda item: (abs(item["price_difference_inr"]), item["price_inr"]))
        alternatives[category] = options
    return alternatives


def build_export_payload(
    *,
    requirements: str,
    budget_inr: float,
    selected_ids: dict[str, int],
    validation: dict | None,
    recommendation: dict | None,
    components_by_category: dict[str, list[dict]],
) -> dict:
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "requirements": requirements,
        "budget_inr": budget_inr,
        "selected_component_ids": selected_ids,
        "validation": validation,
        "recommendation": recommendation,
        "alternatives": build_alternatives(components_by_category, selected_ids),
        "data_notice": "All catalog components and INR prices are synthetic demo data.",
    }


def main() -> None:
    st.set_page_config(
        page_title="AI Product Configuration Assistant",
        page_icon="🛠️",
        layout="wide",
    )

    st.title("AI Product Configuration Assistant")
    st.caption(
        "Synthetic laptop components with INR pricing. Compatibility is always checked by the "
        "deterministic rules engine, even when cloud AI is used for recommendations."
    )

    with st.sidebar:
        st.header("Connection")
        base_url = st.text_input(
            "FastAPI base URL",
            value=os.getenv("API_BASE_URL", "http://127.0.0.1:8000"),
        )
        if st.button("Refresh catalog"):
            st.cache_data.clear()
            st.rerun()
        st.markdown("Start the backend with:")
        st.code(
            ".venv/bin/uvicorn app.main:app --reload\n"
            ".venv/bin/streamlit run ui/streamlit_app.py",
            language="bash",
        )

    try:
        components = api_request("GET", base_url, "/components")
    except RuntimeError as exc:
        st.error(str(exc))
        st.stop()

    components_by_category: dict[str, list[dict]] = {category: [] for category in CATEGORY_ORDER}
    for component in components:
        components_by_category.setdefault(component["category"], []).append(component)

    st.header("1. Requirements and budget")
    requirements = st.text_area(
        "Describe your requirements",
        value="Gaming laptop with good battery life and NVMe storage",
        height=90,
        placeholder="e.g. video editing, programming, office work, gaming, long battery life",
    )
    budget_inr = st.slider(
        "Budget (INR)",
        min_value=20000,
        max_value=300000,
        value=100000,
        step=1000,
    )
    if st.button("Get AI recommendation", type="primary"):
        try:
            recommendation = api_request(
                "POST",
                base_url,
                "/assistant/recommend",
                {"requirements": requirements, "budget_inr": budget_inr},
            )
            st.session_state["recommendation"] = recommendation
            for category, component in recommendation["selected_components"].items():
                if category in CATEGORY_ORDER:
                    st.session_state[f"component_{category}"] = component["id"]
            if "gpu" not in recommendation["selected_components"]:
                st.session_state["component_gpu"] = 0
        except RuntimeError as exc:
            st.error(str(exc))

    recommendation = st.session_state.get("recommendation")
    if recommendation:
        st.subheader("AI recommendation")
        if recommendation.get("fallback_reason"):
            st.warning(
                f"Provider: {recommendation['provider']} — {recommendation['fallback_reason']}"
            )
        else:
            st.success(f"Provider: {recommendation['provider']}")
        st.write(recommendation["rationale"])
        st.caption(
            f"Recommended total: INR {recommendation['total_price_inr']:,} | "
            f"Valid: {recommendation['valid']}"
        )
        recommendations = recommendation.get("recommendations", [])
        if len(recommendations) > 1:
            st.subheader("Ranked recommendations")
            for index, item in enumerate(recommendations, start=1):
                st.markdown(
                    f"**{index}. INR {item['total_price_inr']:,}** — {item['rationale']}"
                )

    st.header("2. Component selection")
    selected_ids: dict[str, int] = {}
    columns = st.columns(2)
    for index, category in enumerate(CATEGORY_ORDER):
        options = components_by_category.get(category, [])
        with columns[index % 2]:
            if category == "gpu":
                gpu_options = [0] + [component["id"] for component in options]
                gpu_lookup = {component["id"]: component for component in options}
                current = st.session_state.get("component_gpu", 0)
                if current not in gpu_options:
                    current = 0
                selected_value = st.selectbox(
                    CATEGORY_LABELS[category],
                    options=gpu_options,
                    index=gpu_options.index(current),
                    format_func=lambda value: (
                        "No dedicated GPU (use integrated graphics)"
                        if value == 0
                        else component_label(gpu_lookup[value])
                    ),
                    key="component_gpu",
                )
                if selected_value:
                    selected_ids[category] = selected_value
            else:
                option_ids = [component["id"] for component in options]
                lookup = {component["id"]: component for component in options}
                current = st.session_state.get(f"component_{category}")
                if current not in option_ids:
                    current = option_ids[0] if option_ids else None
                selected_value = st.selectbox(
                    CATEGORY_LABELS[category],
                    options=option_ids,
                    index=option_ids.index(current) if current in option_ids else 0,
                    format_func=lambda value, lookup=lookup: component_label(lookup[value]),
                    key=f"component_{category}",
                )
                if selected_value is not None:
                    selected_ids[category] = selected_value

    st.header("3. Compatibility and price")
    validation = None
    try:
        validation = api_request(
            "POST",
            base_url,
            "/configurations/validate",
            {"components": selected_ids, "budget_inr": budget_inr},
        )
    except RuntimeError as exc:
        st.error(str(exc))

    if validation:
        total_price = validation["total_price_inr"]
        metric_cols = st.columns(3)
        metric_cols[0].metric("Total price", f"INR {total_price:,}")
        metric_cols[1].metric("Budget", f"INR {int(budget_inr):,}")
        remaining = budget_inr - total_price
        metric_cols[2].metric(
            "Remaining" if remaining >= 0 else "Over budget",
            f"INR {abs(remaining):,.0f}",
        )
        st.progress(min(max(total_price / budget_inr, 0.0), 1.0))

        if validation["valid"]:
            st.success("Configuration is compatible.")
        else:
            st.error(
                f"{len(validation['compatibility_errors'])} compatibility error(s) found."
            )
            for error in validation["compatibility_errors"]:
                st.error(f"[{error['rule']}] {error['message']}")

        for warning in validation["warnings"]:
            st.warning(f"[{warning['rule']}] {warning['message']}")

        selected_components = validation.get("selected_components", {})
        if selected_components:
            st.subheader("Price breakdown")
            breakdown_rows = [
                {
                    "Category": category,
                    "Component": component["name"],
                    "Price (INR)": component["price_inr"],
                }
                for category, component in selected_components.items()
            ]
            breakdown_rows.append(
                {"Category": "TOTAL", "Component": "", "Price (INR)": total_price}
            )
            st.dataframe(breakdown_rows, hide_index=True, use_container_width=True)

        st.subheader("4. Alternatives")
        alternatives = build_alternatives(components_by_category, selected_ids)
        for category in CATEGORY_ORDER:
            options = alternatives.get(category, [])
            if not options:
                continue
            with st.expander(f"Alternatives for {CATEGORY_LABELS[category]}"):
                rows = [
                    {
                        "Component": option["name"],
                        "Price (INR)": option["price_inr"],
                        "Difference (INR)": option["price_difference_inr"],
                        "Specs": option["specs"],
                    }
                    for option in options
                ]
                st.dataframe(rows, hide_index=True, use_container_width=True)

    st.header("5. Export")
    export_payload = build_export_payload(
        requirements=requirements,
        budget_inr=budget_inr,
        selected_ids=selected_ids,
        validation=validation,
        recommendation=recommendation,
        components_by_category=components_by_category,
    )
    export_json = json.dumps(export_payload, indent=2)
    st.download_button(
        "Download configuration JSON",
        data=export_json,
        file_name="product_configuration.json",
        mime="application/json",
    )
    with st.expander("Preview JSON export"):
        st.code(export_json, language="json")


if __name__ == "__main__":
    main()
