# Battery Price Planner (working title)

A Home Assistant integration that plans when to charge and discharge a **Growatt** home battery, for any electricity price in any country.

Only Growatt is supported for now.

> **Status: early version, observe only.** It shows what it would do and what that should save. It does not send anything to your battery.

## What it does

- **Prices from a sensor.** Recognises the layouts used by, among others, Nord Pool, ENTSO-E, Tibber, Octopus, Amber and Frank Energie. Handles 5, 15, 30 and 60 minute prices, cents and MWh, and days on which the clock changes.
- **Prices from built-in integrations** that have no forecast sensor: Nord Pool, Tibber, EnergyZero and Amber Electric.
- **Fixed prices.** Day, night and weekend rates for contracts without changing prices.
- **Export.** Net metering, a fixed amount, or a separate price sensor with a factor and a surcharge.
- **A plan per quarter of an hour, up to 48 hours ahead.** Takes solar, house load, losses, wear and power limits into account. Can be told never to charge from the grid or never to export from the battery.
- **A dashboard card** with prices, plan and expected battery level. In English and Dutch.

## Install

1. Add this repository as a custom repository, type *Integration*: in HACS, or in the built-in Marketplace on Home Assistant 2026.11 and newer.
2. Download it and restart Home Assistant.
3. Go to **Settings > Devices & services > Add integration** and choose **Battery Price Planner**.
4. Add the card **Battery plan** to a dashboard. It is included, so there is nothing else to install.

## What you need

- A Growatt battery, set up in Home Assistant with the built-in **Growatt** integration.
- A price sensor with the coming hours, one of the integrations above, or a fixed contract.
- Optional: a sensor with the power that your house uses, and a solar forecast set up in the Energy dashboard.

## Sensors

| Sensor | Meaning |
|---|---|
| Planned mode | `self`, `hold`, `charge` or `discharge` right now. The whole plan is in the attributes |
| Next change | When the planned mode changes |
| Expected saving | Compared with normal use of the battery, over the whole plan |

## Planned

1. A score against the best possible plan
2. Control of the battery through Home Assistant's own Growatt integration, first as an experimental feature

Not affiliated with Growatt.

## Development

```
pip install pytest-homeassistant-custom-component ruff tzdata
pytest
```

`core/` contains plain Python and never imports Home Assistant.
