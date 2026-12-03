# Field Production: guide and demo script

This guide covers the **Production** area of Upande Coffee Production: how one coffee season runs on the estate, from the rain that sets the flowers to the cherry on the weighbridge. It explains where every figure comes from and ends with a click-by-click demo.

Production is built as a **template**: the full flow, end to end, on demo data, so the estate can see how the area would work once it is used day to day.

## 1. The idea in one paragraph

Each block is described once: its variety, area, trees, gaps and where it sits in the pruning cycle. From that, the variety's yield curve gives what the block should carry. A budget fixes the season's target. Rain wakes the trees, and each flowering sets a ripening window about eight months later. Partway through, a **berry count** measures the crop on the block itself and replaces the curve's guess. Close to harvest, weekly **ripeness walks** say when to send pickers. **Picking rounds** go through each block every two weeks, and the weighbridge gives the kilograms. **Crop losses** record what disease, pests, weather and theft took.

The dashboard puts these figures side by side: expected, budget, berry count, picked and still to come.

```
Variety ─▶ Block census ─▶ Expected kg ─▶ Budget
                                            │
Rain (≥ 20 mm) ─▶ Flowering ─▶ Ripening window (≈ 32 weeks)
                                            │
                Berry count ─▶ the block's own kg/tree (replaces the curve)
                                            │
       Ripeness walks ─▶ Pick Now ─▶ Picking rounds ─▶ kg (weighbridge)
                                            │
                     Weekly forecast ─▶ pickers needed; Crop losses ─▶ kg & KES lost
```

## 2. Where it lives

| What | Where |
|---|---|
| Desk tile **Coffee Production** | Opens the Coffee Production page. The **Production** card shows picked, still to come and blocks ready to pick, and links to the area |
| Workspace **Field Production** (`/app/field-production`) | Live strip (picked against budget, still to come, ready to pick, rounds in progress), alert pills (ripeness walk overdue, blocks overdue, season), and tiles grouped as *Every week*, *Dashboards*, *Season estimate*, *Blocks & budget* and *Setup* |
| Dashboard `/coffee-field` | Eight tabs, described in section 4 |
| Production planner `/coffee-production` | The Upande Coffee forecast grid. This app serves its own copy of the page (`www/coffee-production.html`), which replaces upande_coffee's. Its data still comes from upande_coffee's `productiongrid` API. The workspace links to it under *Production planner* |

The records all belong to **upande_coffee**; this app adds no doctypes for production. It only reads them (`coffee_field/field.py`) and lays them out in the order a season runs. Anything typed into these records shows up in the Upande Coffee planner too, and the other way round.

## 3. The records, in season order

### 3.1 Coffee Variety Protocol — the yield curve

| You type | Worked out |
|---|---|
| Trees per ha, spacing, plateau kg cherry per tree, disease resistance, cup potential | **Measured plateau** from every berry count on blocks of this variety (each count ÷ the cycle-year share) |
| Yield stages by age, cycle stages by pruning year | |

The pruning-cycle curve gives the share of the full-bearing yield in each year after stumping. If a variety has no stages of its own, the defaults apply: YOUNG 0 %, 0-1 10 %, 1-2 45 %, 2-3 85 %, 3-4 100 %, 4-5 90 % and 5-6 70 %.

### 3.2 Coffee Block Profile — the census

| You type | Worked out |
|---|---|
| Block (a Warehouse), variety, cycle year, status, area, year planted, trees planted, gaps, last pruned | **Tree age**, **bearing trees** (planted − gaps) and **gap %** |
| | **Expected kg/tree** and **expected kg cherry**, using the best evidence available (the *yield basis*): (1) the block's own latest berry count, else (2) its own weighbridge receipts, else (3) the variety curve at its cycle year |

A stumped or abandoned block expects 0.

### 3.3 Coffee Budget — the season's target

One per season, with a target in kg per block. **Total** = the sum of the rows. It is set at the start of the season from the curve, and the dashboard measures the outlook against it.

### 3.4 Coffee Rainfall Log — rain

Date, block (gauge), mm and source. Any reading of **20 mm or more** is marked *triggers flowering*, with flowering expected 8 days later.

### 3.5 Coffee Flowering Event — flowering

