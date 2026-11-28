"""
LTE KPI monitoring, alarm generation and root-cause classification.

1. Loads the hourly cell KPI data into SQLite and runs the SQL in sql/kpi_queries.sql
2. Raises an alarm whenever a KPI breaches its threshold
3. Groups alarms into incidents and classifies the likely root cause:
     Cell Outage | Core Network (MME/signalling) | Transport/Backhaul | Congestion | Handover Config
4. Saves results to output/ (CSVs + charts)
"""
import sqlite3
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

df = pd.read_csv("data/lte_cell_kpi_hourly.csv", parse_dates=["timestamp"])

# ---------- 1. SQL analysis ----------
con = sqlite3.connect(":memory:")
df.assign(timestamp=df.timestamp.dt.strftime("%Y-%m-%d %H:%M:%S")).to_sql("cell_kpi", con, index=False)
queries = [q.strip() for q in open("sql/kpi_queries.sql").read().split(";") if "SELECT" in q]
for i, q in enumerate(queries, 1):
    pd.read_sql(q, con).to_csv(f"output/q{i}_result.csv", index=False)

# ---------- 2. KPI calculation + threshold alarms ----------
def pct(a, b):
    return (100 * a / b.where(b > 0)).round(2)

df["rrc_ssr"] = pct(df.rrc_success, df.rrc_attempts)
df["drop_rate"] = pct(df.erab_drops, df.erab_success)
df["ho_sr"] = pct(df.ho_success, df.ho_attempts)

THRESHOLDS = {   # KPI : (rule, limit) -- typical operator targets
    "availability": ("lt", 99.0),
    "rrc_ssr":      ("lt", 98.5),
    "drop_rate":    ("gt", 1.5),
    "ho_sr":        ("lt", 95.0),
    "prb_util":     ("gt", 85.0),
    "latency_ms":   ("gt", 80.0),
}
alarms = []
for kpi, (rule, lim) in THRESHOLDS.items():
    hit = df[df[kpi] < lim] if rule == "lt" else df[df[kpi] > lim]
    if kpi != "availability":
        hit = hit[hit.availability > 0]          # outage cells are reported once, as outages
    alarms.append(hit.assign(kpi=kpi, value=hit[kpi], threshold=lim)
                  [["timestamp", "city", "site_id", "cell_id", "kpi", "value", "threshold"]])
alarms = pd.concat(alarms).sort_values("timestamp").reset_index(drop=True)

# ---------- 3. Root-cause classification ----------
def classify(a):
    """Rule-based RCA using how wide the problem is (cell / site / city) and which KPI broke."""
    same_hour = alarms[(alarms.timestamp == a.timestamp) & (alarms.kpi == a.kpi)]
    if a.kpi == "availability":
        return "Cell Outage"
    if a.kpi == "rrc_ssr" and (same_hour.city == a.city).sum() >= 30:
        return "Core Network (MME/signalling)"
    if a.kpi in ("latency_ms", "drop_rate") and (
            alarms[(alarms.timestamp == a.timestamp) & (alarms.site_id == a.site_id)
                   & (alarms.kpi == "latency_ms")].cell_id.nunique() == 3):
        return "Transport/Backhaul"
    if a.kpi in ("prb_util", "latency_ms"):
        return "Congestion"
    if a.kpi == "ho_sr":
        return "Handover Config"
    return "Radio (other)"

alarms["root_cause"] = alarms.apply(classify, axis=1)
alarms.to_csv("output/alarms.csv", index=False)

# Group alarms into incidents: same root cause + same scope, consecutive hours
scope = {"Core Network (MME/signalling)": "city", "Transport/Backhaul": "site_id"}
alarms["scope_id"] = alarms.apply(lambda r: r[scope.get(r.root_cause, "cell_id")], axis=1)
inc = alarms.drop_duplicates(["root_cause", "scope_id", "timestamp"]).sort_values(["root_cause", "scope_id", "timestamp"])
gap = inc.groupby(["root_cause", "scope_id"]).timestamp.diff() != pd.Timedelta(hours=1)
inc["incident"] = gap.cumsum()
incidents = (inc.groupby("incident")
             .agg(root_cause=("root_cause", "first"), scope=("scope_id", "first"),
                  start=("timestamp", "min"), end=("timestamp", "max"), hours=("timestamp", "count"))
             .sort_values("start").reset_index(drop=True))
incidents.to_csv("output/incidents.csv", index=False)

# ---------- 4. Charts ----------
net = df[df.availability > 0].set_index("timestamp")
fig, ax = plt.subplots(3, 1, figsize=(11, 8), sharex=True)
pune = net[net.city == "Pune"].groupby(level=0).apply(lambda g: 100 * g.rrc_success.sum() / g.rrc_attempts.sum())
ax[0].plot(pune.index, pune, color="#2563eb"); ax[0].axhline(98.5, ls="--", color="#dc2626")
ax[0].set_title("Pune RRC Setup Success Rate (%) - core network incident"); ax[0].set_ylabel("%")
site = net[net.site_id == "MUM015"].groupby(level=0).latency_ms.mean()
ax[1].plot(site.index, site, color="#7c3aed"); ax[1].axhline(80, ls="--", color="#dc2626")
ax[1].set_title("Site MUM015 latency (ms) - backhaul degradation"); ax[1].set_ylabel("ms")
prb = net[net.city == "Mumbai"].groupby(level=0).prb_util.max()
ax[2].plot(prb.index, prb, color="#ea580c"); ax[2].axhline(85, ls="--", color="#dc2626")
ax[2].set_title("Mumbai peak-cell PRB utilisation (%) - busy-hour congestion"); ax[2].set_ylabel("%")
plt.tight_layout(); plt.savefig("output/kpi_trends.png", dpi=130)

incidents.groupby("root_cause").hours.sum().sort_values().plot.barh(color="#0f766e", figsize=(8, 3.5))
plt.title("Incident hours by root cause"); plt.xlabel("hours"); plt.tight_layout()
plt.savefig("output/root_cause_hours.png", dpi=130)

# ---------- Summary ----------
print(f"Rows analysed : {len(df):,}  |  cells: {df.cell_id.nunique()}  |  sites: {df.site_id.nunique()}")
print(f"KPI alarms    : {len(alarms):,}")
print(f"Incidents     : {len(incidents)}")
print(incidents.groupby("root_cause").agg(incidents=("hours", "size"), hours=("hours", "sum")))
print("\nIncident list:\n", incidents.to_string())
