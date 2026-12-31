"""
11_ll97_scenarios.py  -  EN-01, 151 W 30th St
LL97 emissions + penalty for the calibrated baseline and retrofit scenarios.

For each scenario: copy model/baseline.osm, apply the change, simulate with the
OpenStudio CLI (installed with the OpenStudio Application), read annual
electricity + gas, and compute LL97 emissions/penalty for 2024-29 and 2030-34.

Run from the project folder (OpenStudio App can stay open, it isn't touched):
    py analysis\\11_ll97_scenarios.py                 # all scenarios (~3 min each)
    py analysis\\11_ll97_scenarios.py baseline base50  # just these
    py analysis\\11_ll97_scenarios.py --list
    py analysis\\11_ll97_scenarios.py heatpump package_hp   (needs baseline run first)
Outputs:
    model/scenarios/<name>/...                 (models + simulation runs)
    data/processed/ll97_scenarios.csv
    figures/ll97_scenarios.png
"""
import glob
import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pandas as pd
import openstudio

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "model" / "baseline.osm"
OUT = ROOT / "model" / "scenarios"
M = openstudio.model

# ---- LL97 (1 RCNY 103-14, adopted rule) -----------------------------------
GFA_FT2 = 85517
PERIODS = {
    "2024-29": {"limit": 0.00758, "elec": 0.000288962},      # tCO2e/ft2, tCO2e/kWh
    "2030-34": {"limit": 0.002690852, "elec": 0.000145},
}
GAS_T_PER_KBTU = 0.00005311
PENALTY_PER_T = 268
J_PER_KWH, J_PER_KBTU = 3.6e6, 1.055056e6
CFM, FT2 = 0.000471947, 0.09290304


# ---- scenario definitions ---------------------------------------------------
def scale_base_load(model, keep):
    d = model.getElectricEquipmentDefinitionByName("Base load 24/7 (unexplained)")
    if not d.is_initialized():
        sys.exit("Base load not found in baseline model.")
    d = d.get()
    d.setWattsperSpaceFloorArea(d.wattsperSpaceFloorArea().get() * keep)


def new_windows(model):
    g = M.SimpleGlazing(model, 1.70, 0.40)        # U-0.30 IP, SHGC 0.40
    g.setVisibleTransmittance(0.60)
    g.setName("Double low-e, thermally broken frame")
    c = M.Construction(model)
    c.setName("Window retrofit U-0.30")
    v = M.MaterialVector()
    v.append(g)
    c.setLayers(v)
    for s in model.getSubSurfaces():
        s.setConstruction(c)


def air_seal(model, cfm_ft2=0.25):
    for inf in model.getSpaceInfiltrationDesignFlowRates():
        inf.setFlowperExteriorSurfaceArea(cfm_ft2 * CFM / FT2)


def led_lighting(model, lpd_office=0.6):
    for d in model.getLightsDefinitions():
        if d.nameString().startswith("Office"):
            d.setWattsperSpaceFloorArea(lpd_office / FT2)


# ---- heat pumps: cold-climate ductless heat pumps replace steam + split AC ----
HP_HEAT_OVERSIZE = 1.3      # cold-climate units keep more capacity in the cold than E+ default curves
HP_COOL_OVERSIZE = 1.15
HP_HEAT_COP, HP_COOL_COP = 3.5, 4.0
HP_MIN_OAT_C = -20.0        # compressor runs down to -4 F; electric backup below / when short
CFM_PER_TON = 400


def zone_design_loads():
    """Heating and cooling design loads (W) per zone from the baseline scenario's sizing run."""
    sql = OUT / "baseline" / "run" / "eplusout.sql"
    if not sql.exists():
        sys.exit("Heat pump sizing needs the baseline run first:  py analysis\\11_ll97_scenarios.py baseline")
    with sqlite3.connect(sql) as con:
        rows = con.execute("SELECT ZoneName, LoadType, UserDesLoad FROM ZoneSizes").fetchall()
    loads = {}
    for zone, kind, w in rows:
        loads.setdefault(zone.upper(), {"Heating": 0.0, "Cooling": 0.0})[kind] = max(w or 0.0, 0.0)
    return loads