| You type | Worked out |
|---|---|
| Block, date, intensity (Light / Moderate / Heavy), % of block | **Peak** = flowering + ripening weeks (setting, 32) |
| | **Window** = peak ± half the ripening spread (setting, 6 weeks) |

A block usually has a heavy main flush and a lighter second one. The *Rain & flowering* tab draws every window on one timeline.

### 3.6 Coffee Berry Sample and Coffee Cherry Weight Sample — the count

The walker counts sample trees: bearing primaries, secondaries per primary, nodes per branch and berries per node.

```
nodes/tree   = primaries × (1 + secondaries per primary) × nodes per branch
kg/tree      = nodes × berries per node × cherry weight (g) ÷ 1000 × (1 − drop %)
block kg     = kg/tree × bearing trees
```

The cherry weight is taken, in order of preference, from:
1. the weight typed on the sample;
2. the block's latest Cherry Weight Sample;
3. the estate default.

The drop % (berries that never reach the store) defaults to the setting.

Saving a count updates the variety's measured plateau and re-saves every block of that variety, so the whole estate re-scales from real counts.

### 3.7 Coffee Ripeness Observation — the weekly walk

The scout records the share of cherry that is unripe, ripe, overripe and dropped.

| Readiness | Rule |
|---|---|
| **Overdue** | overripe + dropped ≥ 15 %, or ripe ≥ 50 % with overripe + dropped ≥ 10 % |
| **Pick Now** | ripe ≥ 30 % |
| **Approaching** | ripe ≥ 12 % |
| **Not Ready** | otherwise |

**Quality risk** is worked out from overripe + dropped: **High** at 15 % or more, **Medium** at 6 % or more, **Low** below that.

### 3.8 Coffee Production Forecast and Coffee Forecast Override — the plan

There is one row per block per week, with the week snapped to a Monday:
- **Revised forecast kg** is typed.
- **Actual kg** is read from the weighbridge for that block and week.
- **Pickers needed** = forecast ÷ kg a picker brings in a day (setting).

Overrides record a manager's correction to the model, with a reason.

### 3.9 Coffee Picking Round — picking

Block, season, round number, status (Planned / In Progress / Completed / Skipped) and dates.

| Figure | Comes from |
|---|---|
| **Buckets** and **pickers** | Harvest Logs scanned in the block during the round |
| **Cherry kg** | Submitted Harvest Pickups (the weighbridge) |
| **Kg per picker-day** | cherry kg ÷ (pickers × days) |

Nobody types a total.

### 3.10 Coffee Crop Loss — losses

| You type | Worked out |
|---|---|
| Block, date, cause (CBD, leaf rust, antestia, berry borer, cherry drop, drought, hail, theft, other), severity, % of crop | **Kg lost** = the block's expected kg × % |
| | **Value lost** = kg × cherry price (setting) |

### 3.11 Coffee Production Settings

Ripening weeks, ripening spread, days between rounds, average cherry weight, expected drop %, cherry:parchment ratio, cherry price, picker rate, kg per debe and kg a picker brings in a day.

## 4. Reading the dashboard (`/coffee-field`)

Pick the season at the top left.

| Tab | What it shows |
|---|---|
| **Overview** | KPIs: budget, picked so far (with a bar against budget), still to come, **outlook** (picked + still to come; red under 95 % of budget), lost (kg and KES) and blocks ready to pick. The **How a season runs** strip has ten numbered steps, each with its live count, and each opens its records. Below it: cherry picked per week, outlook against budget per block, and **the crop four ways** (curve, budget, berry count, outlook, picked) |
| **Blocks** | One row per block: variety, cycle year, ha, bearing trees, gaps, expected (with its basis), budget, berry count, picked, to come, outlook vs budget, and the readiness from the latest walk |
| **Rain & flowering** | Rain per week; ripening windows on a timeline (pink = flowering, brown = main crop ripe, green = second flush ripe, red = today); the flowering list |
| **Ripeness** | Pick now / overdue / approaching / not ready counts; the latest walk per block with readiness and risk; ripe % per block; the ripe share through the season for one block |
| **Picking rounds** | Completed, in progress and due in the next 14 days, plus kg per picker-day; picked per block; picker output per block; all rounds, the open ones first |
| **Forecast** | Forecast and actual to date; still to come; pickers next week. Separate forecast, actual and pickers-needed charts per week, and the week table |
| **Crop losses** | Lost kg and value, lost by cause, and every event |
| **Varieties & setup** | Each variety's plateau, measured plateau and number of counts; the pruning-cycle curve; the season settings |

