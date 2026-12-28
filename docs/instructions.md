# Local Setup (Apple Silicon / ARM64)

This project uses PostgreSQL instead of SQL Server so the database runs natively on Apple Silicon. The official PostgreSQL Docker image supports ARM64; the SQL Server Linux image does not.

## Prerequisites

- macOS on Apple Silicon
- Docker Desktop for Apple Silicon
- Python 3.12
- Git

## 1. Configure the environment

Copy `.env.example` to `.env` if you do not already have a `.env` file:

```sh
cp .env.example .env
```

If `.env` already exists, merge the database settings from `.env.example` into it instead of overwriting it. Set unique values for `DB_ADMIN_PASSWORD` and `DB_AGENT_PASSWORD`. Keep `.env` out of source control.

## 2. Start PostgreSQL

The Compose service uses the ARM64-compatible `postgres:16` image, persists its database in a named volume, and binds port 5432 only to the local machine:

```sh
docker compose up -d db
docker compose ps
```

Wait for the service health check to report `healthy` before continuing.

## 3. Install Python dependencies

```sh
python3.12 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 4. Load fleet telemetry

```sh
python scripts/ingest_legacy_data.py
```

The script loads the selected CSV fields into `data_private.fleet_history_raw`.

## 5. Create the view, agent role, and audit table

Run the PostgreSQL setup script in the container. The defaults shown match `.env.example`; substitute your configured administrator username and database name if they differ:

```sh
docker compose exec -T db psql -U postgres -d cold_chain \
  < scripts/setup_security_and_view.sql
```

Set the agent role’s password interactively:

```sh
docker compose exec db psql -U postgres -d cold_chain
```

At the `psql` prompt:

```text
\password fde_agent
```

Enter the same password configured as `DB_AGENT_PASSWORD`, then exit with `\q`.

The agent role can select from the semantic view and insert audit records. It cannot query the raw telemetry table.

## 6. Verify database access

Connect to the database shell:

```sh
docker compose exec db psql -U postgres -d cold_chain
```

The semantic view query should return rows:

```sql
SELECT * FROM fde_views.vw_active_fleet LIMIT 5;
```

Test the agent’s permissions from a separate session:

```sh
docker compose exec db psql -U fde_agent -d cold_chain
```

At the prompt, the view query should succeed:

```sql
SELECT * FROM fde_views.vw_active_fleet LIMIT 5;
```

The raw table query should fail with a permission error:

```sql
SELECT * FROM data_private.fleet_history_raw LIMIT 5;
```

## 7. Ingest SOP documents and run the app

Configure `PINECONE_API_KEY` and the desired embedding/reasoner settings in `.env`, then ingest policy documents:

```sh
python scripts/ingest_sop_pinecone.py
```

Start the Streamlit application:

```sh
streamlit run src/ui.py
```

Open <http://localhost:8501>. The audit view uses `DB_ADMIN_USER` and `DB_ADMIN_PASSWORD`; normal agent telemetry and audit inserts use `DB_AGENT_USER` and `DB_AGENT_PASSWORD`.

## Example dispatcher query

```text
Find active shipments near Los Angeles at approximately 33.8 latitude and -118.1 longitude.
Check live corridor conditions and determine whether the cargo temperature violates the SOP for fresh perishables.
```

## Stop the database

```sh
docker compose stop db
```

The named `postgres_data` volume preserves the database between starts. To remove the local database and its data permanently, use `docker compose down -v`.

## Remote deployment

For deployment, point the app’s `DB_HOST`, `DB_PORT`, `DB_NAME`, and database credentials to a reachable PostgreSQL instance. Restrict database ingress to the application host; do not expose PostgreSQL publicly.
