# Coffee Field & Nursery Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the 2026-12-04 design. In the nursery: merge sick bed and quarantine, cost consignments by variety, let lots span several beds and varieties. In the field: sections and blocks from the census, key coffee events, stages of development, the 40-tree berry estimate, and new dashboard figures.

**Architecture:**
- New doctypes in `upande_coffee_production` only. They point at upande_coffee's Warehouses (blocks), Coffee Variety Protocol and Coffee Block Profile.
- Pure calculation helpers sit in `coffee_field/calc.py` and `coffee_nursery/nursery.py`, so they can be unit-tested without the DB.
- `coffee_field/field.py` serves the reworked `/coffee-field` page.

**Tech Stack:** Frappe 16 / ERPNext 16, Python 3.14, vanilla JS in www pages, openpyxl (bundled with Frappe) for the census.

**Spec:** `docs/superpowers/specs/2026-12-04-coffee-production-field-and-nursery-design.md`

## Global Constraints

- Never write a literal `{next}` or `{index}` in www HTML.
- Don't use `lines` or `portion` as fieldnames (MariaDB reserved words).
- Never change upande_coffee doctypes. Writing values into its records (Block Profile) is allowed.
- Commits are credited to ghost-mann only, with no Claude co-author line. Commit only the paths of the current task: the repo has someone else's staged workspace and sidebar changes, which must stay out.
- Work on branch `field-redesign`. Don't push to `main`.
- The repo is public: demo data stays generic.
- Tests: `bench --site webstore.localhost run-tests --app upande_coffee_production --module <module>` (`allow_tests` is on).

## Review Focus

1. **Census rows that don't match.** A block name with no Warehouse, a section letter with no Coffee Section, or a shifted row (E3 Ex) must be logged and skipped, never guessed. Test: `test_census.py::test_unmatched_and_bad_rows_logged`.
2. **Re-importing a census.** This must replace counts, not add to them. Test: `test_census.py::test_reimport_replaces`.
3. **Merged sick/quarantine totals going negative.** Moves out of the merged bed can't exceed moves in. Test: `test_nursery_merge.py::test_cannot_release_more_than_moved`.
4. **Dispatch against a lot with several varieties.** It must take stock from the chosen row only. Test: `test_lot_beds.py::test_dispatch_takes_from_row`.
5. **Stage projection when flowerings add up to less than 100%.** The remainder shows as Pre-flower, and old flowerings drop to Harvested. Test: `test_calc.py::test_stage_mix_preflower_and_harvested`.

---

### Task 1: Pure field calculations (`coffee_field/calc.py`)

**Files:** Create `upande_coffee_production/coffee_field/calc.py`, `upande_coffee_production/coffee_field/test_calc.py`

**Produces:**
- `parse_spacing(text) -> tuple[float, float] | None`: reads "2.4x1.8", "2.4X1.8", "3X1" and the like.
- `block_figures(ha, row_m, tree_m, mature, young, infills, dead) -> dict`, with keys: productive, total_live, capacity, expected_per_ha, potential, missing, spacing_shortfall, actual_per_ha.
- `berry_estimate(trees: list[dict], trees_per_ha, total_live, berries_per_kg) -> dict`.
  - Each tree dict has: group, primaries, secondaries, clusters, berries_per_cluster.
  - Keys returned: group_avgs, avg_per_tree, berries_per_ha, berries_block, kg_block, kg_per_ha.
- `stage_mix(flowerings: list[tuple[date, pct]], on: date, lengths: dict, check: dict | None, check_date) -> dict`.
  - `flowerings` is a list of (date, % of block).
  - `lengths` maps each stage name to the day it ends: {"Flowering": 14, "Pin head": 56, "Bean expansion": 126, "Hardening": 196, "Ripening": 259}.
  - It returns all of STAGES = ["Pre-flower", "Flowering", "Pin head", "Bean expansion", "Hardening", "Ripening", "Harvested"], as % values summing to 100.
  - If a check exists on or before `on`, each share in the check starts at the start of its stage on the check date and ages forward.

