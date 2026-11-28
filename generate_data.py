"""
Generate a simulated hourly LTE (4G) cell KPI dataset with injected network faults.

Network: 3 cities x 20 eNodeB sites x 3 sectors = 180 cells
Period : 7 days, hourly  -> 180 * 168 = 30,240 rows

Counters follow common 3GPP-style KPI definitions:
  RRC Setup Success Rate   = rrc_success / rrc_attempts
  E-RAB Setup Success Rate = erab_success / erab_attempts
  E-RAB Drop Rate          = erab_drops / erab_success
  Handover Success Rate    = ho_success / ho_attempts
  PRB Utilisation (%)      = share of radio resource blocks in use
  Cell Availability (%)    = minutes the cell was in service / 60

Injected faults (the "ground truth" the analysis must find):
  1. Cell outage              - 2 cells off-air for several hours
  2. Core network (MME) issue - city-wide setup failures in Pune for 2 hours
  3. Transport/backhaul issue - one site: high latency + drops on all 3 sectors
  4. Congestion               - busy-hour PRB > 90% on dense Mumbai cells
  5. Handover misconfig       - one cell with poor HO success for 3 days
"""
import numpy as np
import pandas as pd

rng = np.random.default_rng(42)

CITIES = {"Mumbai": 1.4, "Pune": 1.0, "Nagpur": 0.7}   # traffic multiplier
SITES_PER_CITY, SECTORS, DAYS = 20, 3, 7
START = pd.Timestamp("2026-11-02 00:00")

# Typical daily traffic shape (low at night, peak 19:00-22:00)
HOURLY = np.array([.30, .22, .18, .15, .15, .20, .35, .55, .70, .75, .78, .80,
                   .82, .80, .78, .80, .85, .92, 1.0, 1.0, .98, .90, .70, .45])

cells = []
for city, mult in CITIES.items():
    for s in range(1, SITES_PER_CITY + 1):
        site = f"{city[:3].upper()}{s:03d}"
        for sec in range(1, SECTORS + 1):
            cells.append(dict(city=city, site_id=site, cell_id=f"{site}_{sec}",
                              mult=mult * rng.uniform(0.7, 1.3)))

rows = []
hours = pd.date_range(START, periods=DAYS * 24, freq="h")
for c in cells:
    for ts in hours:
        load = HOURLY[ts.hour] * c["mult"]
        rrc_att = int(rng.poisson(1500 * load) + 20)
        rows.append(dict(
            timestamp=ts, city=c["city"], site_id=c["site_id"], cell_id=c["cell_id"],
            availability=100.0,
            rrc_attempts=rrc_att,
            rrc_success=int(rrc_att * rng.uniform(0.992, 0.999)),
            ho_attempts=int(rng.poisson(400 * load) + 5),
            ho_rate=rng.uniform(0.975, 0.995),
            drop_rate=rng.uniform(0.002, 0.008),
            prb_util=float(np.clip(HOURLY[ts.hour] * 60 * min(c["mult"], 1.2) + rng.normal(0, 4), 3, 99)),
            latency_ms=float(rng.normal(22, 4)),
        ))

df = pd.DataFrame(rows)

def mask(cell=None, site=None, city=None, start=None, hours=1, hour_range=None):
    m = pd.Series(True, index=df.index)
    if cell: m &= df.cell_id.isin([cell] if isinstance(cell, str) else cell)
    if site: m &= df.site_id == site
    if city: m &= df.city == city
    if start is not None:
        t0 = pd.Timestamp(start)
        m &= (df.timestamp >= t0) & (df.timestamp < t0 + pd.Timedelta(hours=hours))
    if hour_range: m &= df.timestamp.dt.hour.between(*hour_range)
    return m

# 1. Cell outages (cell off-air: no traffic, availability 0)
for cell, start, hrs in [("MUM007_2", "2026-11-03 10:00", 5), ("NAG014_1", "2026-11-06 02:00", 7)]:
    m = mask(cell=cell, start=start, hours=hrs)
    df.loc[m, ["availability", "rrc_attempts", "rrc_success", "ho_attempts"]] = 0

# 2. Core network issue: Pune, 2 hours, RRC/E-RAB setup failing across ALL cells
m = mask(city="Pune", start="2026-11-05 18:00", hours=2)
df.loc[m, "rrc_success"] = (df.loc[m, "rrc_attempts"] * rng.uniform(0.70, 0.82, m.sum())).astype(int)
df.loc[m, "core_fault"] = True

# 3. Transport/backhaul degradation on one site (all 3 sectors)
m = mask(site="MUM015", start="2026-11-04 08:00", hours=9)
df.loc[m, "latency_ms"] = rng.normal(140, 15, m.sum())
df.loc[m, "drop_rate"] = rng.uniform(0.03, 0.06, m.sum())

# 4. Congestion: busy hour on the 6 busiest Mumbai cells
busy = (df[df.city == "Mumbai"].groupby("cell_id").rrc_attempts.mean()
        .sort_values(ascending=False).head(6).index.tolist())
m = mask(cell=busy, hour_range=(18, 21))
df.loc[m, "prb_util"] = rng.uniform(90, 99, m.sum())
df.loc[m, "latency_ms"] = rng.normal(60, 10, m.sum())

# 5. Handover misconfiguration (e.g. missing neighbour) on one cell for 3 days
m = mask(cell="NAG003_3", start="2026-11-03 00:00", hours=72)
df.loc[m, "ho_rate"] = rng.uniform(0.80, 0.88, m.sum())

# Derive remaining counters
df["erab_attempts"] = df.rrc_success
df["erab_success"] = (df.erab_attempts * rng.uniform(0.993, 0.999, len(df))).astype(int)
df["erab_drops"] = (df.erab_success * df.drop_rate).round().astype(int)
df["ho_success"] = (df.ho_attempts * df.ho_rate).astype(int)
# Throughput falls as cells congest or backhaul degrades
df["dl_throughput_mbps"] = np.clip(
    45 - 0.25 * df.prb_util - 0.08 * (df.latency_ms - 22) + rng.normal(0, 3, len(df)), 1, None)
df.loc[df.availability == 0, ["prb_util", "dl_throughput_mbps", "latency_ms"]] = 0

df = df.drop(columns=["ho_rate", "drop_rate", "core_fault"])
df[df.select_dtypes("number").columns] = df.select_dtypes("number").round(2)
df.to_csv("data/lte_cell_kpi_hourly.csv", index=False)
print(f"Saved {len(df):,} rows | {df.cell_id.nunique()} cells | {df.site_id.nunique()} sites")
