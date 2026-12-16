# [SAMPLE] Municipal Civic Grievance & Field Operations Standard Operating Procedure (SOP)

> **Notice:** This is a `[SAMPLE]` policy document created solely for development, testing, and retrieval evaluation in CivicFlow AI. It does not represent an official municipal regulation.

## 1. Jurisdiction and General Governance Rules

### 1.1 Municipal Boundary Scope
The CivicFlow Municipal Corporation exercises maintenance jurisdiction over public roads, stormwater drains, municipal streetlights, public solid-waste collection routes, and municipal water distribution mains located strictly within the notified municipal ward boundaries.

Complaints originating outside the notified municipal boundary, or within private gated communities, cantonment boards, railway property, or National Highway Authority of India (NHAI) corridors, must be flagged as **out of jurisdiction** during verification and routed to the appropriate external authority rather than assigned to a municipal field crew.

### 1.2 Jurisdiction Transfer Matrix

| Asset / Road Classification | Controlling Authority | Municipal Action |
| :--- | :--- | :--- |
| Ward internal streets and footpaths | Municipal Roads Division | Direct field work order |
| Arterial city roads (< 30 m right-of-way) | Municipal Roads Division | Direct field work order |
| State Highways passing through wards | State Public Works Department (PWD) | Log advisory and refer to State PWD |
| National Highways and expressways | National Highways Authority (NHAI) | Reject as out-of-jurisdiction with NHAI helpline |
| Private gated layout internal utilities | Resident Welfare Association (RWA) | Reject as private property unless trunk main affected |

### 1.3 Priority Tiers and SLA Matrix
Every verified municipal complaint is assigned one of four priority tiers based on public safety risk, population impact, and proximity to critical facilities such as hospitals, schools, and transit hubs.

| Priority Tier | Response / Containment SLA | Final Resolution SLA | Escalation Trigger |
| :--- | :--- | :--- | :--- |
| `critical` | 2 hours | 12 hours | Automatic alert to Department Head at 6 hours |
| `high` | 6 hours | 48 hours | Supervisor review at 24 hours |
| `medium` | 24 hours | 5 business days | Supervisor review at 72 hours |
| `low` | 48 hours | 10 business days | Monthly backlog audit |

---

## 2. Roads and Pothole Repair SOP

### 2.1 Severity Classification for Potholes
Field engineers and AI triage classify road surface defects into three operational bands:
- **Critical Road Hazard (`critical`):** Potholes deeper than 15 cm, collapsed trench excavations, missing manhole covers on carriageways, or road cave-ins near school zones, bus stops, or hospital entrances. Requires immediate reflective safety cones and high-visibility barricading within 2 hours.
- **Major Carriageway Defect (`high`):** Potholes between 5 cm and 15 cm deep, or clusters of more than three potholes within a 10-meter stretch on arterial or collector roads.
- **Minor Surface Wear (`medium`):** Shallow surface raveling under 5 cm deep on low-traffic residential lanes without waterlogging.

### 2.2 Repair Materials and Weather Rules
During active monsoon rainfall or standing water conditions, hot-mix asphalt patching is prohibited because moisture prevents bitumen adhesion. Crews must deploy **cold-mix asphalt** or interlocking concrete paver blocks for temporary stabilization within 24 hours, followed by permanent hot-mix resurfacing within 7 days after dry weather resumes.

### 2.3 Evidence Requirements for Closure
A pothole work order may only move to `RESOLVED` when the field officer uploads at least two geotagged completion photographs showing:
1. Cleared debris and compacted patch flush with the surrounding road grade.
2. Removal of temporary traffic barricades and restoration of safe lane passage.

---

## 3. Stormwater Drainage and Sewer Overflow SOP

### 3.1 Blocked Drains and Waterlogging
Stormwater drain blockages causing carriageway flooding above 15 cm depth, or blocking access to residential entrances and clinics, are classified as `high` priority (or `critical` during red/orange rainfall alerts). Desilting crews must deploy suction-cum-jetting machines to clear silt, plastic waste, and leaf litter from catch-basins and roadside culverts.

### 3.2 Open Drain Covers and Structural Collapse
Missing or broken reinforced concrete (RCC) drain slabs on pedestrian walkways pose a severe fall hazard (`critical`). Temporary steel warning plates must be placed within 2 hours, and a replacement precast RCC slab installed within 24 hours.

### 3.3 Sewage Backflow and Septic Contamination
Raw sewage overflow onto public streets or mixing with drinking-water trenches requires simultaneous dispatch of the Drainage Division and Water Quality Testing Unit within 4 hours. Disinfection using bleaching powder or lime must follow immediately after line clearing.

