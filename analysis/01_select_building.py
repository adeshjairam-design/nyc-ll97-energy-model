"""
EN-01 Phase 2: shortlist NYC office buildings for the LL97 energy model.

What it does
  1. Downloads (or reads) the LL84 annual benchmarking data and the LL84 monthly data.
  2. Keeps offices of 50,000-150,000 sq ft that use only electricity and natural gas.
  3. Keeps properties with a complete 12 months of monthly electricity AND gas data.
  4. Estimates each building's emissions and its 2024-2029 and 2030-2034 LL97 limits.
  5. Saves a ranked shortlist to data/processed/shortlist.csv and prints the top 20.

Run (from the project folder)
  py analysis\01_select_building.py

The script matches columns by name. If NYC renames a column, it stops and prints
the available column names so you can fix the matching list in FIND below.

LL97 VALUES ARE PLACEHOLDERS: check them against the current NYC DOB LL97 rules
before you use any result, and record the source in your decision log.
"""

import io
import os
import sys
import pandas as pd

try:
    import requests
except ImportError:
    requests = None

# ---------------------------------------------------------------- settings
ANNUAL_ID = "5zyy-y8am"    # LL84 annual benchmarking, calendar year 2022 to present
MONTHLY_ID = "fvp3-gcb2"   # LL84 monthly data
API = "https://data.cityofnewyork.us/resource/{id}.csv"
PAGE = 50_000              # rows per request
RAW_DIR = os.path.join("data", "raw")
OUT_DIR = os.path.join("data", "processed")

GFA_MIN, GFA_MAX = 50_000, 150_000        # sq ft
CALENDAR_YEAR = None                       # None = use the most recent year in the data

# LL97 placeholders (VERIFY against current DOB rules)
C_ELEC_2024 = 0.000288962   # tCO2e per kWh, 2024-2029
C_GAS = 0.00005311          # tCO2e per kBtu
C_ELEC_2030 = 0.000288962   # tCO2e per kWh, 2030-2034: PLACEHOLDER, replace with the DOB value
LIMIT_B_2024 = 0.00846      # tCO2e per sq ft, occupancy group B (office), 2024-2029
LIMIT_B_2030 = 0.00453      # tCO2e per sq ft, occupancy group B (office), 2030-2034
PENALTY = 268               # $ per tCO2e over the limit
KBTU_PER_KWH = 3.412

# Column name fragments (lowercase). The first column containing ALL fragments
# of a pattern is used. Add alternatives if a match fails.
FIND = {
    "annual": {
        "pid":   [["property id"]],
        "name":  [["property name"]],
        "year":  [["calendar year"], ["report year"], ["year ending"]],
        "addr":  [["address 1"], ["address"]],
        "bbl":   [["bbl"]],
        "type":  [["primary property type", "self"], ["primary property type"], ["largest property use type"]],
        "gfa":   [["property gfa", "self"], ["property gfa"], ["gross floor area"]],
        "built": [["year built"]],
        "nbld":  [["number of buildings"]],
        "eui":   [["site eui"]],
        "elec_kwh":  [["electricity use grid purchase 1"], ["electricity use", "grid purchase", "kwh"], ["electricity use", "kwh"]],
        "elec_kbtu": [["electricity use", "grid purchase", "kbtu"], ["electricity use", "kbtu"]],
        "gas_kbtu":  [["natural gas use", "kbtu"]],
        "steam":     [["district steam use"]],
        "oil2":      [["fuel oil #2 use"], ["fuel oil 2 use"]],
        "oil4":      [["fuel oil #4 use"], ["fuel oil 4 use"]],
        "oil56":     [["fuel oil #5"], ["fuel oil 5"]],
    },
    "monthly": {
        "pid":   [["property id"]],
        "month": [["month"], ["period"]],
        "year":  [["calendar year"], ["year"]],
        "elec":  [["electricity use kbtu"], ["electricity use"], ["electricity"]],
        "elec_grid": [["electricity use grid"]],
        "gas":   [["natural gas use"], ["natural gas"]],
    },
}
REQUIRED_ANNUAL = ["pid", "type", "gfa", "gas_kbtu"]
REQUIRED_MONTHLY = ["pid", "month", "elec", "gas"]


