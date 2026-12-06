# GeoDrishti: Autonomous Multi-Agent Geospatial Assistant

GeoDrishti is an AI-first geospatial assistant that monitors riverine bankline erosion, seasonal flooding and live vegetation/water indices on **Majuli Island, Assam, India**, the world's largest river island. You ask a question in plain language, and three cooperating AI agents interpret it, analyse satellite-derived data and return a risk assessment with a mitigation plan.

It was developed as a research prototype under **NIT Silchar Research**.

Authors: **Anubhav** and **Subhasish Dey**

The stack has four parts:

- a React interactive map and chat interface
- a Django REST Framework backend
- a local Model Context Protocol (MCP) server wrapping SQLite metrics
- a multi-agent pipeline built on the Google Agent Development Kit (ADK) and the Gemini API

---

## Key Features

- **Three-agent pipeline.** Each request is parsed, validated, analysed and planned in sequence by a GIS Operator, an Environmental Analyst and a Resource Planner.
- **Real satellite-derived history.** Bankline erosion maps and SAR flood inundation polygons (2018-2025) come from Sentinel-2 dry-season water-boundary analysis.
- **Local and global modes.** Majuli queries use the historical database. Any other coordinates switch automatically to live Google Earth Engine telemetry (NDVI/NDWI).
- **Automated mitigation plans.** Geo-bag counts, bamboo tonnage and an INR budget are estimated from deterministic land-loss calculations.
- **Simulated emergency dispatch.** Say "email this report to DDMA" and a mock dispatch service runs and shows a toast notification.
- **Dynamic visualisation.** The map flies to the queried location, the timeline slider updates, and the UI adapts to the parameters the agent extracted.

---

## Architecture

```mermaid
flowchart TD
    UI["React frontend<br/>(chat drawer + Leaflet map)"] -->|user query| API["Django REST backend<br/>(api/views.py)"]
    API --> ADK["Google ADK workflow"]
    ADK --> S1["1. Input sanitisation gate"]
    S1 --> A["2. Agent A: GIS Operator"]
    A --> S2["3. Bounds check and capping"]
    S2 --> MCP["4. MCP server subprocess<br/>(stdio JSON-RPC)"]
    MCP --> B["5. Agent B: Environmental Analyst"]
    B --> C["6. Agent C: Resource Planner"]
    C -->|final response| UI
```

### The three agents

| Agent | Role |
|---|---|
| **A: GIS Operator** | Turns the query into structured geospatial parameters (`GISParams`): resolves locations to coordinates and clamps the time range to a maximum of 5 years. If the query is gibberish or off-topic, it returns a clarification request instead. |
| **B: Environmental Analyst** | Reviews Earth Engine indices (NDVI/NDWI) and database metrics, then produces a formal `RiskReport`. It keeps historical metrics separate from live snapshots, aggregates multi-year statistics and uses the severity computed in Python. |
| **C: Resource Planner** | Produces a `ResourcePlan`. For global live-telemetry queries it skips the calculation. Otherwise it calls `calculate_mitigation_cost` to estimate materials and budget. |

---

## Reliability and Security Guardrails

- **Prompt-injection sanitiser.** Queries are scanned for injection signatures such as "ignore instructions" or "system prompt". A flagged query aborts execution early.
- **Off-topic and gibberish handling.** If Agent A finds no place or coordinate, the system skips all Earth Engine and database calls, returns a clarification request and clears all prior analysis state.
- **Deterministic severity.** Severity is computed in Python from total hectares lost, and Agent B must report that value:

  | Hectares lost | Severity |
  |---|---|
  | `> 1000` | HIGH |
  | `> 300` | MEDIUM |
  | `>= 0` | LOW |

- **Session leak protection.** The ADK engine updates session state with a merge-delta model. Every early-exit path explicitly sets `risk_report`, `resource_plan`, `mcp_payload` and `dispatch_confirmation` to `None`, so one query's data cannot leak into the next in the same session.

---

## Data and Methodology

Historical statistics (2018-2025) for Majuli Island are stored in the Django backend's SQLite database.

- **Method.** Water boundaries come from Google Earth Engine Sentinel-2 **dry-season (January-March) NDWI median composites**. Using the dry season separates long-term geomorphological erosion from temporary monsoon inundation.
- **Erosion vs. accretion.** In the `ErosionData` model, `hectares` holds erosion-only land loss. The signed `raw_delta_ha` holds net water-area change: positive values mean net land lost to water, negative values mean sandbar emergence and vegetation gain (accretion).

---

## Tech Stack

| Layer | Technologies |
|---|---|
| Frontend | React 19.2.4 (JSX), Vite 8.0.1, Leaflet 1.9.4, React-Leaflet 5.0.0, Recharts 3.8.1 |
| Backend | Django 6.0.6, Django REST Framework 3.17.1, SQLite |
| AI / agents | Google Agent Development Kit (ADK) 2.3.0, Gemini 3.1 Flash Lite API |
| MCP | FastMCP 3.4.2 (stdio JSON-RPC) |
| GIS telemetry | Google Earth Engine Python API |

---

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 18+
- A [Gemini API key](https://aistudio.google.com/)
- A Google Earth Engine service-account key (JSON)

### 1. Configure credentials

```bash
cp .env.example .env
```

Add your key to `.env`:

```env
GEMINI_API_KEY=your_gemini_api_key_here
```

Place your Earth Engine service-account key in the project root as `gee-credentials.json`. This filename is listed in `.gitignore`, so it won't be committed.

### 2. Run the backend

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
python backend/manage.py migrate
python backend/manage.py runserver
```

The API runs at `http://127.0.0.1:8000`.

### 3. Run the frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`, click **Ask Copilot** and start asking questions.

---

## Usage Examples

| Query | What it demonstrates |
|---|---|
| "Show me erosion risk for Majuli region in 2020" | Local database lookup. The year range syncs, the status card shows **HIGH**, and the mitigation plan is calculated for 1751.84 ha. |
| "Show me historical trends for Majuli from 2018 to 2022" | Multi-year aggregation. Erosion and accretion are summarised per year, cumulative loss is 1872.97 ha, and geo-bag allocations follow. |
| "Show me flood risk near Tokyo" | Global mode. The map flies to Tokyo, the database is skipped, and Earth Engine Sentinel-2 imagery is queried live for coordinates, scene date, NDVI and NDWI. |
| "Email this report to the District Disaster Management Authority" | Emergency dispatch. A simulated email is sent, session status updates and a toast confirms it. |

---

## Future Directions

- **Brahmaputra and Barak Valley expansion.** The architecture is region-agnostic. Swapping the static polygon files and extending the database bounds would let it monitor Kaziranga, Dibrugarh, the Barak Valley or the whole Brahmaputra Valley.
- **Real email dispatch.** The dispatch is simulated to keep demos reliable. The design can plug into a transactional mailer such as SendGrid or SMTP for production.