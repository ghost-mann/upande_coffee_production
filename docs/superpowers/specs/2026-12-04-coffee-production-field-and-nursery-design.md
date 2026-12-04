# Coffee Production — field setup, events, stages, berry estimate, nursery changes

Date: 2026-12-04 · App: `upande_coffee_production` (ghost-mann, public) · Live site: kaitet-group (Endebess coffee)

## Intent

The Coffee Production page has to match how the Endebess farm actually runs:

- The farm is organised in **sections**, and each section is a Cost Center.
- **Blocks** are known by their area, spacing and an annual tree census.
- Field work is planned as **key coffee events**.
- The crop is tracked by **development stage**.
- Yield is estimated with a **40-tree berry count** per hectare.

The current tabs (ripeness, forecast, picking, losses) come from a generic template and do not match this. They go.

The nursery needs three changes:
- sick-bed and quarantine merged into one place;
- consignments costed per kg per variety;
- lots spread over several beds and varieties.

## Goals

1. Nursery: one "Sick Bed / Quarantine" type; a consignment costed by variety lines; a lot with many beds × varieties.
2. Sections from Cost Centers, each with a block table. Expected trees come from spacing, missing trees from the census. Variety coverage shows as ha and %.
3. Census import from the farm's own workbook (`CENSUS 2026.xlsx`, sheet " 2026 Census").
4. Dashboard figures: Budget, Picked so far, Harvested, Still to come, Ready to pick, Rain.
5. Key Coffee Events: a planned-and-done schedule, with a type dropdown and a breakdown table.
6. Stages of development: % per stage, per block and section, over a date range. Projected from flowering, corrected by field checks.
7. Coffee Berry Estimate: 40 trees in 10 groups of 4, averaged, scaled to ha and block, and converted to kg.
8. Remove the Ripeness, Forecast, Picking and Losses tabs from the page.

## Non-goals

- Changing Teddy's doctypes in `upande_coffee`. His records stay; the old tabs just stop being shown.
- Weighbridge or Harvest Log entry. These are only read.
- CNP and Scouting. They stay "coming soon".

## Anti-goals (what would make this a failure)

- Figures that disagree with the farm's census sheet for the same block.
- Two block lists that drift apart. Blocks stay Teddy's Warehouses, and sections only point at them.
- Double-counting a sick plant because it moved between the two merged beds.

## Constraints

- Frappe 16.36 / ERPNext 16 on Frappe Cloud. Changes reach live only by deploy + migrate.
- The repo is public. Demo data stays generic (no real staff names).
- Never write a literal `{next}` or `{index}` in www HTML. Frappe rewrites them, and that took down /coffee-production on 12-03.
- `lines` and `portion` are MariaDB reserved words; don't use them as fieldnames.
- Commits are credited to ghost-mann only, with no Claude co-author line.

## Approaches considered

- **A. New doctypes in this app that point at Teddy's Warehouses and varieties (chosen).**
  - Teddy's model stays untouched.
  - Everything new lives where the nursery already lives.
  - Cost: a few more doctypes.
- **B. Custom fields on Teddy's Block Profile, Flowering Event and Berry Sample.**
  - Fewer doctypes.
  - But this app would reshape his data model, and his updates could clash with it. The user earlier chose not to touch his doctypes.
- **C. Copy his doctypes into this app.**
  - Full control, but two block lists to keep in step. Rejected.

## Decisions taken with the user

### 1. Dashboard figures

| Figure | Source |
|---|---|
| Budget | `Coffee Budget` (season), as today |
| Picked so far | Harvest Log buckets logged × that block's kg-per-bucket rate |
| Harvested | kg weighed for the block |
| Still to come | Budget − Harvested |
| Ready to pick | Picked − Harvested (picked, not yet weighed) |
| Rain | `Weather Reading` (upande_irrigation) where `farm` = the farm set in settings (Endebess) |

Picked and Harvested both come from one function, upande_coffee's `coffee_production/actuals.py`:
- weighed kg = Harvested;
- logged buckets × the block's rate (per-block rate, with the estate rate as fallback) = Picked.

