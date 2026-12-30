\# Decision Log: EN-01 NYC LL97 Energy Model



Each entry: date, decision, reason, source.



\## 2026-12-30: Software and weather

\- OpenStudio Application 1.11.1 (OpenStudio SDK 3.11.0, EnergyPlus 25.2.0).

\- Weather: New York LaGuardia TMYx (725030). Closest TMY station to Midtown.

\- Design days: Ann Htg 99.6% Condns DB, Ann Clg .4% Condns DB=>MWB.

\- Terrain: City (dense Manhattan block).



\## 2026-12-30: Benchmarking data

\- LL84 annual dataset 5zyy-y8am, monthly dataset fvp3-gcb2 (SODA API).

\- report\_year = data year; calibrating to 2025 monthly data.

\- LL97 coefficients in 01\_select\_building.py are placeholders. Verify against DOB rule before final results.



\## 2026-12-30: Building selection

\- 151 W 30th St, BBL 1-00806-0006, BIN 1015157, LL84 Property ID 2903068.

\- Chosen for: simple rectangular footprint, gas heating, \~131% over 2030 LL97 limit (placeholder coefficients), complete 2025 monthly data.

\- Built 1912, altered 1986. Class O6, 12 floors.



\## 2026-12-30: Geometry

\- Lot 75 x 98.75 ft (ZoLa). Footprint modeled as 75 x 95 ft rectangle (GFA / 12 = \~7,130 sq ft per floor).

\- GFA 85,517 sq ft (LL84 and ZoLa agree).

\- Roof height 152.78 ft (NYC Building Footprints). Floor-to-floor: 16 ft (ground), 14 ft (2-3), 12 ft (4-12).

\- Footprint record shape\_area (1,023 sq ft) conflicts with GFA; not used.

\- Mid-block: side walls are party walls, modeled adiabatic.

\- Exposed: front facade (W 30th St, faces \~209 deg SSW), roof, rear wall (partly shaded by building on 31st St).

\- North axis: 29 deg (Manhattan grid).



\## 2026-12-30: Uses and systems

\- Ground floor: retail + restaurant (gas cooking). Modeled as separate zone.

\- Floors 2-12: office.

\- LL84 reports 100% Office (85,517 sq ft), so the LL97 limit is office-only. Report note: restaurant area is benchmarked as office.

\- WWR: \~55-60% (floors 2-3), \~35-40% (floors 4-12), storefront at grade, \~15-20% rear.

\- Heating (assumed): gas steam boiler + radiators.

\- Cooling (assumed): tenant split DX units (condensing units visible on roof).

\- Roof: two wood water tanks, elevator bulkhead, skylight.


## 2026-12-30: Constructions (assumed, to calibrate)
- Exterior wall: 12" multi-wythe brick + plaster, uninsulated, U-0.276.
- Roof: built-up roofing, R-10 insulation (1986 reroof assumed), concrete deck, U-0.086.
- Windows: 1986 double clear, aluminum frame, U-0.70 / SHGC 0.55 / VT 0.60.
- Party walls: brick, adiabatic.
- Zone splits (front/core/rear): air boundaries, no physical wall.
- Ground floor: 6" slab on grade. Building may have a basement; revisit.

## 2026-12-30: Space types and loads (assumed, to calibrate)
- Office (floors 2-12): 200 ft2/person, LPD 1.1 W/ft2, EPD 0.75 W/ft2.
- Ground floor: retail (L01_Front), restaurant dining (L01_Core), restaurant kitchen (L01_Rear).
- Kitchen gas cooking: 88 kW (~300 kBtu/h), 60% lost to hood. ~790 MMBtu/yr estimated.
- Infiltration: 0.40 cfm/ft2 of exterior surface, always on (leaky 1912 masonry + old windows).
- Heating setpoint: 72 F constant (steam, no setback).
- Cooling setpoint: 75 F occupied / 85 F unoccupied (office); 74 F during restaurant hours.

## 2026-12-30: Calibration v3
- Base load heat 50% lost (basement / machine room / rooftop rejection); heating 72 F constant; boiler 0.62.
- Elec: NMBE -3.9%, CV(RMSE) 6.2% -> passes ASHRAE G14.
- Gas: NMBE +10.2%, CV(RMSE) 42.3%. Jan-Oct track well; Nov-Dec low.
- Dec 2025 was ~5 F below normal (coldest Dec since 2010); model uses TMYx. Next: rerun with actual 2025 (AMY) weather before changing building inputs.

## 2026-12-30: Calibration v4 (AMY) -> v5
- ISD-Lite ended Aug 2025; built AMY 2025 from NOAA GHCNh USW00014732 (temp, dew point, RH, pressure, wind) on TMYx solar. Dec 2025 mean 34.6 F vs 37.1 F TMYx.
- v4_amy: elec NMBE -3.8% / CV 5.7% (pass); gas NMBE +11.9% / CV 36.6%.
- Gas pattern: Jan model +19% (too steep), Mar/Nov/Dec model -26 to -39% (boiler off too early).
- v5: infiltration 0.40 -> 0.30 cfm/ft2; warm-weather shutdown 55 -> 62 F (NYC heat law 62 F night minimum); office DHW 1.0 gpm.
