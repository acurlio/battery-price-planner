# Battery Price Planner (working title)

A Home Assistant integration that plans when to charge and discharge a home battery, using any electricity price sensor in any country.

> **Status: early development.** The price reader and the planner work and are tested. There is no Home Assistant setup screen and no inverter control yet, so this cannot be installed or used today.

## What works

- **Prices from any sensor.** Recognises the layouts used by, among others, Nord Pool, ENTSO-E, Tibber, Octopus, Amber and Frank Energie. Handles 5, 15, 30 and 60 minute prices, cents and MWh, and days on which the clock changes.
- **Fixed tariffs.** Day, night and weekend rates for contracts without a price sensor.
- **Export.** Net metering, a fixed amount, or a separate price sensor with a factor and a surcharge.
- **Planner.** Takes solar, house load, losses, wear and power limits into account. Can be told never to charge from the grid or never to export from the battery.

## Planned

1. Setup screen and observe-only mode, which shows the plan without touching the battery
2. Dashboard cards: plan, state of charge, and a score against the best possible plan
3. Growatt control through Home Assistant's own Growatt integration, first as an experimental feature

Not affiliated with Growatt.

## Development

```
pip install pytest ruff tzdata
pytest
```

`core/` contains plain Python and never imports Home Assistant, so it can be tested on its own.
