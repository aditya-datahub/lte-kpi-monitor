-- LTE KPI Monitoring: SQL queries (SQLite / PostgreSQL compatible)
-- Table: cell_kpi (one row per cell per hour)

-- Q1. Network-level daily KPIs
SELECT DATE(timestamp) AS day,
       ROUND(100.0 * SUM(rrc_success)  / NULLIF(SUM(rrc_attempts), 0), 2)  AS rrc_ssr_pct,
       ROUND(100.0 * SUM(erab_success) / NULLIF(SUM(erab_attempts), 0), 2) AS erab_ssr_pct,
       ROUND(100.0 * SUM(erab_drops)   / NULLIF(SUM(erab_success), 0), 2)  AS drop_rate_pct,
       ROUND(100.0 * SUM(ho_success)   / NULLIF(SUM(ho_attempts), 0), 2)   AS ho_sr_pct,
       ROUND(AVG(availability), 3) AS availability_pct
FROM cell_kpi
GROUP BY DATE(timestamp)
ORDER BY day;

-- Q2. City-wise KPI comparison
SELECT city,
       ROUND(100.0 * SUM(rrc_success) / NULLIF(SUM(rrc_attempts), 0), 2) AS rrc_ssr_pct,
       ROUND(100.0 * SUM(erab_drops)  / NULLIF(SUM(erab_success), 0), 2) AS drop_rate_pct,
       ROUND(AVG(prb_util), 1)            AS avg_prb_util,
       ROUND(AVG(dl_throughput_mbps), 1)  AS avg_dl_mbps
FROM cell_kpi
WHERE availability > 0
GROUP BY city;

-- Q3. Top 10 worst cells by call drop rate
SELECT cell_id, city,
       ROUND(100.0 * SUM(erab_drops) / NULLIF(SUM(erab_success), 0), 2) AS drop_rate_pct
FROM cell_kpi
GROUP BY cell_id, city
ORDER BY drop_rate_pct DESC
LIMIT 10;

-- Q4. Cell outages: total downtime hours per cell
SELECT cell_id, COUNT(*) AS outage_hours,
       MIN(timestamp) AS outage_start, MAX(timestamp) AS outage_end
FROM cell_kpi
WHERE availability = 0
GROUP BY cell_id;

-- Q5. Busy-hour congestion: cells with PRB utilisation > 85%
SELECT cell_id, COUNT(*) AS congested_hours,
       ROUND(AVG(prb_util), 1) AS avg_prb, ROUND(AVG(dl_throughput_mbps), 1) AS avg_dl_mbps
FROM cell_kpi
WHERE prb_util > 85
GROUP BY cell_id
ORDER BY congested_hours DESC;

-- Q6. City-wide setup failures in the same hour (points to core network, not radio)
SELECT city, timestamp,
       COUNT(*) AS cells_below_target,
       ROUND(100.0 * SUM(rrc_success) / SUM(rrc_attempts), 2) AS city_rrc_ssr_pct
FROM cell_kpi
WHERE rrc_attempts > 0 AND 1.0 * rrc_success / rrc_attempts < 0.985
GROUP BY city, timestamp
HAVING COUNT(*) >= 30
ORDER BY timestamp;

-- Q7. Site-level latency spikes on all sectors (points to transport/backhaul)
SELECT site_id, timestamp,
       COUNT(*) AS sectors_affected, ROUND(AVG(latency_ms), 1) AS avg_latency_ms
FROM cell_kpi
WHERE latency_ms > 80
GROUP BY site_id, timestamp
HAVING COUNT(*) = 3
ORDER BY site_id, timestamp;

-- Q8. Cells with persistently poor handover success
SELECT cell_id,
       ROUND(100.0 * SUM(ho_success) / NULLIF(SUM(ho_attempts), 0), 2) AS ho_sr_pct,
       SUM(CASE WHEN 1.0 * ho_success / NULLIF(ho_attempts, 0) < 0.95 THEN 1 ELSE 0 END) AS hours_below_95
FROM cell_kpi
GROUP BY cell_id
HAVING hours_below_95 > 12
ORDER BY ho_sr_pct;
