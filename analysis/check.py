import pandas as pd

a = pd.read_csv("data/raw/ll84_annual.csv", low_memory=False)
m = pd.read_csv("data/raw/ll84_monthly.csv", low_memory=False)
clean = lambda s: s.astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
num = lambda s: pd.to_numeric(s.astype(str).str.replace(",", ""), errors="coerce")

a = a[a["report_year"] == 2025]
a = a[a["primary_property_type_self"].astype(str).str.contains("Office", case=False)]
gfa = num(a["property_gfa_self_reported"])
a = a[(gfa >= 50000) & (gfa <= 150000)]
office_ids = set(clean(a["property_id"]))
m["pid"] = clean(m["property_id"])

print("Offices:", len(office_ids))
print("Sample office IDs: ", sorted(office_ids)[:5])
print("Sample monthly IDs:", m["pid"].drop_duplicates().head(5).tolist())
hit = m[m["pid"].isin(office_ids)]
print("Offices found in monthly data:", hit["pid"].nunique())

if len(hit):
    hit = hit.assign(e=num(hit["electricity_use_kbtu"]), g=num(hit["natural_gas_use_kbtu"]))
    for y in [2023, 2024, 2025]:
        h = hit[hit["calendar_year"] == y]
        e12 = (h[h.e > 0].groupby("pid")["month"].nunique() == 12).sum()
        g12 = (h[h.g > 0].groupby("pid")["month"].nunique() == 12).sum()
        print(f"{y}: offices with 12 months of electricity: {e12}, of gas: {g12}")
    one = hit["pid"].iloc[0]
    print("\nExample office", one)
    print(hit[hit["pid"] == one][["calendar_year", "month", "electricity_use_kbtu", "natural_gas_use_kbtu"]].tail(14).to_string())