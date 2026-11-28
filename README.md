# LTE Network KPI Monitoring & Fault Analysis

A Python + SQL project that watches hourly **4G (LTE) cell KPIs** the way a network operations (NOC) team does:
it calculates standard KPIs, raises alarms when a KPI crosses its target, and works out the **likely root cause**:
radio, transport or core network.

**Tech:** Python (Pandas, Matplotlib), SQL (SQLite, also runs on PostgreSQL)

## Results

| | |
|---|---|
| Data analysed | 30,240 hourly records: 180 cells, 60 eNodeB sites, 3 cities, 7 days |
| KPIs tracked | RRC setup success, E-RAB setup success, call drop rate, handover success, PRB utilisation, latency, availability |
| Alarms raised | 431 threshold breaches, grouped into 47 incidents |
| Root-cause accuracy | All 5 injected fault types found and classified correctly, with 0 false alarms |

| Root cause | How it was identified | Incidents |
|---|---|---|
| Cell outage | Cell availability dropped to 0% | 2 (12 h) |
| Core network (MME/signalling) | RRC setup success fell to ~76% on **all 60 Pune cells in the same hour**. A whole city failing together points to the core, not the radio | 1 (2 h) |
| Transport/backhaul | Latency of 140 ms and call drops on **all 3 sectors of one site**. The shared link behind the site is the common point | 1 (9 h) |
| Congestion | PRB utilisation above 90% on busy cells during peak hours (18:00–21:00) | 42 (6 cells) |
| Handover config | One cell's handover success stuck at 80–88% for 3 days (e.g. a missing neighbour) | 1 (72 h) |

![KPI trends](output/kpi_trends.png)

## How to run

```bash
pip install -r requirements.txt
python generate_data.py   # creates data/lte_cell_kpi_hourly.csv
python analyze.py         # runs the SQL + alarms + root-cause analysis, writes output/
```

## Files

- `LTE_KPI_Analysis.ipynb`: step-by-step walkthrough notebook with results
- `generate_data.py`: simulates the network and injects 5 types of faults
- `sql/kpi_queries.sql`: 8 SQL queries (daily KPIs, worst cells, outages, congestion, core and backhaul fault checks)
- `analyze.py`: KPI calculation, threshold alarms, rule-based root-cause analysis, charts
- `sql/schema.sql`: PostgreSQL table definition to load the data
- `docs/INTERVIEW_PREP.md`: telecom concepts and likely interview questions
- `output/`: alarms, incidents, query results and charts

## Telecom concepts used (learn these before an interview)

- **eNodeB / cell / sector:** a 4G base station (eNodeB) usually has 3 sectors, and each sector is a cell.
- **RRC Setup Success Rate:** % of times a phone could set up a radio connection with the cell. This is the first step of every call or data session.
- **E-RAB:** the bearer that carries the user's data/voice between the phone and the core network. **E-RAB drop rate** is the usual "call drop" KPI.
- **Handover Success Rate:** % of successful moves of a user from one cell to the next while moving. It is often broken by missing neighbour definitions.
- **PRB utilisation:** how much of the cell's radio capacity (Physical Resource Blocks) is in use. Above about 85% means congestion and slow speeds.
- **Core network (EPC):** MME (signalling and mobility), HSS (subscriber database and authentication), SGW/PGW (user data gateways). When the MME has a problem, setups fail across many cells at once.
- **Backhaul / transport:** the link from the site to the core. If it degrades, every sector of that site suffers together.
- **Rule of thumb for root cause:** one cell → radio issue; all sectors of one site → transport/site issue; a whole city or region → core network issue.

> Data is simulated with realistic traffic patterns. Real operator KPI data is not public.
