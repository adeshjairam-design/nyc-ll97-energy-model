"""
10_calibration_v5.py  -  EN-01, 151 W 30th St
Calibration round 5 (on actual 2025 weather), based on v4_amy vs. actual:

  v4_amy result                                Change in v5
  -------------------------------------------  -----------------------------------------
  Model gas too HIGH in the coldest month      Infiltration 0.40 -> 0.30 cfm/ft2 ext.
  (Jan +19%): heating rises too steeply with   surface (less heat loss per degree of
  falling outdoor temperature                  cold)
  Model gas too LOW in mild heating months     Warm-weather shutdown 55 F -> 62 F.
  (Mar, Nov, Dec): the real boiler runs on     NYC's heat law requires 62 F indoors at
  milder days than the model allows            night all heat season, whatever the
                                               outdoor temperature, so real boilers run
                                               on mild nights too
  Summer gas ~3,000 vs actual 7,000-14,000     Office hot water 0.5 -> 1.0 gpm peak
  kBtu/month

Run with OpenStudio CLOSED, from the project folder:
    py analysis\\10_calibration_v5.py
Then open the model, Run Simulation, File > Save, and:
    py analysis\\06_calibration_check.py v5
"""
import shutil
import sys
from pathlib import Path

import openstudio

ROOT = Path(__file__).resolve().parent.parent
OSM = ROOT / "model" / "baseline.osm"
BACKUP = ROOT / "model" / "baseline_before_10.osm"
M = openstudio.model

INFIL_CFM_FT2 = 0.30
SHUTDOWN_F = 62
OFFICE_DHW_GPM = 1.0
CFM, FT2, GPM = 0.000471947, 0.09290304, 6.30902e-5


def main():
    om = M.Model.load(openstudio.path(str(OSM)))
    if not om.is_initialized():
        sys.exit("Could not open model")
    model = om.get()
    ams = model.getAvailabilityManagerHighTemperatureTurnOffs()
    if not ams:
        sys.exit("Warm-weather shutdown not found. Run 07_calibration_v2.py first.")
    if any(a.nameString() == f"Warm-weather shutdown {SHUTDOWN_F}F" for a in ams):
        sys.exit("v5 changes are already in the model. Restore model/baseline_before_10.osm to redo.")
    shutil.copy(OSM, BACKUP)

    for inf in model.getSpaceInfiltrationDesignFlowRates():
        inf.setFlowperExteriorSurfaceArea(INFIL_CFM_FT2 * CFM / FT2)
        inf.setName(inf.nameString().split(" infiltration")[0] + f" infiltration {INFIL_CFM_FT2} cfm/ft2 ext")

    for a in ams:
        a.setTemperature((SHUTDOWN_F - 32) / 1.8)
        a.setName(f"Warm-weather shutdown {SHUTDOWN_F}F")

    for eq in model.getWaterUseEquipments():
        if eq.nameString().startswith("Office"):
            eq.waterUseEquipmentDefinition().setPeakFlowRate(OFFICE_DHW_GPM * GPM)

    model.save(openstudio.path(str(OSM)), True)
    print(f"Infiltration: {INFIL_CFM_FT2} cfm/ft2 exterior surface "
          f"({len(model.getSpaceInfiltrationDesignFlowRates())} objects)")
    print(f"Warm-weather shutdown: {SHUTDOWN_F} F")
    print(f"Office hot water: {OFFICE_DHW_GPM} gpm peak")
    print(f"Saved {OSM}\nBackup at {BACKUP}")


if __name__ == "__main__":
    main()