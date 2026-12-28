# Cold-Chain Logistics AI Agent

**An FDE-grade operational decision console for cold-chain fleet monitoring, route disruption analysis, and SOP-compliant incident response.**

The system combines live fleet telemetry, corridor conditions, compliance procedures, and a LangGraph-based LLM orchestrator in a Streamlit dispatch interface. It is designed to help operators move from an initial incident question to a clear, evidence-based action plan.

---

## Why This Project

Cold-chain failures can cause spoilage, regulatory exposure, missed delivery windows, and fleet-wide delays. This project demonstrates how a forward-deployed engineering team can combine enterprise data, external operational signals, and regulated procedures into one controlled AI workflow.

The agent:

- Queries an authorized fleet telemetry view rather than the raw source table
- Retrieves live corridor temperature and wind conditions
- Searches local cold-chain SOP sections for operational guidance
- Produces a concise executive summary and action plan
- Records tool calls and generated responses in an auditable SQL trail

---

## Operational Capabilities

### Dispatch Console

- Conversational incident investigation
- Active shipment and telemetry lookup
- GPS-based weather and corridor risk checks
- Temperature and cargo risk analysis
- SOP-backed remediation steps
- Visible tool inputs and raw tool outputs for traceability

### Security & Audit View

- Admin-authenticated review of `fde_views.agent_audit_log`
- Session-level execution trace
- Graph-node and tool-call history
- Timestamped payload and response records

### Enterprise Controls

- Read-only agent access to `fde_views.vw_active_fleet`
- Explicit denial of raw fleet table access
- SQL mutation blocking for the agent login
- Session-scoped LangGraph state
- Separate local and OpenAI embedding indexes
- Incremental policy ingestion with hash caching

---

## Architecture

```mermaid
flowchart LR
    U[Dispatcher] --> UI[Streamlit Dispatch Console]
    UI --> G[LangGraph Orchestrator]
    G --> R[LLM Reasoner]
    R --> T{Tool Selection}

    T --> SQL[SQL Telemetry Tool]
    T --> WX[Open-Meteo Corridor Tool]
    T --> SOP[SOP Compliance Tool]

    SQL --> V[fde_views.vw_active_fleet]
    WX --> API[Live Weather API]
    SOP --> DOC[Local SOP Documents]

    G --> A[fde_views.agent_audit_log]
```

### Agent Flow

1. The dispatcher submits an incident question in Streamlit.
2. LangGraph invokes the configured LLM reasoner.
3. The reasoner chooses one or more enterprise tools.
4. The tools return fleet, environmental, or compliance context.
5. The reasoner synthesizes the result into an operational report.
6. Inputs and outputs are written to the SQL audit table.

---

## Technology Stack

| Area | Technology |
|---|---|
| Interface | Streamlit |
| Agent orchestration | LangGraph |
| LLM integration | OpenAI-compatible APIs |
| Reasoner options | OpenAI, DeepSeek, or local Ollama |
| Telemetry database | PostgreSQL 16 |
| Database access | SQLAlchemy and Psycopg 3 |
| Vector ingestion | Pinecone and LangChain |
| Embeddings | Hugging Face BGE-M3 or OpenAI embeddings |
| Live corridor data | Open-Meteo |
| Deployment | Ubuntu, systemd, GitHub Actions |
| Language | Python 3.12 |

---

## Repository Structure

```text
.
├── src/
│   ├── ui.py                 # Streamlit console and audit interface
│   ├── orchestrator.py       # LangGraph agent and state machine
│   ├── agent_tools.py        # SQL, weather, and SOP tools
│   ├── database.py           # PostgreSQL engine configuration
│   └── prompts/
│       └── system_prompt.txt # Operational output contract
├── scripts/
│   ├── ingest_legacy_data.py # CSV to PostgreSQL ingestion
│   ├── ingest_sop_pinecone.py # SOP document parsing and vector ingestion
│   └── setup_security_and_view.sql
├── compose.yaml              # ARM64-compatible local PostgreSQL service
├── .env.example              # Local configuration template
├── data/
│   ├── raw/                  # Source fleet dataset
│   ├── policy/               # Cold-chain SOP documents
│   ├── source/               # Source metadata
│   └── cache/                # Incremental ingestion hashes
├── business_solution/        # Business presentation and TDD
├── docs/                     # Phased deployment instructions
└── .github/workflows/         # Manual deployment workflow
```

---

## Prerequisites

Before running the system, prepare:

- Python 3.12
- Docker Desktop for Apple Silicon (or another ARM64-compatible Docker runtime)
- PostgreSQL 16 (the included Compose service uses the official ARM64 image)
- A Pinecone API key for vector ingestion
- One supported reasoner configuration:
  - OpenAI
  - DeepSeek
  - Local Ollama

For the local BGE-M3 embedding path, the model may require an internet connection on first download.

---

## Configuration

Copy `.env.example` to `.env` and replace the database passwords and API-key placeholders. If you already have a `.env`, merge the PostgreSQL settings into it rather than overwriting it.

```dotenv
# PostgreSQL
DB_HOST=localhost
DB_PORT=5432
DB_NAME=cold_chain
DB_ADMIN_USER=postgres
DB_ADMIN_PASSWORD=your-strong-local-admin-password
DB_AGENT_USER=fde_agent
DB_AGENT_PASSWORD=your-different-agent-password

# Reasoner
Agent_llm=OLLAMA
OLLAMA_MODEL=qwen3:8b
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_API_KEY=ollama
OPENAI_API_KEY=your-openai-api-key
DEEPSEEK_API_KEY=your-deepseek-api-key

# Embeddings
Embeddings_model=LOCAL
Local_Embedding_Model=BAAI/bge-m3

# Pinecone
PINECONE_API_KEY=your-pinecone-api-key
```

