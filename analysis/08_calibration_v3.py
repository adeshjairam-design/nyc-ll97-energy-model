"""
08_calibration_v3.py  -  EN-01, 151 W 30th St
Calibration round 3, based on v2 vs. actual:

  v2 result                                   Change in v3
  ------------------------------------------  ------------------------------------------
  Electricity +11%, too high in summer and    Base load: half its heat leaves the
  in Mar/Nov/Dec: the 198 kW base load's      conditioned space (FractionLost = 0.5),
  heat makes the DX units cool all year       e.g. basement / elevator machine room /
                                              rooftop condensers
  Gas -65%: the base load's heat now does     Heating back to 72 F around the clock
  most of the heating, and the setback cut    (old steam: hard to control, overheats);
  heating further                             boiler seasonal efficiency 0.70 -> 0.62
                                              (steam distribution + jacket losses)
Run with OpenStudio CLOSED, from the project folder:
    py analysis\\08_calibration_v3.py
Then run the simulation, File > Save, and:
    py analysis\\06_calibration_check.py v3
"""
import shutil
import sys
from pathlib import Path

import openstudio

ROOT = Path(__file__).resolve().parent.parent
OSM = ROOT / "model" / "baseline.osm"
BACKUP = ROOT / "model" / "baseline_before_08.osm"
M = openstudio.model

BASE_FRACTION_LOST = 0.5
HTG_F = 72
BOILER_EFF = 0.62


def C(f):
    return (f - 32) / 1.8


def main():
    om = M.Model.load(openstudio.path(str(OSM)))
    if not om.is_initialized():
        sys.exit("Could not open model")
    model = om.get()

    base = model.getElectricEquipmentDefinitionByName("Base load 24/7 (unexplained)")
    if not base.is_initialized():
        sys.exit("Base load not found. Run 07_calibration_v2.py first.")
    if model.getScheduleConstantByName(f"Heating {HTG_F}F constant (v3)").is_initialized():
        sys.exit("v3 changes are already in the model. Restore model/baseline_before_08.osm to redo.")
    shutil.copy(OSM, BACKUP)

    base.get().setFractionLost(BASE_FRACTION_LOST)

    hs = M.ScheduleConstant(model)
    hs.setName(f"Heating {HTG_F}F constant (v3)")
    hs.setValue(C(HTG_F))
    for t in model.getThermostatSetpointDualSetpoints():
        t.setHeatingSetpointTemperatureSchedule(hs)

    for b in model.getBoilerHotWaters():
        b.setNominalThermalEfficiency(BOILER_EFF)

    model.save(openstudio.path(str(OSM)), True)
    print(f"Base load fraction lost: {BASE_FRACTION_LOST}")
    print(f"Heating setpoint: {HTG_F} F constant (warm-weather shutdown at 55 F kept)")
    print(f"Boiler efficiency: {BOILER_EFF}")
    print(f"Saved {OSM}\nBackup at {BACKUP}")


if __name__ == "__main__":
    main()