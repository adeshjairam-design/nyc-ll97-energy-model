"""
02_geometry_setup.py  -  EN-01, 151 W 30th St
Run AFTER drawing/merging the FloorspaceJS geometry, with OpenStudio CLOSED.

What it does to model/baseline.osm:
  1. Building north axis = 29 deg (Manhattan grid)
  2. Renames spaces + thermal zones: L01_Front, L01_Core, L01_Rear ... L12_Rear
  3. Intersects and matches surfaces (floors/ceilings and zone-to-zone walls)
  4. Party walls (x = 0 and x = 75 ft) -> Adiabatic
  5. Windows by window-to-wall ratio (front = 30th St, rear)
  6. Saves a backup first: model/baseline_before_02.osm

Usage (from the project folder):
  py analysis\\02_geometry_setup.py
"""
import shutil
import sys
from pathlib import Path

import openstudio

FT = 0.3048
ROOT = Path(__file__).resolve().parent.parent
OSM = ROOT / "model" / "baseline.osm"
BACKUP = ROOT / "model" / "baseline_before_02.osm"

NORTH_AXIS_DEG = 29.0
WIDTH = 75 * FT        # x: along W 30th St
DEPTH = 95 * FT        # y: front (y=0) to rear
PERIM = 15 * FT        # perimeter zone depth

# Window-to-wall ratio and sill height (m) by floor number
def front_wwr(floor):
    if floor == 1:
        return 0.65, 0.30      # storefront
    if floor in (2, 3):
        return 0.575, 0.60     # big tripartite windows
    return 0.375, 0.76         # punched windows, 30 in sill
REAR_WWR, REAR_SILL = 0.175, 0.76

TOL = 0.05  # m


def load(path):
    m = openstudio.model.Model.load(openstudio.path(str(path)))
    if not m.is_initialized():
        sys.exit(f"Could not open {path}")
    return m.get()


def abs_vertices(surface):
    t = surface.space().get().transformation()
    return [t * v for v in surface.vertices()]


def main():
    if not OSM.exists():
        sys.exit(f"Not found: {OSM}")
    shutil.copy(OSM, BACKUP)
    model = load(OSM)

    # 1. North axis
    model.getBuilding().setNorthAxis(NORTH_AXIS_DEG)

    # 2. Rename spaces by floor (from height) and band (from y)
    spaces = list(model.getSpaces())
    if not spaces:
        sys.exit("No spaces in model. Did you click 'Merge with Current OSM' and save?")

    info = []
    for sp in spaces:
        pts = [p for s in sp.surfaces() for p in abs_vertices(s)]
        zmin = min(p.z() for p in pts)
        ymid = (min(p.y() for p in pts) + max(p.y() for p in pts)) / 2
        info.append((sp, zmin, ymid))

    levels = sorted({round(z, 2) for _, z, _ in info})
    if len(levels) != 12:
        print(f"WARNING: found {len(levels)} floor levels, expected 12")

    for sp, zmin, ymid in info:
        floor = levels.index(round(zmin, 2)) + 1
        band = "Front" if ymid < PERIM else ("Rear" if ymid > DEPTH - PERIM else "Core")
        name = f"L{floor:02d}_{band}"
        sp.setName(name)
        if sp.thermalZone().is_initialized():
            tz = sp.thermalZone().get()
        else:
            tz = openstudio.model.ThermalZone(model)
            sp.setThermalZone(tz)
        tz.setName(f"TZ_{name}")
        if sp.buildingStory().is_initialized():
            sp.buildingStory().get().setName(f"Story L{floor:02d}")

    # 3. Intersect and match
    sv = openstudio.model.SpaceVector()
    for sp in spaces:
        sv.append(sp)
    openstudio.model.intersectSurfaces(sv)
    openstudio.model.matchSurfaces(sv)

    # 4 and 5. Boundary conditions and windows
    counts = {"adiabatic": 0, "ground": 0, "front_windows": 0, "rear_windows": 0}
    for sp in model.getSpaces():
        floor = int(sp.nameString()[1:3])
        for s in sp.surfaces():
            if s.outsideBoundaryCondition() not in ("Outdoors", "Ground"):
                continue
            pts = abs_vertices(s)
            xs = [p.x() for p in pts]
            ys = [p.y() for p in pts]
            stype = s.surfaceType()

            if stype == "Floor" and floor == 1:
                s.setOutsideBoundaryCondition("Ground")
                counts["ground"] += 1
                continue

            if stype != "Wall":
                continue

            on_side = (max(xs) < TOL) or (min(xs) > WIDTH - TOL)
            on_front = max(ys) < TOL
            on_rear = min(ys) > DEPTH - TOL

            if on_side:
                for sub in s.subSurfaces():
                    sub.remove()
                s.setOutsideBoundaryCondition("Adiabatic")
                counts["adiabatic"] += 1
            elif on_front:
                wwr, sill = front_wwr(floor)
                if s.setWindowToWallRatio(wwr, sill, True).is_initialized():
                    counts["front_windows"] += 1
            elif on_rear:
                if s.setWindowToWallRatio(REAR_WWR, REAR_SILL, True).is_initialized():
                    counts["rear_windows"] += 1

    model.save(openstudio.path(str(OSM)), True)

    # Summary
    area_ft2 = sum(sp.floorArea() for sp in model.getSpaces()) / FT**2
    print(f"Spaces: {len(model.getSpaces())}  Thermal zones: {len(model.getThermalZones())}")
    print(f"Floor levels: {len(levels)}  Total floor area: {area_ft2:,.0f} sq ft")
    print(f"North axis: {model.getBuilding().northAxis()} deg")
    for k, v in counts.items():
        print(f"{k}: {v}")
    print(f"Saved {OSM}\nBackup at {BACKUP}")


if __name__ == "__main__":
    main()