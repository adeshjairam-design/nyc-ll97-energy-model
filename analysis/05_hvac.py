"""
05_hvac.py  -  EN-01, 151 W 30th St
Baseline HVAC + service hot water, as surveyed:
  * Heating: gas boiler -> radiators in every zone
      (EnergyPlus has no steam heating plant, so the steam system is modeled
       as a hot-water boiler + convective baseboards, with a low boiler
       efficiency standing in for steam distribution losses)
  * Cooling: tenant split DX units -> one cooling-only DX unit per zone,
      no mechanical outdoor air (old loft: fresh air via windows/infiltration)
  * Kitchen: 3,000 cfm hood exhaust during kitchen hours (pulls in outdoor air)
  * Service hot water: one gas water heater for restaurant + office restrooms
  * Monthly electricity and gas meters for calibration
Run with OpenStudio CLOSED, from the project folder:
    py analysis\\05_hvac.py
"""
import shutil
import sys
from pathlib import Path

import openstudio

ROOT = Path(__file__).resolve().parent.parent
OSM = ROOT / "model" / "baseline.osm"
BACKUP = ROOT / "model" / "baseline_before_05.osm"
M = openstudio.model

CFM = 0.000471947   # m3/s per cfm
GPM = 6.30902e-5    # m3/s per gpm

BOILER_EFF = 0.70        # seasonal, incl. steam distribution losses (calibration knob)
DX_COP = 3.0             # ~EER 9.8, older split systems (calibration knob)
HOOD_CFM = 3000
SWH_EFF = 0.80
SWH_GAL = 100


def C(f):
    return (f - 32) / 1.8


def const_temp(model, name, f):
    s = M.ScheduleConstant(model)
    s.setName(name)
    s.setValue(C(f))
    return s


def find_schedule(model, name):
    s = model.getScheduleRulesetByName(name)
    if not s.is_initialized():
        sys.exit(f"Schedule '{name}' not found. Run 04_space_types_loads.py first.")
    return s.get()


def heating_loop(model):
    loop = M.PlantLoop(model)
    loop.setName("Heating loop (steam modeled as hot water)")
    sz = loop.sizingPlant()
    sz.setLoopType("Heating")
    sz.setDesignLoopExitTemperature(C(180))
    sz.setLoopDesignTemperatureDifference(20 / 1.8)

    pump = M.PumpVariableSpeed(model)
    pump.addToNode(loop.supplyInletNode())

    boiler = M.BoilerHotWater(model)
    boiler.setName("Gas boiler")
    boiler.setFuelType("NaturalGas")
    boiler.setNominalThermalEfficiency(BOILER_EFF)
    loop.addSupplyBranchForComponent(boiler)
    loop.addSupplyBranchForComponent(M.PipeAdiabatic(model))  # bypass
    M.PipeAdiabatic(model).addToNode(loop.supplyOutletNode())

    spm = M.SetpointManagerScheduled(model, const_temp(model, "HW supply 180F", 180))
    spm.addToNode(loop.supplyOutletNode())

    loop.addDemandBranchForComponent(M.PipeAdiabatic(model))   # demand bypass
    return loop


def swh_loop(model, office_sched, kitchen_sched):
    loop = M.PlantLoop(model)
    loop.setName("Service hot water loop")
    sz = loop.sizingPlant()
    sz.setLoopType("Heating")
    sz.setDesignLoopExitTemperature(C(140))
    sz.setLoopDesignTemperatureDifference(5)

    M.PumpConstantSpeed(model).addToNode(loop.supplyInletNode())
    wh = M.WaterHeaterMixed(model)
    wh.setName("Gas water heater")
    wh.setHeaterFuelType("NaturalGas")
    wh.setHeaterThermalEfficiency(SWH_EFF)
    wh.setTankVolume(SWH_GAL * 0.00378541)
    wh.setHeaterMaximumCapacity(58600)     # ~200 kBtu/h
    wh.setSetpointTemperatureSchedule(const_temp(model, "SWH tank 140F", 140))
    wh.setAmbientTemperatureIndicator("Schedule")
    wh.setAmbientTemperatureSchedule(const_temp(model, "Basement 65F", 65))
    loop.addSupplyBranchForComponent(wh)
    loop.addSupplyBranchForComponent(M.PipeAdiabatic(model))
    M.PipeAdiabatic(model).addToNode(loop.supplyOutletNode())
    M.SetpointManagerScheduled(model, const_temp(model, "SWH supply 140F", 140)).addToNode(
        loop.supplyOutletNode())

    mixed = const_temp(model, "SWH fixture 110F", 110)
    conn = M.WaterUseConnections(model)
    for name, gpm, sched in (("Restaurant hot water", 3.0, kitchen_sched),
                             ("Office restroom hot water", 2.0, office_sched)):
        d = M.WaterUseEquipmentDefinition(model)
        d.setName(name)
        d.setPeakFlowRate(gpm * GPM)
        d.setTargetTemperatureSchedule(mixed)
        eq = M.WaterUseEquipment(d)
        eq.setName(name)
        eq.setFlowRateFractionSchedule(sched)
        conn.addWaterUseEquipment(eq)
    loop.addDemandBranchForComponent(conn)
    loop.addDemandBranchForComponent(M.PipeAdiabatic(model))
    model.getSiteWaterMainsTemperature()  # mains temp from weather file
    return loop


