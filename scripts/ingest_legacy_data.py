import os
import sys
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

script_dir = Path(__file__).resolve().parent
project_root = script_dir.parent

if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

load_dotenv(project_root / ".env")

from src.database import create_database_engine

data_path = project_root / "data" / "raw" / "dynamic_supply_chain_logistics_dataset.csv"
print(f"Loading CSV from {data_path}...")
df = pd.read_csv(data_path)

fleet_mapping = {
    "timestamp": "ts_utc",
    "vehicle_gps_latitude": "v_lat",
    "vehicle_gps_longitude": "v_lon",
    "iot_temperature": "iot_temp_val_c",
    "cargo_condition_status": "cgo_cond_cd",
    "risk_classification": "risk_cls_txt",
    "delay_probability": "delay_prob_dec",
    "port_congestion_level": "prt_cng_lvl",
    "route_risk_level": "rt_rsk_idx",
}

df_fleet = df[list(fleet_mapping)].rename(columns=fleet_mapping)
df_fleet["ts_utc"] = pd.to_datetime(df_fleet["ts_utc"], utc=True)
df_fleet["sys_ingest_flag"] = "Y"

engine = create_database_engine(
    os.getenv("DB_ADMIN_USER", "postgres"),
    os.getenv("DB_ADMIN_PASSWORD"),
)

with engine.begin() as connection:
    connection.exec_driver_sql("CREATE SCHEMA IF NOT EXISTS data_private")
    table_exists = connection.exec_driver_sql(
        "SELECT to_regclass('data_private.fleet_history_raw')"
    ).scalar()
    if table_exists:
        connection.exec_driver_sql(
            "TRUNCATE TABLE data_private.fleet_history_raw RESTART IDENTITY"
        )

table_name = "fleet_history_raw"
print(f"Ingesting into data_private.{table_name}...")
df_fleet.to_sql(
    table_name,
    engine,
    if_exists="append",
    index=False,
    schema="data_private",
)

print("Fleet data ingestion complete.")