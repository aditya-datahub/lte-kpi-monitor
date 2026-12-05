-- PostgreSQL schema for the LTE KPI dataset
-- Load:  \copy cell_kpi FROM 'data/lte_cell_kpi_hourly.csv' CSV HEADER
-- Then run the queries in sql/kpi_queries.sql (they work in both SQLite and PostgreSQL)

DROP TABLE IF EXISTS cell_kpi;

CREATE TABLE cell_kpi (
    timestamp           TIMESTAMP     NOT NULL,
    city                VARCHAR(30)   NOT NULL,
    site_id             VARCHAR(10)   NOT NULL,   -- eNodeB site, e.g. MUM015
    cell_id             VARCHAR(12)   NOT NULL,   -- site + sector, e.g. MUM015_2
    availability        NUMERIC(5,2),             -- % of the hour the cell was on-air
    rrc_attempts        INTEGER,
    rrc_success         INTEGER,
    ho_attempts         INTEGER,
    prb_util            NUMERIC(5,2),             -- radio resource utilisation %
    latency_ms          NUMERIC(7,2),
    erab_attempts       INTEGER,
    erab_success        INTEGER,
    erab_drops          INTEGER,
    ho_success          INTEGER,
    dl_throughput_mbps  NUMERIC(6,2),
    PRIMARY KEY (cell_id, timestamp)
);

CREATE INDEX idx_cell_kpi_time ON cell_kpi (timestamp);
CREATE INDEX idx_cell_kpi_site ON cell_kpi (site_id);
CREATE INDEX idx_cell_kpi_city ON cell_kpi (city);