def cooling_unit(model, zone):
    fan = M.FanOnOff(model, model.alwaysOnDiscreteSchedule())  # cycling fan needs On/Off type
    fan.setFanTotalEfficiency(0.5)
    fan.setPressureRise(150)  # Pa, ductless head
    coil = M.CoilCoolingDXSingleSpeed(model)
    coil.setRatedCOP(DX_COP)
    heat = M.CoilHeatingElectric(model, model.alwaysOffDiscreteSchedule())  # cooling only: coil never available
    ptac = M.ZoneHVACPackagedTerminalAirConditioner(
        model, model.alwaysOnDiscreteSchedule(), fan, heat, coil)
    ptac.setName(f"Split DX {zone.nameString().replace('TZ_', '')}")
    ptac.setOutdoorAirFlowRateDuringCoolingOperation(0.0)
    ptac.setOutdoorAirFlowRateDuringHeatingOperation(0.0)
    ptac.setOutdoorAirFlowRateWhenNoCoolingorHeatingisNeeded(0.0)
    ptac.setSupplyAirFanOperatingModeSchedule(model.alwaysOffDiscreteSchedule())  # fan cycles
    ptac.addToThermalZone(zone)
    return ptac


def radiator(model, zone, loop):
    coil = M.CoilHeatingWaterBaseboard(model)
    bb = M.ZoneHVACBaseboardConvectiveWater(model, model.alwaysOnDiscreteSchedule(), coil)
    bb.setName(f"Radiator {zone.nameString().replace('TZ_', '')}")
    loop.addDemandBranchForComponent(coil)
    bb.addToThermalZone(zone)
    return bb


def main():
    if not OSM.exists():
        sys.exit(f"Not found: {OSM}")
    om = M.Model.load(openstudio.path(str(OSM)))
    if not om.is_initialized():
        sys.exit("Could not open model")
    model = om.get()

    if model.getPlantLoops():
        sys.exit("Model already has HVAC. Restore the backup first:\n"
                 "  Copy-Item model\\baseline_before_05.osm model\\baseline.osm -Force")
    shutil.copy(OSM, BACKUP)

    office_occ = find_schedule(model, "Office occupancy")
    kitchen_gas = find_schedule(model, "Kitchen gas")

    hw = heating_loop(model)
    swh_loop(model, office_occ, kitchen_gas)

    n = 0
    for zone in sorted(model.getThermalZones(), key=lambda z: z.nameString()):
        radiator(model, zone, hw)
        cooling_unit(model, zone)
        n += 1
        if zone.nameString() == "TZ_L01_Rear":
            v = M.ZoneVentilationDesignFlowRate(model)
            v.setName("Kitchen hood exhaust")
            v.setDesignFlowRate(HOOD_CFM * CFM)
            v.setVentilationType("Exhaust")
            v.setSchedule(kitchen_gas)
            v.addToThermalZone(zone)

    # Sizing and run settings
    sp = model.getSizingParameters()
    sp.setHeatingSizingFactor(1.25)
    sp.setCoolingSizingFactor(1.15)
    model.getTimestep().setNumberOfTimestepsPerHour(4)
    sc = model.getSimulationControl()
    sc.setDoZoneSizingCalculation(True)
    sc.setDoSystemSizingCalculation(True)
    sc.setDoPlantSizingCalculation(True)
    sc.setRunSimulationforSizingPeriods(False)
    sc.setRunSimulationforWeatherFileRunPeriods(True)

    # Monthly meters for calibration
    for meter in ("Electricity:Facility", "NaturalGas:Facility",
                  "Heating:NaturalGas", "WaterSystems:NaturalGas",
                  "InteriorEquipment:NaturalGas", "Cooling:Electricity",
                  "InteriorLights:Electricity", "InteriorEquipment:Electricity",
                  "Fans:Electricity", "Pumps:Electricity"):
        om_ = M.OutputMeter(model)
        om_.setName(meter)
        om_.setReportingFrequency("Monthly")

    model.save(openstudio.path(str(OSM)), True)
    print(f"Zones with radiator + split DX: {n}")
    print(f"Boiler efficiency {BOILER_EFF}, DX COP {DX_COP}, hood {HOOD_CFM} cfm, "
          f"SWH {SWH_GAL} gal @ {SWH_EFF}")
    print(f"Plant loops: {[l.nameString() for l in model.getPlantLoops()]}")
    print(f"Saved {OSM}\nBackup at {BACKUP}")


if __name__ == "__main__":
    main()