So Ready to pick = unweighed buckets × rate, which is never negative. This replaces today's hand-typed `Coffee Picking Round.cherry_kg`.

### 2. Spacing and missing trees

- Spacing is **row × tree, in metres**: two numbers.
- Expected trees per ha = 10,000 ÷ (row × tree).
- Potential = ha × expected per ha.
- **Missing trees = Potential − Total live.**
- The breakdown underneath shows Dead (counted) and the spacing shortfall (Potential − Live − Dead, which can be negative).
- Missing trees are the **infilling demand**. The nursery shows it against lots whose intended use is Infilling.

### 3. Tree counts come from the uploaded census

Mature, Young, Infills and Dead are imported. Productive, Total live and Capacity are calculated in the same way as the sheet.

### 3a. The census keeps Teddy's Block Profiles in step

The user decided this on 12-04. For every imported block, the import also writes these fields on `Coffee Block Profile`, creating the profile if it is missing:
- `area_ha`;
- `tree_count` = total live;
- `gap_count` = missing;
- `variety_protocol`;
- `effective_trees`, through his own `validate` (save the doc rather than writing to the DB directly).

This changes values in his records, never his doctypes, so his forecasts, kg-per-tree and seedling reservations all see the census.

### 4. Stages of development

The stage % is **calculated, and the field can correct it**:
- A flowering event starts a clock.
- Stage lengths are set per variety.
- A field Stage Check on a date overrides the projection for that block from that date.

### 5. Key Coffee Events

Events are a **plan, then marked done**: planned date → Planned / Done / Overdue, with a done date and a breakdown table.

## Design

### Doctypes (all in this app)

**Nursery (module Coffee Nursery)**

- `Nursery Bed.bed_type` options become: Seed Bed / Potting Bed / **Sick Bed / Quarantine** / Hardening.
  - A patch maps the old "Sick Bed" and "Quarantine" values to the new one.
- `Nursery Lot`:
  - `in_sick_bed` and `in_quarantine` merge into **`in_sick_quarantine`**.
  - Daily Check Row `to_sick_bed` and `to_quarantine` merge into **`to_sick_quarantine`**.
  - Patch: new field = old sick + old quarantine.
  - Update `nursery.py`, `nursery_daily_check.py`, `coffee-nursery.html` and the demo to match.
  - The `sick_bed_alert_pct` setting keeps its meaning, applied to the merged count.
- **`Seed Consignment Item`** (child table, `varieties`):
  - variety (Link Coffee Variety Protocol), kg ordered, cost per kg, amount (= kg × cost/kg).
  - Optional: seeds per kg and estimated seeds per row.
- `Seed Consignment`:
  - `qty_kg`, `cost` and `est_seeds` become totals calculated from the rows, read-only.
  - The single `variety` field is kept, hidden and set when there is exactly one row, so existing links and reports still work.
  - Patch: turn each existing consignment into one row.
  - Status, dates, germination test and purchase link stay on the parent.
- **`Nursery Lot Bed`** (child table, `beds`):
  - bed (Link Nursery Bed), variety, consignment.
  - Counts per row: seeds sown, germinated, potted, in sick/quarantine, losses, dispatched, healthy.
  - The lot's existing count fields become the **sum of its rows**, read-only, so the dashboard, dispatch and reservations keep reading the lot.
  - The lot's own `bed`, `variety` and `consignment` stay as the "main" row, hidden. A patch moves them into row 1.
  - Movements and daily-check rows that name a lot gain an optional bed so they can find the right row. Without one, they use the lot's first row for that variety.

**Field (module Coffee Field)**