- [ ] Write the tests:
  - D7 (7.54 ha, 2.4×1.8 m, mature 13,032, young 1,239, infills 1,098, dead 1,095) → expected_per_ha 2314.81, potential 17453.70, total_live 15369, missing 2085, spacing_shortfall 990.70, actual_per_ha 2038.33.
  - `parse_spacing` handles "2.4X1.8" and "3X1", and returns None for "8x6 ft"-style text that has no metres.
  - `berry_estimate`: 40 identical trees, 10×3×4×5 = 600 berries each; trees_per_ha 2000; total_live 10,000; berries_per_kg 550. Expect avg 600, per ha 1.2M, block 6M, kg_block 10909.09.
  - `stage_mix`: one flowering at 60% on Jan 1, checked on Mar 1 (day 59) → Bean expansion 60, Pre-flower 40. The same flowering checked on day 300 → Harvested 60. A check of {"Hardening": 100} on day 0, read 80 days later → Ripening 100.
- [ ] Run and confirm the tests fail, implement, run and confirm they pass, commit.

### Task 2: Nursery — merge sick bed and quarantine

**Files:**
- Modify these doctype JSONs:
  - `nursery_bed` bed_type options;
  - `nursery_lot`: drop in_sick_bed and in_quarantine, add `in_sick_quarantine` Int read-only "In sick bed / quarantine";
  - `nursery_lot_movement`: movement options become "To Sick Bed / Quarantine", "Recovered / Released", "Loss". from_area options become "Bed", "Sick Bed / Quarantine". Check the actual options first.
  - `nursery_daily_check_row`: replace to_sick_bed and to_quarantine with `to_sick_quarantine`.
  - `coffee_nursery_settings` label.
- Modify `nursery.py`, `nursery_daily_check.py`, `coffee-nursery.html`, `dev/nursery_demo.py`.
- Create the patch `patches/merge_sick_quarantine.py`. List it under pre_model_sync, so it reads the old columns before they are dropped. It does three things:
  - adds the new column if missing and fills it with old sick + old quarantine;
  - maps old bed_type, movement and from_area values;
  - fills the row-level `to_sick_quarantine` from the old two.
- Test: `coffee_nursery/test_nursery_merge.py`. A lot with To Sick Bed / Quarantine 50, Recovered 20 and Loss from the merged bed of 10 → in_sick_quarantine 20 and healthy = base − 10 − 20. `test_cannot_release_more_than_moved` → throws.
- Commit.

### Task 3: Seed consignment variety lines

**Files:**
- Create the doctype `seed_consignment_item` (istable): variety Link Coffee Variety Protocol (required), kg_ordered Float, cost_per_kg Currency, amount Currency (read-only), seeds_per_kg Int, est_seeds Int (read-only).
- Modify `seed_consignment.json`:
  - add the `varieties` table;
  - make qty_kg, cost and est_seeds read-only totals;
  - make `variety` hidden and not required.
- Modify `compute_consignment` in nursery.py: the totals add up from the rows; `variety` = the only row's variety, or blank.
- Add the patch `patches/consignment_variety_rows.py` (post_model_sync): one row per existing consignment from its variety, qty_kg, seeds_per_kg and cost (cost_per_kg = cost ÷ kg).
- Update the demo.
- Test: `test_consignment.py`. Rows (Batian 10 kg @ 2,000) and (Ruiru 11 5 kg @ 3,000) → qty_kg 15, cost 35,000, variety blank. A single row → variety set.
- Commit.

### Task 4: Nursery lot beds (multi bed × variety)

