# Battery Price Planner

A Home Assistant integration that plans when to charge and discharge a **Growatt** home battery, for any electricity price in any country.

Only Growatt is supported for now.

> **Status: early version.** After setup it only watches: it shows what it would do and what that should save. Control of the battery is experimental, off by default, and has only been tested on a simulated inverter so far.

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

## Change the plan yourself

Your own choice always wins. Press **Change** on the card, then drag a block to another time, or tap it to make it longer, shorter, something else, or to remove it. You can also add a block. The card shows what your change costs compared with the suggested plan, and one button brings the suggestion back.

Blocks that you do not touch stay at their times, though they can become shorter when less energy is needed. A change ends when its time has passed.

The same is possible in automations, with the actions `set_block`, `move_block`, `remove_block` and `reset_plan` on the sensor *Planned mode*.

## Control your battery (experimental)

You need a MIN, MOD or MID model, and the Growatt integration set up with an **API token**. Other models can only use the plan.

1. **Turn off every other control first**, such as Growatt's smart schedule or your energy supplier. Two systems at once work against each other.
2. Go to the settings of the integration, choose **Control (experimental)** and confirm.
3. Turn on the switch **Control battery**.

| Plan | What it sets on the inverter |
|---|---|
| Normal use | Load first |
| Hold | Load first, discharge power 0%. Solar surplus is still stored |
| Charge | A battery first time segment, charging from the grid on |
| Discharge | A grid first time segment |

- It uses time segment 1 and switches other segments off while it is in control.
- Your own settings are saved first. They are put back when you turn the switch off, and while Home Assistant restarts.
- If Home Assistant stops suddenly, for example in a power cut, a segment ends by itself, but it repeats the next day until Home Assistant runs again. "Hold" does not end by itself: the battery then keeps charging but does not discharge.
- It stops and tells you when changes keep failing, or when something else keeps changing the same settings.
- Home Assistant and the inverter must use the same time zone.

## Planned

A score against the best possible plan.

Not affiliated with Growatt.

## Development

```
pip install pytest-homeassistant-custom-component ruff tzdata
pytest
```

`core/` contains plain Python and never imports Home Assistant. `control.py` is the only file that can change the inverter.