- **`Coffee Section`**
  - Fields: cost_center (Link Cost Center, unique), section_code (e.g. "D"), farm, notes.
  - Table `blocks` → **`Coffee Section Block`**:
    - block (Link Warehouse), variety (Link Coffee Variety Protocol), ha.
    - row_spacing_m, tree_spacing_m.
    - year_planted (Data: the census has "OLD", "2020T", "DAMAGED"), irrigated (Check), cycle_year.
    - Counted: mature, young, infills, dead.
    - Calculated: productive, total_live, capacity, expected_per_ha, potential, missing, spacing_shortfall, actual_per_ha.
    - census_date.
  - Section totals are calculated on save: ha, potential, live, dead and missing.
  - The sections list comes from Cost Centers: a "Load sections" button creates one Coffee Section for each child Cost Center under a parent chosen in settings.
- **`Coffee Census Import`**
  - Fields: file (Attach .xlsx), census_date, status, log.
  - Reads sheet " 2026 Census" from row 4 down to the "GT" row. The columns are mapped by header text, not by position.
  - Matches blocks to Warehouses by name, after trimming and ignoring case. Unmatched names are listed in the log and not guessed.
  - Variety names are mapped through `Coffee Variety Alias` rows in settings (e.g. "BATIANS " → Batian, "Geisha " → Geisha).
  - Bad rows (like E3 Ex, whose columns are shifted) are flagged and skipped, not imported.
  - Re-running with a new census replaces each block's counts and stamps census_date.
- **Variety coverage** is a calculated view, not a doctype: per variety, ha covered, % of farm ha and % of blocks. It is shown on the page and in a Script Report.
- **`Key Coffee Event Type`**
  - Fields: name, colour, default_interval_days.
  - Seeded: Pruning, Weed Control, Pests & Diseases, Feeding, Irrigation, Flowering.
- **`Key Coffee Event`**
  - event_type (Link Key Coffee Event Type).
  - Scope: section (Link Coffee Section) and/or block (Link Warehouse). If only a section is given, the event applies to all its blocks.
  - planned_date, status (Planned / Done / Overdue, with Overdue set daily), done_date, done_by.
  - Table `breakdown` → **`Key Coffee Event Item`**: activity, product (Link Item, optional), rate, unit, labour_days, cost, notes.
  - Flowering events also carry intensity and % of block. These start the stage clock.
  - Optional "repeat every N days until": on save, this creates the following Planned events.
- **`Coffee Stage Check`**
  - Fields: block, date, and % at Flowering / Pin head / Bean expansion / Hardening / Ripening. The five must sum to 100.
- **`Coffee Berry Estimate`**
  - Fields: block, date, trees_per_ha (from the section block row; editable).
  - Table `trees` → **`Coffee Berry Estimate Tree`** (40 rows, group 1–10 × tree 1–4): primaries, secondaries per primary, clusters per secondary, berries per cluster, and berries = the product of the four.
  - Calculated:
    - group average (the mean of its 4 trees);
    - overall average per tree (the mean of the 10 group averages);
    - berries per ha (overall average × trees per ha);
    - berries in the block (overall average × total live);
    - kg cherry (berries ÷ berries per kg).
  - The form opens with the 40 rows already laid out.
- **`Coffee Field Settings`** (Single)
  - rain_farm (Link Farm), sections_parent_cost_center, berries_per_kg_cherry (default 550).
  - Table **`Coffee Stage Length`**: per variety, days from flowering to each stage boundary.
    - Defaults: pin head 0–42, expansion 42–112, hardening 112–182, ripening 182–245. These are editable, and are a starting point to tune.
  - Table **`Coffee Variety Alias`**.

### Stage projection

- For each block, every flowering event spreads its % of block into the stage that matches the event's age on a given date. The flowerings are added together and normalised to 100%. Anything not yet flowered shows as "pre-flower".
- The latest Stage Check on or before the date replaces the projection for that block. After that, the projection runs forward from the check's mix.
- A section's figure is the hectare-weighted mix of its blocks.
- The page shows:
  - a date-range picker;
  - a stacked-band timeline per section (with blocks expandable), with a column for each week;
  - a "this week" table of % per stage;
  - a "ripening soon" callout listing blocks that will be ≥ 30% in Ripening within 4 weeks.

### Page `/coffee-field`