def heat_pumps(model):
    loads = zone_design_loads()
    for z in model.getThermalZones():
        for eq in list(z.equipment()):
            for cast in ("to_ZoneHVACBaseboardConvectiveWater", "to_ZoneHVACPackagedTerminalAirConditioner"):
                o = getattr(eq, cast)()
                if o.is_initialized():
                    o.get().remove()
    for loop in model.getPlantLoops():
        if loop.nameString().startswith("Heating loop"):
            loop.remove()

    total_kw = 0.0
    for z in model.getThermalZones():
        L = loads.get(z.nameString().upper(), {"Heating": 0.0, "Cooling": 0.0})
        cap = max(HP_HEAT_OVERSIZE * L["Heating"], HP_COOL_OVERSIZE * L["Cooling"], 2000.0)
        flow = cap / 3517.0 * CFM_PER_TON * CFM
        total_kw += cap / 1000

        fan = M.FanOnOff(model, model.alwaysOnDiscreteSchedule())
        fan.setFanTotalEfficiency(0.55)
        fan.setPressureRise(150)
        fan.setMaximumFlowRate(flow)
        clg = M.CoilCoolingDXSingleSpeed(model)
        clg.setRatedCOP(HP_COOL_COP)
        clg.setRatedTotalCoolingCapacity(cap)
        clg.setRatedAirFlowRate(flow)
        htg = M.CoilHeatingDXSingleSpeed(model)
        htg.setRatedCOP(HP_HEAT_COP)
        htg.setRatedTotalHeatingCapacity(cap)
        htg.setRatedAirFlowRate(flow)
        htg.setMinimumOutdoorDryBulbTemperatureforCompressorOperation(HP_MIN_OAT_C)
        supp = M.CoilHeatingElectric(model, model.alwaysOnDiscreteSchedule())

        hp = M.ZoneHVACPackagedTerminalHeatPump(
            model, model.alwaysOnDiscreteSchedule(), fan, htg, clg, supp)
        hp.setName(f"Heat pump {z.nameString().replace('TZ_', '')}")
        hp.setSupplyAirFlowRateDuringCoolingOperation(flow)
        hp.setSupplyAirFlowRateDuringHeatingOperation(flow)
        hp.setOutdoorAirFlowRateDuringCoolingOperation(0.0)
        hp.setOutdoorAirFlowRateDuringHeatingOperation(0.0)
        hp.setOutdoorAirFlowRateWhenNoCoolingorHeatingisNeeded(0.0)
        hp.setSupplyAirFanOperatingModeSchedule(model.alwaysOffDiscreteSchedule())
        hp.addToThermalZone(z)
    print(f"  heat pumps: {len(model.getThermalZones())} zones, {total_kw:.0f} kW "
          f"({total_kw / 3.517:.0f} tons) total rated capacity")


def electric_dhw(model):
    """Gas water heater -> electric (resistance, conservative; a heat pump water heater would use ~1/3 the energy)."""
    for wh in model.getWaterHeaterMixeds():
        wh.setHeaterFuelType("Electricity")
        wh.setHeaterThermalEfficiency(1.0)
        wh.setOffCycleParasiticFuelType("Electricity")
        wh.setOnCycleParasiticFuelType("Electricity")