The Compose service uses the administrator settings to initialize PostgreSQL. The application connects as `DB_AGENT_USER`; the audit view asks for the administrator credentials. Keep `DB_AGENT_USER` set to `fde_agent` to match the role and grants in the setup script.

### Reasoner Modes

| `Agent_llm` | Provider |
|---|---|
| `OLLAMA` | Local OpenAI-compatible endpoint |
| `OPENAI` | OpenAI |
| `DEEPSEEK` | DeepSeek API |

### Embedding Modes

| `Embeddings_model` | Index |
|---|---|
| `LOCAL` | `fde-sop-index-local` using BGE-M3 |
| `OPENAI` | `fde-sop-index-openai` using OpenAI embeddings |

---

## Installation

### 1. Create a virtual environment

```bash
python3.12 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

On Windows:

```powershell
py -3.12 -m venv venv
venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Start PostgreSQL

The PostgreSQL image supports Apple Silicon natively. Start the local database with:

```sh
docker compose up -d db
docker compose ps
```

The database port is bound to `127.0.0.1` and its data is persisted in a Docker volume.

### 3. Load fleet telemetry

```bash
python scripts/ingest_legacy_data.py
```

This loads the fleet CSV into the restricted `data_private.fleet_history_raw` schema.

### 4. Configure the database security layer

Apply the view, audit table, and read-only agent role:

```sh
docker compose exec -T db psql -U postgres -d cold_chain \
  < scripts/setup_security_and_view.sql
```

If you changed `DB_ADMIN_USER` or `DB_NAME`, use those values instead of `postgres` and `cold_chain`. Set the agent role’s password interactively:

```sh
docker compose exec db psql -U postgres -d cold_chain
```

At the `psql` prompt, run `\password fde_agent`, enter the same value as `DB_AGENT_PASSWORD`, then run `\q`.

Verify the role can read the view but cannot read the underlying table:

```sql
SELECT * FROM fde_views.vw_active_fleet LIMIT 5;
SELECT * FROM data_private.fleet_history_raw LIMIT 5; -- Permission denied
```

### 5. Ingest SOP policy data

```bash
python scripts/ingest_sop_pinecone.py
```

The ingestion script:

- Parses Markdown, text, PDF, CSV, and Excel policy assets
- Creates isolated indexes based on the embedding provider
- Uses document hashes to skip unchanged files
- Purges stale Pinecone vectors when a source file is removed

The setup script also creates `fde_views.agent_audit_log` and grants the agent role insert-only access.

---

## Run the Application

Start the Streamlit console:

```bash
streamlit run src/ui.py
```

Open:

```text
http://localhost:8501
```

You can also exercise the backend directly:

```bash
python src/agent_tools.py
python src/orchestrator.py
```

---

## Example Incident Queries

```text
Find active shipments near Los Angeles at approximately 33.8 latitude and -118.1 longitude.
Check live corridor conditions and determine whether the cargo temperature violates the SOP.
```

```text
Explain the difference between a Tier 1 and Tier 2 escalation for a night-shift dispatcher.
```

The agent is instructed to return:

1. An executive summary
2. A telemetry and environment comparison
3. A numbered operational action plan
4. An SOP compliance citation

---

## Audit and Security Model

The PostgreSQL roles separate responsibilities:

- **`fde_agent`:** Read access to the fleet view and insert access to the audit table
- **`data_private`:** Raw source table access is revoked from the agent role
- **Database administrator:** Used for ingestion, setup, and the audit console
- **Admin console:** Requires separate administrator credentials
- **Audit trail:** Records session ID, LangGraph node, tool name, timestamp, and payload
- **Chat state:** Uses a unique Streamlit session and LangGraph thread ID

Do not place real credentials in source control. `.env` is excluded by `.gitignore`.

---

## Deployment

The repository includes a manual GitHub Actions workflow for SSH deployment to EC2.

Required GitHub environment secrets:

| Secret | Purpose |
|---|---|
| `EC2_HOST` | EC2 public host or IP |
| `EC2_USER` | SSH user |
| `EC2_SSH_KEY` | Private SSH key |

The workflow deploys from `main` and restarts the `streamlit` systemd service.

For a manual Ubuntu deployment:

```bash
sudo apt update
sudo apt install -y python3-pip python3-venv git

git clone <your-repository-url>
cd cold-chain-logistics-ai-agent
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

streamlit run src/ui.py --server.port=8501 --server.address=0.0.0.0
```

Configure the deployed app’s `DB_HOST`, `DB_PORT`, `DB_NAME`, and agent credentials to point to a reachable PostgreSQL instance. Restrict database network access to the application host.

### PostgreSQL connection is refused

Check `docker compose ps`, verify `DB_HOST=localhost` and `DB_PORT=5432` for a local app, and confirm the container health check passes.

### Agent login is denied

Confirm that the setup script ran in the configured database, set the `fde_agent` password with `\password`, and that it matches `DB_AGENT_PASSWORD`.

---

## Documentation

Additional project material is available in:

- [Business presentation](<business_solution/FDE-YT-Project-Business-Presentation.pdf>)
- [Technical Design Document](<business_solution/Technical Design Document (TDD)_ Cold-Chain Logistics AI-Assistant.pdf>)
- [Phased setup instructions](<docs/instrutions.md>)