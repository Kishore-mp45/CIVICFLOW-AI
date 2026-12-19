# Live demo complaints

Everything here is written for the demo. The complaint texts are made up. The photos come from the public dataset below and were not taken at KCT.

**Photo credit (put on the slide):** Civic Issues Multimodal Dataset, Dalvi Ashish, CC BY-SA 4.0, kaggle.com/datasets/dalviashish/civic-issues-multimodal-dataset

## Before you start
- Use the **local database** and the demo accounts you already have: one Citizen, one Municipal Staff, one Department Officer for Roads and Potholes, one for Drainage.
- Run once: `uv run python scripts/add_demo_area.py` (already done on this computer). It adds the KCT area. A point outside it, for example Gandhipuram, is "outside" and goes to staff review with no department.
- The device location only works within about 2 to 3 km of the KCT campus. If the live location is farther away, use the backup pin.
- Backup pin (type it in or click the map at KCT): **latitude 11.0776, longitude 76.9860**.
- Rehearse each complaint once beforehand. Whether the system asks a question is the model's decision, so it cannot be promised.

## Live complaint 1: pothole with photo (normal flow)

| Field | Enter |
|---|---|
| Description | There is a deep pothole on the road in front of the main gate, near the bus stop. It is about 40 cm wide and has been there for around two weeks. Two-wheelers swerve to avoid it, and at night it is very hard to see. Please repair it before someone gets hurt. |
| Category suggestion | Pothole |
| Location | Live device location; backup pin above |
| File | `pothole_live.jpg` |

**Expected:** Processing, then the agents read the text and photo, find the KCT area and the Roads and Potholes department, and cite the pothole repair times (the Citizen's Charter says 10 days, the Complete Streets Policy says 2 days; both are shown). If a review opens, approve it as Staff. Then the Roads and Potholes officer starts the work, adds a note and completes it, and the citizen closes it and rates it.

## Live complaint 2: vague drainage report (shows the question step)

| Field | Enter |
|---|---|
| Description | Water is coming out near the canteen side and it smells bad. Please check. |
| Category suggestion | leave empty |
| Location | Live device location; backup pin above |
| File | none |

**Expected:** the system should ask what is leaking and how long it has been going on (status Needs info). Reply as the citizen:

> The drain next to the canteen block, opposite the library, is blocked and dirty water has been overflowing onto the footpath since yesterday morning. About 15 metres of the path is wet.

Then it continues to the Drainage department. **If it does not ask a question,** show the existing "Needs info" complaint already in the database, and say it is from earlier testing.

## Backups (use only if a live one fails)

| | Enter |
|---|---|
| Backup pothole | Description: *Several potholes have formed on the main road near the bus stop after the rain. Vehicles slow down suddenly and a two-wheeler skidded here yesterday.* File: `pothole_backup.jpg`. Pin as above. |
| Backup drainage (complete details, goes straight through) | *The drain outside the canteen block is blocked and dirty water has been overflowing onto the path since yesterday morning.* No file. Pin as above. |

## What the system fills in by itself
Reference number, category, priority and the department. The citizen never types these.

## Scenarios already in your database (no need to create them live)
15 fictional complaints cover these statuses: Under review (6), Assigned (2), In progress (1), Resolved (1), Closed (1), Needs info (1), Duplicate (1), Rejected (1), Withdrawn (1). Not covered by a dedicated example: Reopened.