SCENARIOS = {
    "baseline":  ("Calibrated baseline (v6)", lambda m: None),
    "base25":    ("Base load -25%", lambda m: scale_base_load(m, 0.75)),
    "base50":    ("Base load -50%", lambda m: scale_base_load(m, 0.50)),
    "base75":    ("Base load -75%", lambda m: scale_base_load(m, 0.25)),
    "led":       ("Office LED lighting 1.1 -> 0.6 W/ft2", led_lighting),
    "windows":   ("New windows U-0.30 / SHGC 0.40", new_windows),
    "airseal":   ("Air sealing 0.40 -> 0.25 cfm/ft2", air_seal),
    "envelope":  ("Windows + air sealing", lambda m: (new_windows(m), air_seal(m))),
    "package":   ("Base load -50% + LED + windows + air sealing",
                  lambda m: (scale_base_load(m, 0.5), led_lighting(m), new_windows(m), air_seal(m))),
    "heatpump":  ("Cold-climate heat pumps replace steam boiler + split AC", heat_pumps),
    "package_hp": ("Package + heat pumps",
                   lambda m: (scale_base_load(m, 0.5), led_lighting(m), new_windows(m), air_seal(m),
                              heat_pumps(m))),
    "all_electric": ("Base load -60% + LED + envelope + heat pumps + electric hot water",
                     lambda m: (scale_base_load(m, 0.4), led_lighting(m), new_windows(m), air_seal(m),
                                heat_pumps(m), electric_dhw(m))),
}


# ---- running ----------------------------------------------------------------
def find_cli():
    for a in sys.argv:
        if a.startswith("--cli="):
            return a.split("=", 1)[1]
    pats = [r"C:\Program Files\OpenStudioApplication-*\bin\openstudio.exe",
            r"C:\Program Files\OpenStudio-*\bin\openstudio.exe",
            r"C:\openstudioapplication-*\bin\openstudio.exe"]
    hits = sorted(h for p in pats for h in glob.glob(p))
    if not hits:
        sys.exit("OpenStudio CLI not found. Pass it explicitly, e.g.\n"
                 '  py analysis\\11_ll97_scenarios.py --cli="C:\\path\\to\\openstudio.exe"')
    return hits[-1]


def weather_path(model):
    wf = model.getWeatherFile()
    p = wf.path()
    if p.is_initialized():
        cand = Path(str(p.get()))
        for c in (cand, BASE.with_suffix("") / cand, ROOT / "weather" / cand.name):
            if c.exists():
                return c.resolve()
    sys.exit("Could not locate the model's weather file. Rerun 09_amy_weather.py.")


def run(name, apply, cli, epw):
    d = OUT / name
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    model = M.Model.load(openstudio.path(str(BASE))).get()
    apply(model)
    osm = d / f"{name}.osm"
    model.save(openstudio.path(str(osm)), True)
    osw = d / "workflow.osw"
    osw.write_text(json.dumps({"seed_file": osm.name, "weather_file": str(epw), "steps": []}, indent=2))
    print(f"  simulating {name} ...", flush=True)
    r = subprocess.run([cli, "run", "-w", str(osw)], capture_output=True, text=True)
    sql = d / "run" / "eplusout.sql"
    if r.returncode != 0 or not sql.exists():
        err = d / "run" / "eplusout.err"
        tail = err.read_text(errors="ignore")[-1500:] if err.exists() else r.stderr[-1500:]
        print(f"  FAILED {name}\n{tail}")
        return None
    return sql


def annual(sql):
    q = """SELECT d.Name, SUM(r.Value) FROM ReportData r
           JOIN ReportDataDictionary d ON r.ReportDataDictionaryIndex = d.ReportDataDictionaryIndex
           WHERE d.ReportingFrequency = 'Monthly'
             AND d.Name IN ('Electricity:Facility', 'NaturalGas:Facility')
           GROUP BY d.Name"""
    with sqlite3.connect(sql) as con:
        v = dict(con.execute(q).fetchall())
    return v.get("Electricity:Facility", 0) / J_PER_KWH, v.get("NaturalGas:Facility", 0) / J_PER_KBTU


def ll97(kwh, kbtu):
    row = {}
    for per, c in PERIODS.items():
        e = kwh * c["elec"] + kbtu * GAS_T_PER_KBTU
        lim = GFA_FT2 * c["limit"]
        row[f"tCO2e_{per}"] = e
        row[f"limit_{per}"] = lim
        row[f"over_t_{per}"] = max(e - lim, 0)
        row[f"penalty_{per}"] = max(e - lim, 0) * PENALTY_PER_T
    return row


