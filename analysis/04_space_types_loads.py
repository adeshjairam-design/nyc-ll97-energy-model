"""
04_space_types_loads.py  -  EN-01, 151 W 30th St
Creates space types (office, restaurant dining, restaurant kitchen, retail),
their internal loads and schedules, and zone thermostats.
Run with OpenStudio CLOSED, from the project folder:
    py analysis\\04_space_types_loads.py

Every number here is a baseline ASSUMPTION and a calibration knob.
"""
import shutil
import sys
from pathlib import Path

import openstudio

ROOT = Path(__file__).resolve().parent.parent
OSM = ROOT / "model" / "baseline.osm"
BACKUP = ROOT / "model" / "baseline_before_04.osm"
M = openstudio.model

FT2 = 0.09290304          # m2 per ft2
W_PER_FT2 = 1 / FT2       # W/ft2 -> W/m2
CFM = 0.000471947         # m3/s per cfm


def F_to_C(f):
    return (f - 32) / 1.8


# ---------------------------------------------------------------- schedules
def day_values(sched_day, values):
    sched_day.clearValues()
    for hour, v in enumerate(values, start=1):
        sched_day.addValue(openstudio.Time(0, hour, 0, 0), v)


def ruleset(model, name, weekday, saturday, sunday, type_limits=None):
    """24 hourly values per day type. Holidays follow Sunday."""
    s = M.ScheduleRuleset(model)
    s.setName(name)
    if type_limits:
        s.setScheduleTypeLimits(type_limits)
    day_values(s.defaultDaySchedule(), weekday)
    for label, vals, days in (("Sat", saturday, ["Saturday"]), ("Sun", sunday, ["Sunday"])):
        rule = M.ScheduleRule(s)
        rule.setName(f"{name} {label}")
        for d in days:
            getattr(rule, f"setApply{d}")(True)
        day_values(rule.daySchedule(), vals)
    s.setSummerDesignDaySchedule(s.defaultDaySchedule())
    s.setWinterDesignDaySchedule(s.defaultDaySchedule())
    return s


def const(model, name, value):
    s = M.ScheduleConstant(model)
    s.setName(name)
    s.setValue(value)
    return s


# Hour-by-hour profiles (hour 1 = 0:00-1:00)
OFF = [0.0] * 24
OFFICE_OCC_WD = [0,0,0,0,0,0,0.1,0.2,0.95,0.95,0.95,0.95,0.5,0.95,0.95,0.95,0.95,0.3,0.1,0.1,0.1,0.1,0.05,0.05]
OFFICE_OCC_SAT = [0,0,0,0,0,0,0.1,0.1,0.3,0.3,0.3,0.3,0.1,0.1,0.1,0.1,0.1,0.05,0.05,0,0,0,0,0]
OFFICE_LTG_WD = [0.05]*6 + [0.1,0.3,0.9,0.9,0.9,0.9,0.8,0.9,0.9,0.9,0.9,0.5,0.3,0.3,0.2,0.2,0.1,0.05]
OFFICE_LTG_SAT = [0.05]*6 + [0.1,0.1,0.3,0.3,0.3,0.3,0.15,0.15,0.15,0.15,0.15,0.05] + [0.05]*6
OFFICE_LTG_SUN = [0.05]*24
OFFICE_PLG_WD = [0.4]*7 + [0.6,0.9,0.9,0.9,0.9,0.8,0.9,0.9,0.9,0.9,0.6,0.5,0.5,0.45,0.45,0.4,0.4]
OFFICE_PLG_SAT = [0.4]*8 + [0.5]*6 + [0.4]*10
OFFICE_PLG_SUN = [0.35]*24

# Restaurant open 11:00-23:00 every day, prep from 9:00
REST_OCC = [0]*11 + [0.3,0.7,0.6,0.2,0.2,0.3,0.6,0.8,0.8,0.6,0.4,0.2,0.05]
REST_LTG = [0.1]*9 + [0.5,0.5] + [0.95]*12 + [0.3]
KITCHEN_GAS = [0.0]*9 + [0.2,0.3,0.6,0.8,0.7,0.4,0.3,0.4,0.7,0.8,0.8,0.6,0.4,0.2,0.0]
KITCHEN_ELEC = [0.4]*9 + [0.6,0.7,0.9,0.9,0.9,0.7,0.7,0.8,0.9,0.9,0.9,0.8,0.7,0.6,0.4]

