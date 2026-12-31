# NYC Local Law 97 Energy Model: 151 West 30th Street



A calibrated EnergyPlus model of a 1912, 12-story pre-war loft office building in Manhattan, used to estimate the building's Local Law 97 (LL97) carbon penalties and test retrofit paths to compliance.



\*\*Result:\*\* the building is already over its 2024–2029 emissions limit (≈ $71k/yr penalty) and would be 128% over the 2030 limit (≈ $79k/yr). An all-electric package (cut the unexplained 24/7 base load by 60%, LED lighting, windows and air sealing, cold-climate heat pumps, electric hot water) brings it under \*\*both\*\* limits.



!\[LL97 emissions by scenario](figures/ll97\_scenarios.png)



\## Building



| | |

|---|---|

| Address | 151 W 30th St, New York, NY (BBL 1-00806-0006, BIN 1015157) |

| Built / altered | 1912 / 1986 |

| Size | 12 stories, 75 × 95 ft footprint, 85,517 sq ft (LL84) |

| Use | Offices (floors 2–12), restaurant + retail (ground floor) |

| Systems (as surveyed) | Gas steam boiler with radiators; tenant split DX cooling |

| 2025 energy (LL84) | 2,604,882 kWh electricity, 2,506 MMBtu gas, site EUI 134.8 kBtu/ft² |



Chosen from 482 NYC offices in the LL84 benchmarking data for simple geometry, gas heating, a large LL97 gap and complete 2025 monthly data (`analysis/01\_select\_building.py`).



\## Method



1\. \*\*Building selection\*\*: NYC Open Data LL84 annual + monthly datasets.

2\. \*\*Survey\*\*: ZoLa (lot, floors, area), NYC Building Footprints (roof height 152.8 ft), Street View (window-to-wall ratio, ground-floor uses), aerial view (rooftop equipment).

3\. \*\*Geometry\*\*: FloorspaceJS in OpenStudio, then scripted: 36 zones (front / core / rear perimeter zoning × 12 floors), adiabatic party walls, windows by measured window-to-wall ratio, 29° Manhattan grid rotation.

4\. \*\*Inputs\*\*: constructions, loads, schedules and HVAC all built by script (`analysis/02`–`05`), every assumption logged in `report/decision\_log.md`.

5\. \*\*Weather\*\*: actual 2025 weather (AMY) for LaGuardia built from NOAA GHCNh hourly data (NOAA's older ISD archive stopped updating in August 2025).

6\. \*\*Calibration\*\*: six rounds against 2025 monthly bills, scored with ASHRAE Guideline 14.

7\. \*\*LL97 analysis\*\*: automated scenario runner (`analysis/11\_ll97\_scenarios.py`) using DOB's adopted coefficients and limits.



\## Calibration (ASHRAE Guideline 14, monthly)



!\[Calibration](figures/calibration\_v6.png)



| | NMBE | CV(RMSE) | Target | Result |

|---|---|---|---|---|

| Electricity | −3.8% | 5.7% | ±5% / ≤15% | \*\*Pass\*\* |

| Natural gas | −0.04% | 35.1% | ±5% / ≤15% | NMBE pass; CV fails (see limitations) |



Calibration findings:

\- \*\*A \~198 kW, 24/7 electric base load\*\* (2.5 W/ft²) explains most of the building's electricity. It is flat all year with no winter peak, so it is not electric heating. Source unknown (servers, tenant process loads, legacy equipment); flagged for site investigation.

\- \*\*The restaurant's cooking gas is not on this account\*\*: summer gas is only \~10,000 kBtu/month.

\- \*\*Infiltration is the most sensitive input\*\*: 0.40 → 0.30 cfm/ft² cut annual gas 34%.

\- \*\*Steam system seasonal efficiency ≈ 0.57\*\*, including distribution losses.



\## LL97 results



Limits for 85,517 sq ft office: \*\*648 tCO₂e (2024–29)\*\* and \*\*230 tCO₂e (2030–34)\*\*. Penalty $268/t.



| Scenario | Site EUI | 2024–29 tCO₂e | Penalty | 2030–34 tCO₂e | Penalty |

|---|---|---|---|---|---|

| Baseline (calibrated) | 136.9 | 912 | $70,800 | 524 | $78,800 |

| Base load −50% | 106.1 | 669 | $5,600 | 419 | $50,600 |

| Base load −75% | 91.4 | 552 | $0 | 369 | $37,300 |

| LED lighting | 132.3 | 876 | $61,100 | 509 | $74,600 |

| New windows | 133.4 | 897 | $66,600 | 508 | $74,600 |

| Air sealing | 124.8 | 858 | $56,200 | 469 | $64,000 |

| Heat pumps only | 111.8 | 807 | $42,600 | 407 | $47,500 |

| Package (base −50%, LED, envelope) | 84.4 | 555 | $0 | 325 | $25,500 |

| Package + heat pumps | 67.4 | 485 | $0 | 246 | $4,200 |

| \*\*All-electric\*\* | \*\*60.1\*\* | \*\*435\*\* | \*\*$0\*\* | \*\*218\*\* | \*\*$0\*\* |



Key takeaways:

1\. \*\*Before 2030, the base load decides compliance.\*\*