def main():
    if "--list" in sys.argv:
        for k, (desc, _) in SCENARIOS.items():
            print(f"{k:12s} {desc}")
        return
    names = [a for a in sys.argv[1:] if not a.startswith("--")] or list(SCENARIOS)
    bad = [n for n in names if n not in SCENARIOS]
    if bad:
        sys.exit(f"Unknown scenario(s): {bad}. Use --list.")
    cli = find_cli()
    epw = weather_path(M.Model.load(openstudio.path(str(BASE))).get())
    print(f"OpenStudio CLI: {cli}\nWeather: {epw.name}\n")

    csv = ROOT / "data" / "processed" / "ll97_scenarios.csv"
    old = pd.read_csv(csv).set_index("scenario") if csv.exists() else pd.DataFrame()
    rows = {}
    for n in names:
        desc, apply = SCENARIOS[n]
        print(f"[{n}] {desc}")
        sql = run(n, apply, cli, epw)
        if sql is None:
            continue
        kwh, kbtu = annual(sql)
        rows[n] = {"description": desc, "elec_kwh": kwh, "gas_kbtu": kbtu,
                   "site_eui_kbtu_ft2": (kwh * 3.412 + kbtu) / GFA_FT2, **ll97(kwh, kbtu)}
    if not rows:
        sys.exit("No scenarios completed.")
    new = pd.DataFrame(rows).T
    df = new.combine_first(old) if not old.empty else new
    df = df.reindex([k for k in SCENARIOS if k in df.index])
    df.index.name = "scenario"
    csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv)

    show = pd.DataFrame({
        "EUI": df["site_eui_kbtu_ft2"].astype(float).round(1),
        "elec MWh": (df["elec_kwh"].astype(float) / 1000).round(0),
        "gas MMBtu": (df["gas_kbtu"].astype(float) / 1000).round(0),
        "t 2024-29": df["tCO2e_2024-29"].astype(float).round(0),
        "$/yr 2024-29": df["penalty_2024-29"].astype(float).round(-2),
        "t 2030-34": df["tCO2e_2030-34"].astype(float).round(0),
        "$/yr 2030-34": df["penalty_2030-34"].astype(float).round(-2),
    })
    print(f"\nLimits: 2024-29 {GFA_FT2*PERIODS['2024-29']['limit']:.0f} t, "
          f"2030-34 {GFA_FT2*PERIODS['2030-34']['limit']:.0f} t   (penalty ${PENALTY_PER_T}/t)\n")
    print(show.to_string())
    print(f"\nSaved {csv}")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(11, 5))
        x = range(len(df))
        w = 0.38
        ax.bar([i - w/2 for i in x], df["tCO2e_2024-29"].astype(float), w, label="Emissions, 2024-29 coefficients", color="#868e96")
        ax.bar([i + w/2 for i in x], df["tCO2e_2030-34"].astype(float), w, label="Emissions, 2030-34 coefficients", color="#1c7ed6")
        ax.axhline(GFA_FT2 * PERIODS["2024-29"]["limit"], color="#868e96", ls="--", label="Limit 2024-29")
        ax.axhline(GFA_FT2 * PERIODS["2030-34"]["limit"], color="#1c7ed6", ls="--", label="Limit 2030-34")
        ax.set_xticks(list(x))
        ax.set_xticklabels(df.index, rotation=20)
        ax.set_ylabel("tCO2e / year")
        ax.set_title("151 W 30th St: LL97 emissions by retrofit scenario")
        ax.legend(fontsize=8)
        ax.grid(axis="y", alpha=0.3)
        fig.tight_layout()
        png = ROOT / "figures" / "ll97_scenarios.png"
        png.parent.mkdir(exist_ok=True)
        fig.savefig(png, dpi=150)
        print(f"Saved {png}")
    except ImportError:
        pass


if __name__ == "__main__":
    main()