# Retail open 10:00-20:00 Mon-Sat, 11:00-19:00 Sun
RET_OCC_WD = [0]*10 + [0.4,0.6,0.7,0.7,0.6,0.6,0.7,0.7,0.5,0.3] + [0]*4
RET_OCC_SUN = [0]*11 + [0.3,0.5,0.5,0.5,0.5,0.4,0.3] + [0]*6
RET_LTG_WD = [0.05]*9 + [0.5] + [0.95]*10 + [0.3] + [0.05]*3
RET_LTG_SUN = [0.05]*10 + [0.5] + [0.95]*8 + [0.3] + [0.05]*4

# Thermostats (F). Steam heat: often poorly controlled -> no setback in baseline.
HTG_ALL = [F_to_C(72)] * 24
OFFICE_CLG_WD = [F_to_C(85)]*7 + [F_to_C(75)]*12 + [F_to_C(85)]*5
OFFICE_CLG_SAT = [F_to_C(85)]*8 + [F_to_C(75)]*6 + [F_to_C(85)]*10
OFFICE_CLG_SUN = [F_to_C(85)]*24
REST_CLG = [F_to_C(85)]*9 + [F_to_C(74)]*15


# ---------------------------------------------------------------- space types
def space_type(model, name, *, sqft_per_person, lpd, epd, activity_w,
               occ, ltg, plug, oa_per_person_cfm, oa_per_ft2_cfm, infil_cfm_per_ft2_ext,
               gas_w=None, gas_sched=None, gas_lost=0.0):
    st = M.SpaceType(model)
    st.setName(name)

    pdef = M.PeopleDefinition(model)
    pdef.setName(f"{name} people")
    pdef.setSpaceFloorAreaperPerson(sqft_per_person * FT2)
    people = M.People(pdef)
    people.setSpaceType(st)
    people.setNumberofPeopleSchedule(occ)
    people.setActivityLevelSchedule(const(model, f"{name} activity", activity_w))

    ldef = M.LightsDefinition(model)
    ldef.setName(f"{name} lights {lpd} W/ft2")
    ldef.setWattsperSpaceFloorArea(lpd * W_PER_FT2)
    lights = M.Lights(ldef)
    lights.setSpaceType(st)
    lights.setSchedule(ltg)

    edef = M.ElectricEquipmentDefinition(model)
    edef.setName(f"{name} plug {epd} W/ft2")
    edef.setWattsperSpaceFloorArea(epd * W_PER_FT2)
    equip = M.ElectricEquipment(edef)
    equip.setSpaceType(st)
    equip.setSchedule(plug)

    if gas_w:
        gdef = M.GasEquipmentDefinition(model)
        gdef.setName(f"{name} gas cooking {gas_w/1000:.0f} kW")
        gdef.setDesignLevel(gas_w)
        gdef.setFractionLost(gas_lost)
        gdef.setFractionRadiant(0.2)
        gdef.setFractionLatent(0.1)
        gas = M.GasEquipment(gdef)
        gas.setSpaceType(st)
        gas.setSchedule(gas_sched)

    oa = M.DesignSpecificationOutdoorAir(model)
    oa.setName(f"{name} OA")
    oa.setOutdoorAirFlowperPerson(oa_per_person_cfm * CFM)
    oa.setOutdoorAirFlowperFloorArea(oa_per_ft2_cfm * CFM / FT2)
    st.setDesignSpecificationOutdoorAir(oa)

    inf = M.SpaceInfiltrationDesignFlowRate(model)
    inf.setName(f"{name} infiltration {infil_cfm_per_ft2_ext} cfm/ft2 ext")
    inf.setFlowperExteriorSurfaceArea(infil_cfm_per_ft2_ext * CFM / FT2)
    inf.setSchedule(model.alwaysOnDiscreteSchedule())
    inf.setSpaceType(st)
    return st


def thermostat(model, name, clg):
    t = M.ThermostatSetpointDualSetpoint(model)
    t.setName(name)
    t.setHeatingSetpointTemperatureSchedule(
        ruleset(model, f"{name} heating", HTG_ALL, HTG_ALL, HTG_ALL))
    t.setCoolingSetpointTemperatureSchedule(clg)
    return t


