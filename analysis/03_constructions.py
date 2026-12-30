"""
03_constructions.py  -  EN-01, 151 W 30th St
Assigns baseline constructions for a 1912 masonry loft building (altered 1986).
Run with OpenStudio CLOSED, from the project folder:
    py analysis\\03_constructions.py

All values are ASSUMPTIONS to be tuned during calibration. Log them in the
decision log. Units: SI inside the code, IP shown in comments.
"""
import shutil
import sys
from pathlib import Path

import openstudio

ROOT = Path(__file__).resolve().parent.parent
OSM = ROOT / "model" / "baseline.osm"
BACKUP = ROOT / "model" / "baseline_before_03.osm"

M = openstudio.model


def load(path):
    m = M.Model.load(openstudio.path(str(path)))
    if not m.is_initialized():
        sys.exit(f"Could not open {path}")
    return m.get()


def mat(model, name, thick_m, k, rho, cp, rough="MediumRough"):
    m = M.StandardOpaqueMaterial(model, rough, thick_m, k, rho, cp)
    m.setName(name)
    return m


def cons(model, name, layers):
    c = M.Construction(model)
    c.setName(name)
    v = openstudio.model.MaterialVector()
    for layer in layers:
        v.append(layer)
    c.setLayers(v)
    return c


def u_ip(c):
    """Assembly U-value in Btu/h-ft2-F including standard air films."""
    r = sum(l.to_StandardOpaqueMaterial().get().thermalResistance() for l in c.layers())
    return 1 / ((r + 0.04 + 0.13) * 5.678)


def main():
    if not OSM.exists():
        sys.exit(f"Not found: {OSM}")
    shutil.copy(OSM, BACKUP)
    model = load(OSM)

    # ---- Materials -----------------------------------------------------
    brick   = mat(model, "Brick multi-wythe 12in", 0.305, 0.72, 1920, 840, "Rough")
    plaster = mat(model, "Gypsum plaster 3/4in", 0.019, 0.42, 1440, 840, "Smooth")
    concrete4 = mat(model, "Concrete slab 4in", 0.1016, 1.31, 2240, 836)
    concrete6 = mat(model, "Concrete slab 6in", 0.1524, 1.31, 2240, 836)
    wood_fl = mat(model, "Wood flooring 3/4in", 0.019, 0.15, 608, 1630, "MediumSmooth")
    roof_mem = mat(model, "Built-up roofing 3/8in", 0.0095, 0.16, 1120, 1460, "Rough")
    roof_ins = mat(model, "Roof insulation R-10", 0.0508, 0.029, 32, 1210)  # 1986 reroof assumption

    # ---- Constructions (outside layer first) ---------------------------
    ext_wall = cons(model, "EW 1912 brick uninsulated", [brick, plaster])
    party_wall = cons(model, "Party wall brick", [brick])
    roof = cons(model, "Roof BUR R-10 on concrete", [roof_mem, roof_ins, concrete4])
    int_floor = cons(model, "Interior floor concrete + wood", [concrete4, wood_fl])
    int_ceiling = cons(model, "Interior ceiling (reversed)", [wood_fl, concrete4])
    ground_floor = cons(model, "Slab on grade 6in", [concrete6])

    glazing = M.SimpleGlazing(model, 3.97, 0.55)   # U-0.70 IP, SHGC 0.55
    glazing.setVisibleTransmittance(0.60)
    glazing.setName("1986 double clear, aluminum frame")
    window = M.Construction(model)
    window.setName("Window 1986 double clear")
    wv = openstudio.model.MaterialVector()
    wv.append(glazing)
    window.setLayers(wv)

    air_wall = M.ConstructionAirBoundary(model)
    air_wall.setName("Air boundary (zone split, no physical wall)")

    # ---- Default construction set for the building ----------------------
    ext = M.DefaultSurfaceConstructions(model)
    ext.setWallConstruction(ext_wall)
    ext.setRoofCeilingConstruction(roof)
    ext.setFloorConstruction(ground_floor)

    gnd = M.DefaultSurfaceConstructions(model)
    gnd.setFloorConstruction(ground_floor)
    gnd.setWallConstruction(ext_wall)

    inte = M.DefaultSurfaceConstructions(model)
    inte.setFloorConstruction(int_floor)
    inte.setRoofCeilingConstruction(int_ceiling)
    inte.setWallConstruction(party_wall)

    sub = M.DefaultSubSurfaceConstructions(model)
    sub.setFixedWindowConstruction(window)
    sub.setOperableWindowConstruction(window)

    cset = M.DefaultConstructionSet(model)
    cset.setName("151 W 30th baseline (1912 masonry, 1986 windows)")
    cset.setDefaultExteriorSurfaceConstructions(ext)
    cset.setDefaultGroundContactSurfaceConstructions(gnd)
    cset.setDefaultInteriorSurfaceConstructions(inte)
    cset.setDefaultExteriorSubSurfaceConstructions(sub)
    model.getBuilding().setDefaultConstructionSet(cset)

    # ---- Direct assignments ---------------------------------------------
    n_air = n_party = n_win = 0
    for s in model.getSurfaces():
        bc = s.outsideBoundaryCondition()
        if bc == "Adiabatic":
            s.setConstruction(party_wall)
            n_party += 1
        elif bc == "Surface" and s.surfaceType() == "Wall":
            # walls between Front/Core/Rear on the same floor are imaginary
            s.setConstruction(air_wall)
            n_air += 1
    for ss in model.getSubSurfaces():
        ss.setConstruction(window)
        n_win += 1

    model.save(openstudio.path(str(OSM)), True)

    print("Assembly U-values (Btu/h-ft2-F, with air films):")
    for c in (ext_wall, roof, int_floor):
        print(f"  {c.nameString():35s} U = {u_ip(c):.3f}  (R-{1/u_ip(c):.1f})")
    print(f"  {window.nameString():35s} U = 0.70  SHGC 0.55")
    print(f"Party walls set: {n_party}   Air-boundary walls: {n_air}   Windows: {n_win}")
    print(f"Saved {OSM}\nBackup at {BACKUP}")


if __name__ == "__main__":
    main()