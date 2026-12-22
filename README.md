# AI Product Configuration Assistant

A synthetic laptop component catalog, deterministic compatibility engine, optional free cloud AI recommendation layer, and Streamlit UI for configuring laptops within an INR budget.

> **Synthetic data notice:** Every component, specification, compatibility attribute, and INR price in this repository is invented demo data. Nothing here is a real product listing, quotation, or purchase recommendation. Verify real specifications and prices before buying anything.

## Features

- SQLite product catalog automatically seeded with synthetic laptop components:
  - 5 processors
  - 6 motherboards
  - 8 RAM kits
  - 6 storage drives
  - 4 GPUs
  - 4 displays
  - 4 batteries
- Deterministic compatibility and budget validation that identifies the exact violated rule.
- AI configuration assistant using a free public cloud AI endpoint with **no API key or required environment variables**, plus a deterministic fallback that always works offline.
- Every AI recommendation is re-validated by the deterministic rules engine before being returned.
- Streamlit UI with requirements input, INR budget slider, component selectors, compatibility errors, price breakdown, alternatives, and JSON export.
- Full pytest suite with mocked AI provider tests and isolated temporary SQLite databases.

## Architecture

```mermaid
flowchart LR
    UI[Streamlit UI<br/>ui/streamlit_app.py] -->|HTTP JSON| API[FastAPI routes<br/>app/api]
    API --> CAT[Catalog service<br/>app/services/catalog.py]
    API --> VAL[Deterministic compatibility engine<br/>app/services/compatibility.py]
    API --> REC[Recommendation service<br/>app/services/recommendations.py]
    REC --> AI[Free cloud AI endpoint<br/>no API key required]
    REC -->|invalid / unavailable| DET[Deterministic profile scorer<br/>keyword profiles + catalog scoring]
    REC --> VAL
    VAL --> CAT
    CAT --> DB[(SQLite catalog<br/>data/catalog.db)]
    API --> SCHEMAS[Pydantic schemas<br/>app/models]
```

Flow summary:

1. The catalog service creates and seeds the SQLite database on first use.
2. `POST /configurations/validate` loads selected component IDs and runs deterministic rules.
3. `POST /assistant/recommend` asks the cloud AI for a catalog-ID selection, validates it, and falls back to deterministic selection if the AI is unavailable, malformed, or incompatible.
4. The Streamlit UI calls only the FastAPI endpoints and exports the selected configuration as JSON.

## Project Structure

```text
app/
  api/                  FastAPI routers
  database/             SQLite connection, schema, and synthetic seed data
  models/               Pydantic request/response schemas
  services/
    catalog.py          Catalog queries and automatic seeding
    compatibility.py    Deterministic compatibility and budget rules
    ai_provider.py      Env-var-free cloud AI client and response parser
    recommendations.py  AI orchestration, validation, deterministic fallback
  main.py               FastAPI app
tests/                  Pytest suite
ui/streamlit_app.py     Streamlit frontend
.github/workflows/ci.yml
requirements.txt
.env.example
```

## Ubuntu Setup

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
```

No environment variables or API keys are required. Optional settings are documented in `.env.example` and can be exported in your shell.

## Termux Setup (Android)

```bash
pkg update && pkg upgrade -y
pkg install -y python python-pip sqlite
python -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
```

If a dependency needs to be built on your device, install build tooling with `pkg install -y build-essential rust binutils` and retry. Termux users can run the backend and UI in separate sessions:

```bash
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
.venv/bin/streamlit run ui/streamlit_app.py --server.headless true
```

## Run the Application

Start the FastAPI backend:

```bash
.venv/bin/uvicorn app.main:app --reload
```

Start the Streamlit UI in another terminal:

```bash
.venv/bin/streamlit run ui/streamlit_app.py
```

The UI defaults to `http://127.0.0.1:8000`; override it in the sidebar or with `API_BASE_URL`.

## Test

```bash
.venv/bin/pytest -q
```

Each test uses a temporary SQLite database via `PRODUCT_DB_PATH`, so the default `data/catalog.db` is not polluted.

## API Documentation

Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

### `GET /health`

```json
{"status": "ok"}
```

### `GET /products`

Returns every catalog component as a list. Supports optional `category` and `max_price_inr` query parameters.

### `GET /components`

Returns catalog components. Supports:

- `category`: singular category or alias, for example `processor`, `motherboard`, `ram`, `storage`, `gpu`, `display`, `battery`, `cpu`, `mobo`, `memory`
- `max_price_inr`: maximum price filter

Example:

```bash
curl "http://127.0.0.1:8000/components?category=ram"
```

Component shape:

```json
{
  "id": 17,
  "category": "ram",
  "name": "Kingston Fury Beast 16GB DDR5-5200",
  "brand": "Kingston",
  "price_inr": 5200,
  "attributes": {
    "ram_type": "DDR5",
    "capacity_gb": 16,
    "modules": 2,
    "speed_mt_s": 5200,
    "latency_cl": 40,
    "form_factor": "DIMM"
  }
}
```

### `GET /components/{id}`

Returns one component or `404` if it does not exist.

### `POST /configurations/validate`

Validates a selection against the deterministic compatibility engine and optional INR budget.

Request (use `processor` as the canonical processor field; legacy aliases such as `cpu` are normalized for compatibility):