New tabs: **Overview · Sections & Blocks · Key Events · Stages · Berry Estimate · Setup**. The old Flowering, Ripeness, Picking, Forecast and Losses tabs are removed.

- **Overview**: the six dashboard figures (Budget, Picked so far, Harvested, Still to come, Ready to pick, Rain over the last 30 days), cherry per week, outlook vs budget.
- **Sections & Blocks**:
  - one row per section, expandable to its blocks;
  - columns: ha, spacing, expected per ha, live, dead, missing;
  - a variety coverage card;
  - an "Import census" action.
- **Key Events**:
  - a calendar of the next 8 weeks, coloured by type;
  - lists of overdue and done in the last 30 days;
  - clicking an event opens the form.
- **Stages**: as described under Stage projection above.
- **Berry Estimate**: the latest estimate per block, average berries per tree, kg per block vs budget.
- `field.dashboard()` is rewritten to match. The workspace and sidebar links are updated (Key Coffee Event, Coffee Section, Coffee Berry Estimate, Coffee Census Import).

### Demo and docs

- `dev/production_demo` builds sections, a census (generic block names), events, stage checks and one berry estimate. All are tagged `[demo]`.
- Update `docs/production-guide.md` and `docs/nursery.md`.

## Calls made by the designer (from the builder check; correct if wrong)

- **Census vs sheet arithmetic.**
  - Expected per ha is always recalculated from the metre spacing, as the user asked.
  - The sheet's own Potential and per-ha figures are stored as `sheet_potential` and `sheet_per_ha`.
  - A block whose figures differ by more than 2% is flagged on the page. Examples: H4 (spacing 2.4x1.8 but the sheet used 2.7x1.8), and the new 2025 plantings with a blank Potential.
  - `actual_per_ha` = total live ÷ ha.
- **Census row → section.**
  - The sheet's first column (the section letter) matches `Coffee Section.section_code`.
  - "Ge" (Geisha) is a section of its own.
  - If a letter has no section, the row is logged and skipped. A block's Warehouse parent is not used.
- **Flowerings.**
  - The stage clock reads only Key Coffee Events of type Flowering.
  - A patch copies any existing `Coffee Flowering Event` rows into Key Coffee Events once, keeping the original's name in `source_flowering_event` so it can't be copied twice. Teddy's records are kept.
- **Stage model.**
  - Six stages, each measured in days after flowering. Defaults: Flowering 0–14, Pin head 14–56, Bean expansion 56–126, Hardening 126–196, Ripening 196–259.
  - After the last stage, a flowering counts as **Harvested** and leaves the mix.
  - The % of block that hasn't flowered shows as **Pre-flower**. Flowerings are not scaled up to 100.
  - A Stage Check records all seven buckets (Pre-flower, five stages, Harvested), which must sum to 100.
  - Projecting forward from a check: each share starts at the start of its stage.
- **Nursery Lot Bed rows.**
  - Each row has its own `bed` (seed bed) and `potting_bed`.
  - The lot keeps one timeline: stage, step plan and dates stay on the lot, so a multi-bed lot is one batch.
  - `_where()` and the daily-check checks read the row's bed or potting bed.
- **Dispatch.**
  - `Seedling Dispatch Item` gains `lot_bed` (the row): bed and variety come from the row.
  - The reservation variety is checked against the row.
  - Stock comes from that row's healthy count, and that row's `dispatched` count goes up.
  - The `lots_with_stock` search lists rows (lot · bed · variety · healthy).
- **Berry Estimate trees per ha** defaults to the block's `actual_per_ha` (live density). Berries per ha × ha then equals the block figure.

## Left to the builder

- Exact field labels, form layouts and column widths.
- Chart styling, following the existing coffee-field page.
- Whether Overdue is set by a daily scheduler job or worked out when the event is read. A scheduler job is preferred, so list filters work.

## Open: needs live access

- The live API key returned 401 on 12-04, so it needs rotating.
- Before go-live, check:
  - the live Cost Center tree for the coffee sections;
  - the live Warehouse names for the census block names;
  - the Farm record name for Endebess.
