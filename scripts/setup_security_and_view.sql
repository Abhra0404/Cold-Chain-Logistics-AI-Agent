-- Run this script as the PostgreSQL database administrator after fleet ingestion.

CREATE SCHEMA IF NOT EXISTS data_private;
CREATE SCHEMA IF NOT EXISTS fde_views;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fde_agent') THEN
        CREATE ROLE fde_agent LOGIN;
    END IF;
END
$$;

ALTER ROLE fde_agent
    LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;

CREATE OR REPLACE VIEW fde_views.vw_active_fleet AS
SELECT
    ts_utc AS timestamp,
    v_lat AS latitude,
    v_lon AS longitude,
    iot_temp_val_c::DOUBLE PRECISION AS current_temperature_c,
    cgo_cond_cd AS cargo_condition_code,
    risk_cls_txt AS risk_classification,
    delay_prob_dec AS delay_probability,
    prt_cng_lvl AS port_congestion_level,
    rt_rsk_idx AS route_risk_index
FROM data_private.fleet_history_raw;

CREATE TABLE IF NOT EXISTS fde_views.agent_audit_log (
    log_id BIGSERIAL PRIMARY KEY,
    event_timestamp TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    session_id VARCHAR(50) NOT NULL,
    node_executed VARCHAR(50) NOT NULL,
    tool_name VARCHAR(100) NOT NULL,
    content TEXT NOT NULL
);

REVOKE ALL ON SCHEMA data_private FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA data_private FROM PUBLIC, fde_agent;
ALTER DEFAULT PRIVILEGES IN SCHEMA data_private
    REVOKE ALL ON TABLES FROM PUBLIC, fde_agent;
REVOKE ALL ON SCHEMA fde_views FROM PUBLIC;
REVOKE ALL ON TABLE fde_views.vw_active_fleet FROM PUBLIC;
REVOKE ALL ON TABLE fde_views.agent_audit_log FROM PUBLIC;

GRANT USAGE ON SCHEMA fde_views TO fde_agent;
GRANT SELECT ON fde_views.vw_active_fleet TO fde_agent;
GRANT INSERT ON fde_views.agent_audit_log TO fde_agent;
GRANT USAGE, SELECT
    ON SEQUENCE fde_views.agent_audit_log_log_id_seq
    TO fde_agent;
