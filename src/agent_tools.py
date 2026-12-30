import os
import sys
import requests
from functools import lru_cache
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import text

from langchain_core.tools import tool
from langchain_openai import OpenAIEmbeddings
from langchain_pinecone import PineconeVectorStore

# ==========================================
# 1. ENVIRONMENT & DYNAMIC INDEX ATTACHMENT
# ==========================================
script_dir = Path(__file__).resolve().parent
project_root = script_dir.parent  

load_dotenv(dotenv_path=project_root / ".env")

if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.database import create_database_engine

PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")


EMBEDDINGS_MODEL_SETTING = os.getenv("Embeddings_model", "LOCAL").strip().upper()

db_engine = create_database_engine()


@lru_cache(maxsize=1)
def get_sop_retriever():
    if not PINECONE_API_KEY:
        raise ValueError("Set PINECONE_API_KEY to enable SOP search.")

    if EMBEDDINGS_MODEL_SETTING == "OPENAI":
        embeddings = OpenAIEmbeddings()
        index_name = "fde-sop-index-openai"
    else:
        from langchain_huggingface import HuggingFaceEmbeddings

        model_name = os.getenv("Local_Embedding_Model", "BAAI/bge-m3").strip()
        embeddings = HuggingFaceEmbeddings(
            model_name=model_name,
            model_kwargs={"device": "cpu"},
        )
        index_name = "fde-sop-index-local"

    vector_store = PineconeVectorStore(index_name=index_name, embedding=embeddings)
    return vector_store.as_retriever(search_kwargs={"k": 2})

# ==========================================
# 2. CORE FDE AGENT TOOLS
# ==========================================

@tool
def query_telemetry_db(sql_query: str) -> str:
    """
    Executes a PostgreSQL SELECT query against the fde_views.vw_active_fleet view.
    Columns available:
    timestamp, latitude, longitude, current_temperature_c, cargo_condition_code,
    risk_classification, delay_probability, port_congestion_level, route_risk_index.
    Use PostgreSQL syntax and query only this view.
    """
    try:
        if not sql_query.strip().upper().startswith("SELECT"):
            return "SECURITY BLOCK: Only SELECT operations are authorized on this view."

        with db_engine.connect() as conn:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            cursor = conn.execute(text(sql_query))
            columns = list(cursor.keys())
            rows = cursor.fetchmany(10)
            
            if not rows:
                return "No records matched the query criteria."
                
            formatted_output = f"COLUMNS: {', '.join(columns)}\n"
            for row in rows:
                formatted_output += str(tuple(row)) + "\n"
                
            return formatted_output
    except Exception as e:
        return f"Database Error: {str(e)}"

@tool
def fetch_corridor_conditions(
    latitude: float | None = None,
    longitude: float | None = None,
) -> str:
    """
    Fetches current weather for given GPS coordinates and reports a wind-based
    weather disruption heuristic. This does not measure traffic congestion.
    """
    try:
        if latitude is None or longitude is None:
            return "Weather check skipped: shipment coordinates are unavailable."

        url = f"https://api.open-meteo.com/v1/forecast?latitude={latitude}&longitude={longitude}&current_weather=true"
        response = requests.get(url, timeout=6)
        response.raise_for_status()
        
        payload = response.json().get("current_weather", {})
        temp = payload.get("temperature", "N/A")
        wind = payload.get("windspeed", 0.0)
        
        status_note = "Elevated wind risk" if wind > 10.0 else "No elevated wind risk"
        
        return (
            f"--- LIVE WEATHER ---\n"
            f"Target GPS: {latitude}, {longitude}\n"
            f"External Temp: {temp}°C | Wind Speed: {wind} km/h\n"
            f"Weather disruption heuristic: {status_note} "
            "(wind threshold only; not a traffic or congestion measurement)\n"
            f"-------------------------------"
        )
    except Exception as e:
        return f"Corridor API Communication Failure: {str(e)}"

@tool
def search_compliance_sop(query: str) -> str:
    """
    Searches the Pinecone SOP index for regulatory thresholds, cold-chain breach
    mitigations, and rerouting rules relevant to the query.
    """
    try:
        documents = get_sop_retriever().invoke(query)
        if not documents:
            return "No matching compliance clauses found in the Pinecone SOP index."

        formatted_documents = []
        for document in documents:
            metadata = document.metadata
            source = metadata.get("source_file", "Unknown source")
            sections = [
                metadata[key]
                for key in ("Header_1", "Header_2", "Header_3")
                if metadata.get(key)
            ]
            citation = f"[Source: {source}"
            if sections:
                citation += f" | Section: {' > '.join(sections)}"
            if metadata.get("page_number"):
                citation += f" | Page: {metadata['page_number']}"
            citation += "]"
            formatted_documents.append(f"{citation}\n{document.page_content}")

        return "\n\n".join(formatted_documents)
    except Exception as exc:
        return f"Pinecone SOP retrieval failed: {exc}"

# ==========================================
# 3. LOCAL VERIFICATION
# ==========================================
if __name__ == "__main__":
    print("\n--- Testing Tool 1: SQL Telemetry View ---")
    print(
        query_telemetry_db.invoke(
            "SELECT latitude, longitude, current_temperature_c "
            "FROM fde_views.vw_active_fleet LIMIT 2"
        )
    )
    
    print("\n--- Testing Tool 2: Live Corridor API ---")
    print(fetch_corridor_conditions.invoke({"latitude": 33.77, "longitude": -118.19}))
    
    print("\n--- Testing Tool 3: Local SOP Search ---")
    print(search_compliance_sop.invoke("What are the temperature rules for fresh perishables?"))