# ---------------------------------------------------------------- helpers
def load(dataset_id, fname):
    """Read data/raw/<fname> if it exists, otherwise download it page by page."""
    path = os.path.join(RAW_DIR, fname)
    if os.path.exists(path):
        print(f"Reading {path}")
        return pd.read_csv(path, low_memory=False)
    if requests is None:
        sys.exit("Install requests (py -m pip install requests).")
    print(f"Downloading {fname} from NYC Open Data (this can take a few minutes)...")
    url, parts, offset = API.format(id=dataset_id), [], 0
    while True:
        r = requests.get(url, params={"$limit": PAGE, "$offset": offset, "$order": ":id"}, timeout=300)
        if r.status_code != 200:
            sys.exit(f"Download failed ({r.status_code}). Download the CSV by hand from "
                     f"https://data.cityofnewyork.us/d/{dataset_id} (Export > CSV) and save it as {path}")
        part = pd.read_csv(io.StringIO(r.text), low_memory=False)
        parts.append(part)
        offset += len(part)
        print(f"  {offset:,} rows")
        if len(part) < PAGE:
            break
    data = pd.concat(parts, ignore_index=True)
    os.makedirs(RAW_DIR, exist_ok=True)
    data.to_csv(path, index=False)
    return data


def find_columns(df, patterns, required, label):
    cols = {c: c.lower().replace("_", " ") for c in df.columns}
    found = {}
    for key, options in patterns.items():
        for frags in options:
            hit = next((c for c, lc in cols.items() if all(f in lc for f in frags)), None)
            if hit:
                found[key] = hit
                break
    missing = [k for k in required if k not in found]
    if missing:
        print(f"\nCould not find these {label} columns: {missing}")
        print("Available columns:")
        for c in df.columns:
            print("  -", c)
        sys.exit("Edit the FIND patterns at the top of the script and run again.")
    print(f"{label} columns used:")
    for k, v in found.items():
        print(f"  {k:10s} -> {v}")
    return found


def ids(s):
    """Property IDs as clean text, so 1234 and 1234.0 match."""
    return s.astype(str).str.strip().str.replace(r"\.0$", "", regex=True)


def num(s):
    """Convert a column to numbers; 'Not Available' and blanks become NaN."""
    return pd.to_numeric(s.astype(str).str.replace(",", "", regex=False), errors="coerce")


# ---------------------------------------------------------------- annual data
annual = load(ANNUAL_ID, "ll84_annual.csv")
A = find_columns(annual, FIND["annual"], REQUIRED_ANNUAL, "Annual")

df = pd.DataFrame({"pid": ids(annual[A["pid"]])})
for k in ["name", "addr", "bbl", "type", "built", "nbld"]:
    if k in A:
        df[k] = annual[A[k]]
df["gfa"] = num(annual[A["gfa"]])
df["eui"] = num(annual[A["eui"]]) if "eui" in A else float("nan")
if "elec_kwh" in A:
    df["elec_kwh"] = num(annual[A["elec_kwh"]])
elif "elec_kbtu" in A:
    df["elec_kwh"] = num(annual[A["elec_kbtu"]]) / KBTU_PER_KWH
else:
    sys.exit("No electricity column found in the annual data.")
df["gas_kbtu"] = num(annual[A["gas_kbtu"]])
other = [k for k in ["steam", "oil2", "oil4", "oil56"] if k in A]
df["other_fuel"] = sum(num(annual[A[k]]).fillna(0) for k in other) if other else 0

if "year" in A:
    df["year"] = num(annual[A["year"]])
    yr = CALENDAR_YEAR or int(df["year"].max())
    df = df[df["year"] == yr]
    print(f"\nUsing calendar year {yr}")
else:
    yr = CALENDAR_YEAR
    print("\nNo year column found in annual data; using all rows.")

n0 = len(df)
df = df[df["type"].astype(str).str.lower().str.contains("office")]
df = df[(df["gfa"] >= GFA_MIN) & (df["gfa"] <= GFA_MAX)]
df = df[(df["other_fuel"] == 0) & (df["elec_kwh"] > 0) & (df["gas_kbtu"] > 0)]
if "nbld" in df:
    df = df[num(df["nbld"]).fillna(1) == 1]
print(f"Annual records: {n0} -> {len(df)} after office, size, fuel and single-building filters")