**Files:**
- Create the doctype `nursery_lot_bed` (istable): bed, potting_bed (Link Nursery Bed), variety (Link Coffee Variety Protocol, required), consignment (Link Seed Consignment), seeds_sown, germinated, potted, in_sick_quarantine, losses, dispatched, healthy (Int, the last four read-only).
- Lot: add `beds` (Table). Lot-level bed, variety, consignment and potting_bed become hidden, mirroring row 1. Lot counts are the sums of the rows, read-only.
- Movement: add `lot_bed` (Data, holding the row's name). Daily check row: add `lot_bed`.
- Seedling Dispatch Item: add `lot_bed` (Data). Variety and bed are fetched from the row.
- `compute_lot`:
  - every row is computed the way the lot is today;
  - a movement with no `lot_bed` goes to the first row;
  - per-row dispatched comes from `Seedling Dispatch Item.lot_bed`, falling back to row 1 when lot_bed is empty;
  - totals are summed;
  - the step counts (seeds_sown etc.) come from the row sums;
  - title = "variety · bed", or "N varieties · M beds".
- `_open_lots()` returns one entry per row: name = lot, lot_bed, bed, potting_bed, variety, stage, healthy, in_sick_quarantine. `_where(row)` is unchanged in meaning. `daily_check_rows` sets lot_bed.
- `lots_with_stock` searches rows and returns `lot::lot_bed` as the value? No. Keep the value as the lot and filter by `variety` instead.
  - Decision: the dispatch item has `lot` plus `lot_bed`, a Select whose options the JS fills from `lot_beds(lot)`.
  - Server validation: the variety and healthy stock come from the row.
- Add `nursery.lot_beds(lot)`, whitelisted, returning [{name, bed, variety, healthy}].
- Patch `patches/lot_bed_rows.py` (post_model_sync): one row per existing lot from its old fields and counts. Existing dispatch items and movements get lot_bed = that row's name.
- Update the dashboard (`dashboard()` per-bed lists come from the rows), the nursery page and the demo (one lot with two varieties on two beds).
- Test: `test_lot_beds.py`. A lot with rows A (Batian, 1,000 potted) and B (Ruiru, 500 potted); a Loss of 100 on B → lot healthy 1400, B healthy 400. `test_dispatch_takes_from_row`: dispatching 450 from B throws; dispatching 400 from B works, after which B dispatched = 400 and A is unchanged.
- Commit.

### Task 5: Field doctypes, settings and seed data

**Files:** Create these doctypes in module Coffee Field (folder `coffee_field/doctype/`). Field lists follow the spec's Design section.
- `coffee_section`, plus the child `coffee_section_block`, which also has sheet_potential and sheet_per_ha and a computed `sheet_mismatch` Check.
- `key_coffee_event_type`.
- `key_coffee_event`, plus the child `key_coffee_event_item`. Its fields include intensity, pct_of_block, repeat_every_days, repeat_until and source_flowering_event.
- `coffee_stage_check`, with pre_flower, flowering, pin_head, bean_expansion, hardening, ripening and harvested as Percent fields that must sum to 100.
- `coffee_berry_estimate`, plus the child `coffee_berry_estimate_tree` (group, tree_no, primaries, secondaries, clusters, berries_per_cluster, berries).
- `coffee_field_settings` (Single), plus the children `coffee_stage_length` (variety, flowering, pin_head, bean_expansion, hardening, ripening: the day each stage ends) and `coffee_variety_alias` (alias, variety).

Python controllers call calc.py:
- Section Block figures are computed in `CoffeeSection.validate`, along with the totals.
- `KeyCoffeeEvent.validate`:
  - status = Done if done_date is set, Overdue if the planned date has passed, Planned otherwise;
  - on insert with repeat_every_days set, it creates the following Planned events up to repeat_until, each with a `repeat_of` link.
- `CoffeeBerryEstimate`:
  - `onload`/`before_insert` lays out 40 rows (groups 1–10 × trees 1–4);
  - validate computes the figures;
  - trees_per_ha defaults to the block's section row `actual_per_ha`.
- `field.load_sections()` (whitelisted, System Manager): creates a Coffee Section for each child Cost Center of `settings.sections_parent_cost_center`.
- Scheduler (daily): `coffee_field.events.mark_overdue`.

Seed data in `setup.ensure_field_setup()`, called from after_install and after_migrate:
- the 6 event types;
- settings defaults (berries 550, stage lengths for each existing variety);
- aliases BATIANS→Batian, GEISHA/Geisha→Geisha, RUIRU 11→Ruiru 11, SL28, B.MOUNT→Batian Mount. Match against existing variety names case-insensitively, and skip any that are missing.

Patch `patches/copy_flowering_events.py` (post_model_sync): copy Teddy's Coffee Flowering Event rows into Key Coffee Events with event type Flowering, skipping ones already copied.

Test `coffee_field/test_field_doctypes.py`:
- the section's D7 row computes as in Task 1;
- a berry estimate with 40 rows computes;
- an event with repeat every 7 days until +21 creates 3 more;
- a stage check that doesn't sum to 100 throws;
- `mark_overdue` flips a past Planned event to Overdue.

Commit.

### Task 6: Census import

**Files:** Create the doctype `coffee_census_import` (file Attach, census_date Date, sheet Data with default " 2026 Census", status Select Draft/Imported/Failed, log Long Text). Create `coffee_field/census.py`:
- `read_census(path, sheet) -> list[dict]`:
  - finds the header row containing "Sub-BLOCK";
  - maps columns by header text (Ha, SPACING (m), MATURE, YOUNG, INFILLS, DEAD, Per Ha (Calculated), Block Potential, Age, Variety, Irrigation, Conversion Cycle);
  - stops at the "GT" row;
  - marks a row bad when Ha isn't a number or SPACING (m) doesn't parse.
- `apply_census(rows, census_date) -> list[str]`:
  - the section letter → Coffee Section by section_code (Ge included);
  - the block → Warehouse by name with trimmed, case-insensitive matching, trying `name` and `warehouse_name`;
  - the variety comes through the alias table;
  - existing section rows for a block are replaced;
  - Coffee Block Profile (area_ha, tree_count = total_live, gap_count = missing, variety_protocol) is upserted with `save()`;
  - the log lines are returned.
- `CoffeeCensusImport` has a whitelisted `run_import` method plus a form button.

Test `test_census.py` builds a small xlsx with openpyxl in a temp dir, holding the real header rows plus rows D7, H4, E3 Ex (shifted), ZZ9 (unknown) and GT. It uses `[test]` Warehouses and a Section. Tests:
- `test_imports_rows`: D7's figures, and Block Profile updated.
- `test_unmatched_and_bad_rows_logged`.
- `test_reimport_replaces`.
- `test_sheet_mismatch_flag` for H4.

Commit.

### Task 7: Dashboard API and the `/coffee-field` page

**Files:** Rewrite `coffee_field/field.py` `dashboard(season=None, from_date=None, to_date=None)` to return:
- `totals`:
  - budget_kg;
  - picked_kg and harvested_kg (sums over `upande_coffee.coffee_production.actuals`, using its public function; check its name);
  - to_come_kg = max(budget − harvested, 0);
  - ready_kg = max(picked − harvested, 0);
  - rain_mm_30d;
  - ha, live, missing.
- `weeks`: harvested kg per week.
- `sections`: each section with its blocks' figures.
- `varieties`: ha, % of ha and % of blocks.
- `events`: the next 8 weeks plus the overdue ones.
- `stages`: per block and section, weekly over the date range (default today − 4 weeks to + 20 weeks), plus `ripening_soon`.
- `berry`: the latest estimate per block.
- `rain`: daily Weather Reading for settings.rain_farm. Skip it quietly if upande_irrigation isn't installed.

Also update `workspace_summary()` for the new figures.

In `www/coffee-field.html`, VIEWS = overview, sections, events, stages, berry, setup. Remove the flowering, ripeness, picking, forecast and losses render functions and their nav entries.

Update `dev/production_demo.py`: sections, a census via apply_census, events, a stage check and an estimate, all `[demo]`-tagged, plus `clear`.

Update the Field Production Navigation fixture links (Key Coffee Event, Coffee Section, Coffee Berry Estimate, Coffee Census Import), and the docs.

Test `test_dashboard.py`: run the demo, then check that the dashboard keys are present, ready_kg ≥ 0, and the stage rows sum to 100. Verify the page by rendering it through the werkzeug client (200, no `{next}`) and by loading the demo.

Commit, then push the branch.
