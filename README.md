# Cold-Chain Logistics AI Agent

**An FDE-grade operational decision console for cold-chain fleet monitoring, route disruption analysis, and SOP-compliant incident response.**

The system combines live fleet telemetry, corridor conditions, compliance procedures, and a LangGraph-based LLM orchestrator in a Streamlit dispatch interface. It is designed to help operators move from an initial incident question to a clear, evidence-based action plan.

---

## Why This Project

Cold-chain failures can cause spoilage, regulatory exposure, missed delivery windows, and fleet-wide delays. This project demonstrates how a forward-deployed engineering team can combine enterprise data, external operational signals, and regulated procedures into one controlled AI workflow.

The agent:

- Queries an authorized fleet telemetry view rather than the raw legacy database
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

- Admin-authenticated review of `FDE_VIEWS.AgentAuditLog`
- Session-level execution trace
- Graph-node and tool-call history
- Timestamped payload and response records

### Enterprise Controls

- Read-only agent access to `VW_ACTIVE_FLEET`
- Explicit denial of legacy fleet table access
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

    SQL --> V[FDE_VIEWS.VW_ACTIVE_FLEET]
    WX --> API[Live Weather API]
    SOP --> DOC[Local SOP Documents]

    G --> A[FDE_VIEWS.AgentAuditLog]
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
| Telemetry database | Microsoft SQL Server |
| Database access | SQLAlchemy and pyodbc |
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
│   └── prompts/
│       └── system_prompt.txt # Operational output contract
├── scripts/
│   ├── ingest_legacy_data.py # CSV to legacy SQL table ingestion
│   ├── ingest_sop_pinecone.py # SOP document parsing and vector ingestion
│   └── setup_security_and_view.sql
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
- Microsoft SQL Server
- Microsoft ODBC Driver 18 for SQL Server
- Docker, if SQL Server will run locally in a container
- A Pinecone API key for vector ingestion
- One supported reasoner configuration:
  - OpenAI
  - DeepSeek
  - Local Ollama

For the local BGE-M3 embedding path, the model may require an internet connection on first download.

---

## Configuration

Create a `.env` file in the project root.

```dotenv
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

# SQL Server
SQL_SERVER_HOST=localhost
SQL_SERVER_PORT=1433

SQL_ADMIN_USER=sa
SQL_ADMIN_PASSWORD=your-admin-password

SQL_AGENT_USER=USR_FDE_RO
SQL_AGENT_PASSWORD=your-agent-password
```

> Use one pair of SQL administrator variables consistently. The SQL ingestion script and the Streamlit audit view both read `SQL_ADMIN_USER` and `SQL_ADMIN_PASSWORD`.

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

### 2. Start SQL Server

Using Docker:

```bash
docker run \
  -e "ACCEPT_EULA=Y" \
  -e "MSSQL_SA_PASSWORD=your-strong-sa-password" \
  -p 1433:1433 \
  --name legacy-mssql \
  -d mcr.microsoft.com/mssql/server:2022-latest
```

Then run `scripts/setup_security_and_view.sql` after ingesting the fleet data.

### 3. Load fleet telemetry

```bash
python scripts/ingest_legacy_data.py
```

This loads the fleet CSV into `dbo.TBL_SC_FLEET_HIST_RAW`.

### 4. Configure the database security layer

Execute:

```text
scripts/setup_security_and_view.sql
```

The script creates:

- `FDE_VIEWS.VW_ACTIVE_FLEET`
- `USR_FDE_RO` read-only agent login
- Explicit denies against the legacy table and DDL operations

Verify access with a SQL client:

```sql
-- Allowed
SELECT TOP 5 * FROM FDE_VIEWS.VW_ACTIVE_FLEET;

-- Denied for USR_FDE_RO
SELECT TOP 5 * FROM dbo.TBL_SC_FLEET_HIST_RAW;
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

### 6. Create the audit table

```sql
CREATE TABLE FDE_VIEWS.AgentAuditLog (
    LogID INT IDENTITY(1,1) PRIMARY KEY,
    Timestamp DATETIME DEFAULT GETDATE(),
    SessionID VARCHAR(50),
    NodeExecuted VARCHAR(50),
    ToolName VARCHAR(100),
    Content NVARCHAR(MAX)
);

GRANT INSERT ON FDE_VIEWS.AgentAuditLog TO USR_FDE_RO;
```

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

The application separates responsibilities:

- **Agent login:** Read access to the fleet semantic view; insert access to the audit table
- **Legacy database:** Raw source table is explicitly denied to the agent login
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

sudo ACCEPT_EULA=Y apt-get install -y msodbcsql18 unixodbc-dev
streamlit run src/ui.py --server.port=8501 --server.address=0.0.0.0
```

---

## Documentation

Additional project material is available in:

- [Business presentation](<business_solution/FDE-YT-Project-Business-Presentation.pdf>)
- [Technical Design Document](<business_solution/Technical Design Document (TDD)_ Cold-Chain Logistics AI-Assistant.pdf>)
- [Phased setup instructions](<docs/instrutions.md>)