# ---------------------------------------------------------------- monthly data
monthly = load(MONTHLY_ID, "ll84_monthly.csv")
M = find_columns(monthly, FIND["monthly"], REQUIRED_MONTHLY, "Monthly")
m = pd.DataFrame({
    "pid": ids(monthly[M["pid"]]),
    "elec": num(monthly[M["elec_grid"]]).combine_first(num(monthly[M["elec"]])) if "elec_grid" in M else    	num(monthly[M["elec"]]),
    "gas": num(monthly[M["gas"]]),
})
def parse_months(s):
    s = s.astype(str).str.strip()
    for fmt in ["%b-%y", "%y-%b", "%b-%Y", "%B %Y", "%b %Y", "%Y-%m", "%Y-%m-%d", "%m/%Y", "%m/%d/%Y", "%Y-%m-%dT%H:%M:%S.%f"]:
        d = pd.to_datetime(s, format=fmt, errors="coerce")
        if d.notna().mean() > 0.9:
            return d
    return pd.Series(pd.NaT, index=s.index)

# Month number from the month name (handles "20-Feb", "Feb-20", "February 2020", ...)
txt = monthly[M["month"]].astype(str)
mon = pd.to_datetime(txt.str.extract(r"([A-Za-z]{3})", expand=False), format="%b", errors="coerce").dt.month
if mon.notna().mean() > 0.9 and "year" in M:
    m["mon"], m["year"] = mon, num(monthly[M["year"]])
else:
    dates = parse_months(txt)
    if dates.notna().mean() < 0.5:
        sys.exit(f"Could not read the month column. First values: {txt.head(5).tolist()}")
    m["year"], m["mon"] = dates.dt.year, dates.dt.month
m = m.dropna(subset=["elec", "gas", "mon", "year"]).query("elec > 0 and gas > 0")


def full_year_ids(y):
    counts = m[m["year"] == y].groupby("pid")["mon"].nunique()
    return set(counts[counts == 12].index)


# The annual "report year" may be the data year or the year after it; try both.
years = [yr, yr - 1] if yr is not None else sorted(m["year"].unique())[-1:]
best = None
for y in years:
    ids_y = full_year_ids(y)
    hits = int(df["pid"].isin(ids_y).sum())
    print(f"  monthly data for {int(y)}: {hits} of these offices have 12 full months")
    if best is None or hits > best[1]:
        best = (y, hits, ids_y)
mon_year, _, full_year = best
df = df[df["pid"].isin(full_year)]
print(f"Using monthly data for {int(mon_year)}. Offices with 12 full months of electricity and gas: {len(df)}")

# ---------------------------------------------------------------- LL97 estimate
df["E_2024"] = C_ELEC_2024 * df["elec_kwh"] + C_GAS * df["gas_kbtu"]
df["E_2030"] = C_ELEC_2030 * df["elec_kwh"] + C_GAS * df["gas_kbtu"]
df["L_2024"] = LIMIT_B_2024 * df["gfa"]
df["L_2030"] = LIMIT_B_2030 * df["gfa"]
df["gap_2030_t"] = df["E_2030"] - df["L_2030"]
df["gap_2030_pct"] = 100 * df["gap_2030_t"] / df["L_2030"]
df["penalty_2030_$"] = PENALTY * df["gap_2030_t"].clip(lower=0)
df["over_2024"] = df["E_2024"] > df["L_2024"]

short = df[df["gap_2030_t"] > 0].sort_values("gap_2030_pct", ascending=False)
os.makedirs(OUT_DIR, exist_ok=True)
out = os.path.join(OUT_DIR, "shortlist.csv")
short.to_csv(out, index=False)

show = [c for c in ["pid", "name", "addr", "built", "gfa", "eui", "E_2030", "L_2030",
                    "gap_2030_pct", "penalty_2030_$", "over_2024"] if c in short]
pd.set_option("display.width", 200, "display.max_columns", 20)
print(f"\n{len(short)} candidates over their 2030 limit. Top 20 by % over:\n")
print(short[show].head(20).round(1).to_string(index=False))
print(f"\nSaved {out}")
print("Next: look up the top 5-10 in MapPLUTO and on Street View, and pick one with a simple shape.")