```json
{
  "components": {
    "processor": 1,
    "motherboard": 8,
    "ram": 17,
    "storage": 23,
    "gpu": 27,
    "display": 30,
    "battery": 36
  },
  "budget_inr": 100000
}
```

Example response:

```json
{
  "valid": true,
  "selected_components": {
    "processor": {"id": 1, "name": "Intel Core i5-12400F", "...": "..."},
    "motherboard": {"id": 8, "name": "MSI PRO B760M-A WIFI DDR5", "...": "..."}
  },
  "total_price_inr": 71200,
  "compatibility_errors": [],
  "warnings": []
}
```

Each error or warning has `rule`, `message`, and `components` fields. Example error:

```json
{
  "rule": "ram_type",
  "message": "RAM 'Corsair Vengeance LPX 16GB DDR4-3200' is DDR4, but motherboard 'MSI PRO B760M-A WIFI DDR5' requires DDR5.",
  "components": ["ram", "motherboard"]
}
```

Component IDs above match the default fresh seed; use `GET /components` to discover IDs if you use a custom database.

### `POST /assistant/recommend`

Request:

```json
{
  "requirements": "Gaming laptop with good battery life and NVMe storage",
  "budget_inr": 100000
}
```

Response fields:

- `provider`: `cloud-ai` or `deterministic-fallback`
- `ai_used`: boolean
- `fallback_reason`: why the fallback was used, or `null`
- `selected_components`: full component objects keyed by category (best recommendation)
- `total_price_inr`: integer INR total
- `valid`, `compatibility_errors`, `warnings`: deterministic validation output
- `rationale`: explanation of the selection
- `recommendations`: ranked list of up to 3 valid configurations within budget, each with components, price, validation result, rationale, and score
- `reason`: explicit explanation when no valid configuration fits the budget, otherwise `null`

When the deterministic fallback is active, `provider` is `deterministic-fallback` and `ai_used` is `false`. The fallback queries the SQLite catalog, generates compatible candidates, validates each candidate through the compatibility engine, enforces `budget_inr`, and ranks valid configurations before returning up to 3 recommendations.

## Deterministic Compatibility Rules

The rules engine in `app/services/compatibility.py` checks:

| Rule | What it checks |
| --- | --- |
| `missing_component` | Required categories: processor, motherboard, ram, storage, display, battery. GPU is optional. |
| `cpu_motherboard_platform` | CPU platform/socket must match motherboard platform. |
| `ram_type` | RAM type must match motherboard RAM type and be supported by the CPU. |
| `max_ram_capacity` | Total RAM capacity must not exceed motherboard maximum. |
| `ram_slots` | RAM kit module count must fit motherboard RAM slots. |
| `gpu_power` | GPU TDP must not exceed motherboard supported GPU power limit. |
| `battery_capacity` | Battery Wh must meet the minimum derived from CPU TDP and optional GPU TDP. |
| `storage_interface` | Storage interface must be listed in motherboard supported interfaces. |
| `budget_inr` | Total price must not exceed `budget_inr` when provided. |
| `unknown_component`, `component_category_mismatch`, `invalid_category` | Invalid IDs or category mappings are rejected explicitly. |

Warnings include `gpu_clearance`, `integrated_graphics` (no GPU and CPU has no iGPU), and `budget_headroom` (less than 5% budget remaining).

Battery requirement formula:

```text
required_wh = 45 (+ 10 if CPU TDP >= 100W)
if GPU present: required_wh = max(required_wh, 45 + 0.2 * GPU TDP)
round required_wh up to the next Wh
```

## AI vs Deterministic Rules

**What AI does**

- `app/services/ai_provider.py` sends a compact catalog and the user's requirements and budget to a free public cloud endpoint (`https://text.pollinations.ai/openai`) using a standard-library HTTP request. It needs no API key and no required environment variables.
- The AI is asked to return strict JSON mapping categories to catalog component IDs plus a short rationale.
- The response is parsed, all IDs are checked against the catalog, and the selection is passed to the deterministic compatibility engine including the budget.

**What deterministic rules do**

- The compatibility engine is always the source of truth for validity, price totals, errors, and warnings.
- If the AI endpoint is offline, rate-limited, disabled with `AI_DISABLED=1`, returns malformed JSON, selects unknown IDs, or returns an incompatible/over-budget configuration, the assistant automatically uses the deterministic fallback.
- The deterministic fallback (`app/services/recommendations.py`) maps keywords such as gaming, video editing, AI/ML, programming, and office/student usage to weighted component profiles, normalizes technical attributes, searches compatible catalog combinations within the budget, and returns the highest-scoring valid configuration. It never needs network access.
- The response reports whether AI was used via `provider`, `ai_used`, and `fallback_reason`.

## Optional Environment Variables

No variables are required.

| Variable | Default | Purpose |
| --- | --- | --- |
| `PRODUCT_DB_PATH` | `data/catalog.db` | SQLite catalog path |
| `API_BASE_URL` | `http://127.0.0.1:8000` | Streamlit backend URL |
| `AI_DISABLED` | `0` | Set to `1` to skip cloud AI and use deterministic fallback |
| `AI_ENDPOINT` | `https://text.pollinations.ai/openai` | Optional OpenAI-compatible chat endpoint |
| `AI_MODEL` | `openai` | Model name sent to the endpoint |
| `AI_TIMEOUT_SECONDS` | `12` | Cloud AI request timeout |

## License

MIT. See [LICENSE](LICENSE).
