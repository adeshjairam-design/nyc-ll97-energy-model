"""
09_amy_weather.py  -  EN-01, 151 W 30th St
Builds an ACTUAL 2025 weather file (AMY) for LaGuardia and points the model at it,
so the simulation sees the real 2025 weather (e.g. the cold December).

NOAA's old ISD / ISD-Lite archive stopped updating in August 2025, so this uses
its replacement, GHCNh (Global Historical Climatology Network - hourly), station
USW00014732 (LaGuardia). Measured temperature, dew point, humidity, pressure and
wind replace the typical-year values in the TMYx file. Solar and sky fields stay
from TMYx (airport stations don't measure solar radiation).

Run with OpenStudio CLOSED, from the project folder:
    py analysis\\09_amy_weather.py
If the download is blocked, download the .psv file in a browser from the URL
the script prints, save it in the weather folder, and run the script again.
To go back to the typical year:
    py analysis\\09_amy_weather.py --tmy
"""
import shutil
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OSM = ROOT / "model" / "baseline.osm"
BACKUP = ROOT / "model" / "baseline_before_09.osm"
WX = ROOT / "weather"
YEAR = 2025
STATION = "USW00014732"   # LaGuardia Airport
TMY = WX / "USA_NY_New.York-LaGuardia.AP.725030_TMYx.epw"
AMY = WX / f"USA_NY_LaGuardia_AMY{YEAR}.epw"
PSV = WX / f"GHCNh_{STATION}_{YEAR}.psv"
URL = ("https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/"
       f"access/by-year/{YEAR}/psv/GHCNh_{STATION}_{YEAR}.psv")
UTC_OFFSET = -5           # EPW uses local standard time (EST)
MAX_GAP_HOURS = 6         # interpolate gaps up to this long; longer gaps keep TMY values


def download():
    if PSV.exists():
        return
    print(f"Downloading {URL}")
    try:
        urllib.request.urlretrieve(URL, PSV)
    except Exception as e:
        sys.exit(f"Download failed ({e}).\nOpen this URL in a browser, save the file as\n  {PSV}\n"
                 "and run the script again.")


def col(df, *names):
    low = {c.lower(): c for c in df.columns}
    for n in names:
        if n in low:
            return low[n]
    return None


def hourly_obs():
    raw = pd.read_csv(PSV, sep="|", low_memory=False)
    if col(raw, "date"):
        t = pd.to_datetime(raw[col(raw, "date")], utc=True, errors="coerce")
    else:
        t = pd.to_datetime(dict(year=raw[col(raw, "year")], month=raw[col(raw, "month")],
                                day=raw[col(raw, "day")], hour=raw[col(raw, "hour")],
                                minute=raw[col(raw, "minute")] if col(raw, "minute") else 0),
                           utc=True, errors="coerce")
    fields = {
        "db": col(raw, "temperature"),
        "dp": col(raw, "dew_point_temperature"),
        "rh": col(raw, "relative_humidity"),
        "p": col(raw, "station_level_pressure"),
        "wd": col(raw, "wind_direction"),
        "ws": col(raw, "wind_speed"),
    }
    missing = [k for k, v in fields.items() if v is None and k in ("db", "dp")]
    if missing:
        sys.exit(f"Unexpected file format, columns found: {list(raw.columns)[:40]}")
    df = pd.DataFrame({k: pd.to_numeric(raw[v], errors="coerce") if v else np.nan
                       for k, v in fields.items()})
    df["t"] = t
    df = df.dropna(subset=["t"])
    # convert UTC -> local standard time, then label each value with the hour it ENDS
    df["t"] = df["t"].dt.tz_localize(None) + pd.to_timedelta(UTC_OFFSET, unit="h")
    df["t"] = df["t"].dt.ceil("h")
    h = df.groupby("t").mean(numeric_only=True)
    idx = pd.date_range(f"{YEAR}-01-01 01:00", f"{YEAR + 1}-01-01 00:00", freq="h")
    h = h.reindex(idx)
    gaps = int(h["db"].isna().sum())
    h = h.interpolate(limit=MAX_GAP_HOURS, limit_area="inside")
    if "p" in h and h["p"].notna().any():
        h["p"] = h["p"] * 100          # hPa -> Pa
    return h, gaps


def build_amy():
    download()
    obs, gaps = hourly_obs()
    lines = TMY.read_text(encoding="latin-1").splitlines()
    header, rows = lines[:8], [r.split(",") for r in lines[8:]]
    if len(rows) != 8760:
        sys.exit(f"TMY file has {len(rows)} rows, expected 8760")

    replaced = 0
    for i, r in enumerate(rows):
        o = obs.iloc[i]
        r[0] = str(YEAR)
        if not np.isnan(o["db"]):
            r[6] = f"{o['db']:.1f}"
            replaced += 1
        if not np.isnan(o["dp"]):
            r[7] = f"{o['dp']:.1f}"
        rh = o["rh"]
        if np.isnan(rh) and not np.isnan(o["db"]) and not np.isnan(o["dp"]):
            es = lambda T: np.exp(17.625 * T / (T + 243.04))
            rh = 100 * es(o["dp"]) / es(o["db"])
        if not np.isnan(rh):
            r[8] = f"{min(max(rh, 0), 100):.0f}"
        if not np.isnan(o["p"]):
            r[9] = f"{o['p']:.0f}"
        if not np.isnan(o["wd"]):
            r[20] = f"{o['wd'] % 360:.0f}"
        if not np.isnan(o["ws"]):
            r[21] = f"{o['ws']:.1f}"

    first_dow = pd.Timestamp(f"{YEAR}-01-01").day_name()
    for k, line in enumerate(header):
        if line.startswith("DATA PERIODS"):
            p = line.split(",")
            p[4] = first_dow
            header[k] = ",".join(p)
        if line.startswith("COMMENTS 2"):
            header[k] = (f"COMMENTS 2, AMY {YEAR}: dry bulb/dew point/RH/pressure/wind from NOAA GHCNh "
                         f"{STATION}; solar and sky fields from TMYx")
    AMY.write_text("\n".join(header + [",".join(r) for r in rows]) + "\n", encoding="latin-1")

    t = pd.to_numeric(pd.Series([r[6] for r in rows]))
    by_month = t.groupby(obs.index[:8760].month).mean() * 1.8 + 32
    print(f"Hours with measured temperature: {replaced} of 8760 "
          f"({gaps} missing before gap-filling)")
    print("Monthly mean dry bulb (F): " + ", ".join(f"{m}:{v:.0f}" for m, v in by_month.items()))
    print(f"Created {AMY}")
    return AMY


def set_weather(epw_path):
    import openstudio
    om = openstudio.model.Model.load(openstudio.path(str(OSM)))
    if not om.is_initialized():
        sys.exit("Could not open model")
    model = om.get()
    shutil.copy(OSM, BACKUP)
    epw = openstudio.EpwFile(openstudio.path(str(epw_path)))
    openstudio.model.WeatherFile.setWeatherFile(model, epw)
    model.save(openstudio.path(str(OSM)), True)
    print(f"Model weather file set to {epw_path.name} ({epw.startDate()} to {epw.endDate()})")
    print(f"Saved {OSM}\nBackup at {BACKUP}")


if __name__ == "__main__":
    set_weather(TMY if "--tmy" in sys.argv else build_amy())