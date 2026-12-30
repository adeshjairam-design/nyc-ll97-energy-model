"""
06_calibration_check.py  -  EN-01, 151 W 30th St
Compares the model's monthly electricity and gas with the building's actual
2025 LL84 monthly data, and reports ASHRAE Guideline 14 statistics.

Run from the project folder AFTER a simulation, with the model saved:
    py analysis\\06_calibration_check.py
Optional: label the run
    py analysis\\06_calibration_check.py v2_boiler060

Outputs:
    data/processed/actual_monthly_2025.csv   (downloaded once, then cached)
    data/processed/calibration_<label>.csv
    figures/calibration_<label>.png
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROPERTY_ID = "2903068"
YEAR = 2025
MONTHLY_ID = "fvp3-gcb2"
CACHE = ROOT / "data" / "processed" / f"actual_monthly_{YEAR}.csv"
J_PER_KWH = 3.6e6
J_PER_KBTU = 1.055056e6
KBTU_PER_KWH = 3.412
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


# ------------------------------------------------------------ actual data
def find(cols, *words, exclude=()):
    for c in cols:
        n = c.lower().replace("_", " ")
        if all(w in n for w in words) and not any(x in n for x in exclude):
            return c
    return None


def actual_monthly():
    if CACHE.exists():
        return pd.read_csv(CACHE)
    url = f"https://data.cityofnewyork.us/resource/{MONTHLY_ID}.csv?property_id={PROPERTY_ID}&$limit=5000"
    raw = pd.read_csv(url)
    cols = list(raw.columns)
    c_year = find(cols, "calendar", "year") or find(cols, "year")
    c_month = find(cols, "month")
    c_elec_grid = find(cols, "electricity", "grid")
    c_elec = find(cols, "electricity", "kbtu", exclude=("grid",))
    c_gas = find(cols, "gas")
    print(f"Columns used: year={c_year}, month={c_month}, elec={c_elec_grid}/{c_elec}, gas={c_gas}")

    num = lambda s: pd.to_numeric(s, errors="coerce")
    elec = num(raw[c_elec_grid]) if c_elec_grid else None
    if c_elec:
        elec = num(raw[c_elec]) if elec is None else elec.combine_first(num(raw[c_elec]))
    month_txt = raw[c_month].astype(str).str.extract(r"([A-Za-z]{3})")[0].str.title()
    df = pd.DataFrame({
        "year": num(raw[c_year]),
        "month": month_txt.map({m: i + 1 for i, m in enumerate(MONTHS)}),
        "elec_kwh": elec / KBTU_PER_KWH,
        "gas_kbtu": num(raw[c_gas]) if c_gas else 0.0,
    })
    df = df[df["year"] == YEAR].groupby("month", as_index=False)[["elec_kwh", "gas_kbtu"]].sum()
    if len(df) != 12:
        print(f"WARNING: found {len(df)} months of {YEAR} data, expected 12")
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(CACHE, index=False)
    return df


# ------------------------------------------------------------ model results
def find_sql():
    candidates = list((ROOT / "model").rglob("eplusout.sql"))
    if not candidates:
        sys.exit("No eplusout.sql under model/. In OpenStudio, run the simulation, then File > Save.")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def model_monthly(sql_path):
    q = """
    SELECT t.Month AS month, d.Name AS meter, SUM(r.Value) AS joules
    FROM ReportData r
    JOIN ReportDataDictionary d ON r.ReportDataDictionaryIndex = d.ReportDataDictionaryIndex
    JOIN Time t ON r.TimeIndex = t.TimeIndex
    WHERE d.ReportingFrequency = 'Monthly'
      AND d.Name IN ('Electricity:Facility', 'NaturalGas:Facility')
    GROUP BY t.Month, d.Name
    """
    with sqlite3.connect(sql_path) as con:
        df = pd.read_sql(q, con)
    if df.empty:
        sys.exit("No monthly facility meters in the SQL file. Did 05_hvac.py run before the simulation?")
    p = df.pivot(index="month", columns="meter", values="joules").reset_index()
    return pd.DataFrame({
        "month": p["month"],
        "elec_kwh": p.get("Electricity:Facility", 0) / J_PER_KWH,
        "gas_kbtu": p.get("NaturalGas:Facility", 0) / J_PER_KBTU,
    })


# ------------------------------------------------------------ statistics
def g14(measured, simulated, p=1):
    """ASHRAE Guideline 14. NMBE > 0 means the model UNDER-predicts."""
    n = len(measured)
    mean = measured.mean()
    nmbe = (measured - simulated).sum() / ((n - p) * mean) * 100
    cv = (((measured - simulated) ** 2).sum() / (n - p)) ** 0.5 / mean * 100
    return nmbe, cv


def main():
    label = sys.argv[1] if len(sys.argv) > 1 else "v1"
    act = actual_monthly()
    sql = find_sql()
    mod = model_monthly(sql)
    df = act.merge(mod, on="month", suffixes=("_actual", "_model")).sort_values("month")
    df.insert(1, "mon", [MONTHS[m - 1] for m in df["month"]])

    print(f"\nModel results: {sql}")
    print(f"Run label: {label}\n")
    show = df.copy()
    for c in show.columns[2:]:
        show[c] = show[c].round(0).astype(int)
    print(show.drop(columns="month").to_string(index=False))

    print("\n               Actual        Model     Diff    NMBE    CV(RMSE)   G14 pass?")
    for fuel, unit in (("elec_kwh", "kWh"), ("gas_kbtu", "kBtu")):
        a, m = df[f"{fuel}_actual"], df[f"{fuel}_model"]
        nmbe, cv = g14(a, m)
        ok = "YES" if abs(nmbe) <= 5 and cv <= 15 else "no"
        print(f"{fuel:10s} {a.sum():>12,.0f} {m.sum():>12,.0f} {100*(m.sum()/a.sum()-1):>+7.0f}% "
              f"{nmbe:>+7.1f}%  {cv:>7.1f}%     {ok}")
    print("Targets: |NMBE| <= 5%, CV(RMSE) <= 15%  (NMBE > 0 = model too low)")

    out = ROOT / "data" / "processed" / f"calibration_{label}.csv"
    df.to_csv(out, index=False)
    print(f"\nSaved {out}")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
        for ax, fuel, title, unit in ((axes[0], "elec_kwh", "Electricity", "kWh"),
                                      (axes[1], "gas_kbtu", "Natural gas", "kBtu")):
            ax.plot(df["mon"], df[f"{fuel}_actual"], "o-", color="#222", label="Actual (LL84 2025)")
            ax.plot(df["mon"], df[f"{fuel}_model"], "s--", color="#d9480f", label=f"Model ({label})")
            ax.set_title(f"{title}, monthly")
            ax.set_ylabel(unit)
            ax.grid(alpha=0.3)
            ax.legend()
        fig.suptitle("151 W 30th St: model vs. actual")
        fig.tight_layout()
        png = ROOT / "figures" / f"calibration_{label}.png"
        png.parent.mkdir(exist_ok=True)
        fig.savefig(png, dpi=150)
        print(f"Saved {png}")
    except ImportError:
        print("(Install matplotlib for the chart: py -m pip install matplotlib)")


if __name__ == "__main__":
    main()