# Upande Coffee Production

Coffee production for Upande estates, from seed to crop. It is a Frappe app that builds on **upande_coffee**. That app holds the blocks, varieties, seasons, harvest logs and weighbridge, and its field production doctypes.

One desk tile, **Coffee Production**, opens a page with four areas:

| Area | State | Where |
|---|---|---|
| **Coffee Nursery** | Live | `/app/coffee-nursery`, dashboard `/coffee-nursery` |
| **Production** (the field) | Live | `/app/field-production`, dashboard `/coffee-field` |
| **Crop Nutrition Planning** | Coming soon | |
| **Scouting** | Coming soon | |

## Coffee Nursery

The nursery has its own doctypes, in the module **Coffee Nursery**:
- **Setup:** Coffee Nursery Settings, Nursery Bed.
- **Seed:** Seed Consignment.
- **Lots:** Nursery Lot (bed × variety, with step-plan and movement tables).
- **Checks:** Nursery Daily Check, Nursery Monthly Review.
- **Spend:** Nursery Purchase.
- **Allocation:** Seedling Reservation, Seedling Dispatch.

It covers seed to seedling, capacity, CSR, infilling and external-sale allocation, the sick bed and quarantine, and pre-orders. See `docs/nursery.md` and the demo walkthrough in `docs/nursery-guide.md`.

## Production (field)

This area has no doctypes of its own. It reads upande_coffee's production records and lays them out in the order a season runs:

1. Variety
2. Block census
3. Budget
4. Rain
5. Flowering
6. Berry count
7. Ripeness
8. Forecast
9. Picking rounds
10. Losses

See `docs/production-guide.md`.

## Install

```bash
bench get-app https://github.com/ghost-mann/upande_coffee_production
bench --site <site> install-app upande_coffee_production
```

It needs `erpnext` and `upande_coffee` installed first.

## Demo data (bench sites only)

```bash
bench --site webstore.localhost execute upande_coffee_production.dev.nursery_demo.run
bench --site webstore.localhost execute upande_coffee_production.dev.production_demo.run
```

The two scripts work differently:
- **nursery_demo** wipes every nursery record and reloads them.
- **production_demo** writes one season of eight blocks into upande_coffee's production doctypes. It tags each record with `[demo]`, and `production_demo.clear` removes only those records.

## License

MIT