### 3.4 Pre-Monsoon Desilting Schedule
All primary and secondary stormwater channels must complete annual pre-monsoon desilting by May 31 each year. Excavated silt must be hauled to designated municipal disposal sites within 24 hours of extraction and must never be left stacked beside the drain edge where rain can wash it back inside.

---

## 4. Solid Waste and Garbage Management SOP

### 4.1 Door-to-Door Collection and Overflowing Bins
Missed door-to-door garbage collection reported by three or more households on a route, or overflowing community compactor bins, must be cleared within 12 hours (`medium` or `high` if near food markets or hospitals). Secondary collection vehicles must clear designated blackspot dumpsites daily before 09:00 local time.

### 4.2 Illegal Dumping and Construction Debris
Unauthorized dumping of construction and demolition (C&D) waste on footpaths, vacant municipal plots, or drainage channels carries a municipal sanitation penalty. Field inspectors must document license plates or offender details if witnessed, issue a 48-hour removal notice, or arrange municipal tipper clearance billed to the violator.

### 4.3 Hazardous, Biomedical, and Dead Animal Waste
Biomedical waste (syringes, clinic dressings), chemical drums, and dead animal carcasses must **never** be mixed with regular municipal dry/wet waste compactors.
- Dead animal carcasses on public roads must be removed within 4 hours (`high`) by the Veterinary Sanitation Squad using sealed transport.
- Suspected biomedical or chemical dumping must be cordoned off and escalated immediately (`critical`) to the Environmental Health Officer and State Pollution Control Board liaison.

---

## 5. Streetlights and Public Electrical Safety SOP

### 5.1 Single-Lamp Outages vs. Corridor Blackouts
- **Isolated Pole Failure (`low` / `medium`):** A single non-functioning LED luminaire in a residential lane has a 5-business-day repair SLA (`medium` if near a dark intersection or pedestrian crossing).
- **Corridor or Feeder Pillar Outage (`high`):** Three or more consecutive streetlights out along a main road, or a tripped feeder pillar affecting an entire street block, must be restored within 24 hours.

### 5.2 Exposed Live Wires, Leaning Poles, and Sparking Junctions
Any complaint describing exposed live cables, hanging wires, sparking feeder boxes, fallen poles, or electric shock risk is an automatic `critical` emergency.
1. Field teams must isolate the feeder circuit within 1 hour and barricade a 5-meter safety perimeter within 2 hours.
2. Citizens must be instructed via the complaint update never to touch wet poles or dangling conductors.
3. Permanent restoration requires insulation resistance testing signed off by a licensed Grade-A municipal electrical technician.

---

## 6. Water Supply Leakage and Contamination SOP

### 6.1 Burst Mains and High-Volume Leaks
A pressurized trunk main burst or hydrant rupture causing road undermining, property flooding, or significant potable water loss is `critical`. The Water Supply Division must dispatch valve-turners to isolate the affected sector within 2 hours and complete pipe clamp or section replacement within 12 hours.

### 6.2 Service Line Dripping and Low Pressure
Minor ferrule leaks, dripping domestic connection joints, or localized low-pressure complaints without contamination are `medium` priority with a 5-business-day SLA. Crews must inspect adjacent valve chambers for unauthorized booster pumps or partial closures.

### 6.3 Water Contamination and Turbidity Complaints
Reports of foul odor, sewage taste, discoloration, or worm/sediment contamination in tap water are elevated to `high` or `critical` when multiple households on a distribution line are affected.
- The affected distribution sub-zone must be flushed and residual chlorine tested (target 0.2 to 0.5 mg/L at tail-end taps).
- Potable water tankers must be deployed within 6 hours if supply must be suspended for more than 12 hours for pipeline disinfection.

---

## 7. Citizen Verification, Reopen, and Duplicate Handling Rules

### 7.1 Duplicate Incident Consolidation
When multiple citizens report the same physical defect (for example, the same burst pipe or dark street corridor within 50 meters and 48 hours), the secondary complaints may be linked as duplicates to the primary active work order only after human officer review confirms they refer to the identical root asset.

### 7.2 Insufficient Information Requests
If a complaint lacks a verifiable landmark, ward location, or clear description (for example, blurry dark photo with no text), the department officer sends a structured `NEEDS_INFO` request specifying the missing details. Citizens have 7 calendar days to reply before the ticket is closed for lack of actionable location data.

### 7.3 Reopen Policy After Resolution
A citizen may request reopening of a `RESOLVED` complaint within 14 days if the defect recurs or the repair failed. Reopen requests must be reviewed by a department supervisor; if the original completion evidence confirms a different asset was repaired or the patch failed within 14 days, a fresh work order is issued under expedited `high` SLA.