## 5. Demo data

```bash
bench --site webstore.localhost execute upande_coffee_production.dev.production_demo.run
```

The script runs on bench sites only. It builds one season, **Main Crop (demo)**, dated around today so the demo always sits mid-harvest:

- **Blocks:** 8 (BLOCK BLK 2–5 and AIRSTRIP BLK 1–4), 33 ha and about 40,000 bearing trees, across Batian, Ruiru 11, SL28, SL34 and K7. The cycle years run from YOUNG to 4-5.
- **Budget:** a season budget of about 137 t cherry, set from the curve.
- **Rain and flowering:** about 107 rain days. Two flowering rains give a heavy main flowering in March and a lighter second one about five weeks later, 16 flowering events in all.
- **Counts:** one berry count and one cherry-weight sample per block, about 15 weeks before the peak.
- **Ripeness:** weekly walks since late August. AIRSTRIP BLK 2 is looked after less well and is **Overdue**; the rest are **Pick Now**.
- **Picking and forecast:** rounds every 14 days, with two gangs working alternate weeks. Completed rounds are weighed, three are in progress, and the rest are planned into January. Weekly forecasts and actuals follow the same spread.
- **Losses:** five crop losses: CBD, hail, antestia, cherry drop and theft.

Every record carries `[demo]` in its notes. `production_demo.clear` removes those records and nothing else.

The one place the demo steps around the model is picked kilograms. On a real estate they come from the weighbridge (Harvest Pickup). The demo has no weighbridge tickets, so it writes the kilograms straight onto the rounds and forecasts.

## 6. A 10-minute demo

1. **Desk → Coffee Production.** "Four areas: the nursery and the field are live, crop nutrition and scouting come next." Point at the Production card: picked, still to come and the outlook against budget.
2. **Open production → the workspace.** Show the strip and the alert "1 block overdue: cherry going over". The tiles are grouped by how often people use them.
3. **Open dashboard → Overview.** Walk the ten steps of *How a season runs*: "every step is a record, and every number on this page comes from one of them." Then **the crop four ways**: the curve said about 125 t, we budgeted 137 t, the berry counts agree with the curve, and the outlook is about 114 t. "We will miss the budget by about a sixth, and here is why."
4. **Blocks.** AIRSTRIP BLK 2 is at about 65 % of budget and Overdue. Compare it with AIRSTRIP BLK 1 at about 90 %. Each block's expected figure says where it came from (*own berry count*).
5. **Rain & flowering.** "The March rain set the main crop; you can see its windows peaking in late October. The April rain set a second, smaller flush, still ripening now: that is the still to come."
6. **Ripeness.** The latest walk per block: AIRSTRIP BLK 2 has about 19 % overripe or dropped, so its risk is High. "The scout's percentages decide this, not anyone's opinion."
7. **Picking rounds.** Rounds open now, and those due in the next 14 days. "Pickers scan buckets; the weighbridge gives the kg; the round fills itself in."
8. **Forecast.** Forecast against actual per week: about 88 % of the forecast came in, and pickers needed next week.
9. **Crop losses.** Hail on AIRSTRIP BLK 3 was the biggest single loss, and the value comes from the cherry price.
10. **Close.** "Crop nutrition will plug into the same blocks, using the fertiliser caps already on each block profile. Scouting will feed the same loss and ripeness picture."

## 7. Before go-live

- Fill **Coffee Production Settings**, especially ripening weeks and spread, round interval, cherry price and kg per picker-day.
- Check each **Variety Protocol** curve. Add cycle stages where the estate's curve differs from the default.
- Make a **Block Profile** for every bearing block. Use the real census, gaps included.
- Create the **Coffee Season** and its **Coffee Budget**.
- Record rain at the gauge every day from the end of the dry season.
- Record flowerings as they happen.
- Run berry counts about 15 weeks before the expected peak.
- Run weekly ripeness walks from about 9 weeks before the peak.
- Make sure Harvest Logs and Harvest Pickups carry the right **block**, because rounds and forecasts read their actuals from them.
- Remove the demo data with `production_demo.clear`, on bench sites only.