def main():
    if not OSM.exists():
        sys.exit(f"Not found: {OSM}")
    shutil.copy(OSM, BACKUP)
    model = load = M.Model.load(openstudio.path(str(OSM)))
    if not model.is_initialized():
        sys.exit("Could not open model")
    model = model.get()

    INFIL = 0.40   # cfm per ft2 of exterior surface: leaky 1912 masonry + old windows

    office = space_type(
        model, "Office (pre-war loft)", sqft_per_person=200, lpd=1.1, epd=0.75, activity_w=120,
        occ=ruleset(model, "Office occupancy", OFFICE_OCC_WD, OFFICE_OCC_SAT, OFF),
        ltg=ruleset(model, "Office lighting", OFFICE_LTG_WD, OFFICE_LTG_SAT, OFFICE_LTG_SUN),
        plug=ruleset(model, "Office plug", OFFICE_PLG_WD, OFFICE_PLG_SAT, OFFICE_PLG_SUN),
        oa_per_person_cfm=5, oa_per_ft2_cfm=0.06, infil_cfm_per_ft2_ext=INFIL)

    rest_occ = ruleset(model, "Restaurant occupancy", REST_OCC, REST_OCC, REST_OCC)
    rest_ltg = ruleset(model, "Restaurant lighting", REST_LTG, REST_LTG, REST_LTG)

    dining = space_type(
        model, "Restaurant dining", sqft_per_person=20, lpd=1.3, epd=0.6, activity_w=130,
        occ=rest_occ, ltg=rest_ltg, plug=rest_ltg,
        oa_per_person_cfm=7.5, oa_per_ft2_cfm=0.18, infil_cfm_per_ft2_ext=INFIL)

    kitchen = space_type(
        model, "Restaurant kitchen", sqft_per_person=200, lpd=1.2, epd=3.0, activity_w=160,
        occ=rest_occ, ltg=rest_ltg,
        plug=ruleset(model, "Kitchen electric", KITCHEN_ELEC, KITCHEN_ELEC, KITCHEN_ELEC),
        oa_per_person_cfm=7.5, oa_per_ft2_cfm=0.12, infil_cfm_per_ft2_ext=INFIL,
        gas_w=88000,   # ~300 kBtu/h of ranges, fryers, ovens (calibration knob)
        gas_sched=ruleset(model, "Kitchen gas", KITCHEN_GAS, KITCHEN_GAS, KITCHEN_GAS),
        gas_lost=0.6)  # most cooking heat goes up the hood

    retail = space_type(
        model, "Retail storefront", sqft_per_person=60, lpd=1.5, epd=0.4, activity_w=130,
        occ=ruleset(model, "Retail occupancy", RET_OCC_WD, RET_OCC_WD, RET_OCC_SUN),
        ltg=ruleset(model, "Retail lighting", RET_LTG_WD, RET_LTG_WD, RET_LTG_SUN),
        plug=ruleset(model, "Retail plug", RET_LTG_WD, RET_LTG_WD, RET_LTG_SUN),
        oa_per_person_cfm=7.5, oa_per_ft2_cfm=0.12, infil_cfm_per_ft2_ext=INFIL)

    model.getBuilding().setSpaceType(office)

    t_office = thermostat(model, "Office thermostat",
                          ruleset(model, "Office cooling", OFFICE_CLG_WD, OFFICE_CLG_SAT, OFFICE_CLG_SUN))
    t_rest = thermostat(model, "Restaurant/retail thermostat",
                        ruleset(model, "Restaurant cooling", REST_CLG, REST_CLG, REST_CLG))

    ground = {"L01_Front": retail, "L01_Core": dining, "L01_Rear": kitchen}
    areas = {}
    for sp in model.getSpaces():
        st = ground.get(sp.nameString(), office)
        sp.setSpaceType(st)
        tz = sp.thermalZone().get()
        tz.setThermostatSetpointDualSetpoint(t_rest if sp.nameString() in ground else t_office)
        areas[st.nameString()] = areas.get(st.nameString(), 0) + sp.floorArea() / FT2

    model.save(openstudio.path(str(OSM)), True)

    print("Space type areas:")
    for k, v in areas.items():
        print(f"  {k:28s} {v:8,.0f} sq ft")
    print(f"Thermostats assigned to {len(model.getThermalZones())} zones")
    print(f"Saved {OSM}\nBackup at {BACKUP}")


if __name__ == "__main__":
    main()