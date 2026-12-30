<img src="https://raw.githubusercontent.com/acurlio/battery-price-planner/main/custom_components/battery_price_planner/brand/icon.png" alt="" width="96">

# Growatt Battery Price Planner

A Home Assistant integration that plans when to charge and discharge a **Growatt** home battery, for any electricity price in any country.

Only Growatt is supported for now.

> **Status: early version.** After setup it only watches: it shows what it would do and what that should save. Control of the battery is experimental and off by default. The commands it uses were tried on a real MOD 10KTL3-HU with an APX battery, but the integration itself has only run against a simulated Growatt cloud so far.

<img src="https://raw.githubusercontent.com/acurlio/battery-price-planner/main/docs/card.png" alt="The dashboard card with prices, the plan, the expected battery level and buttons to change a block" width="420">

## What it does

- **Prices from a sensor.** Recognises the layouts used by, among others, Nord Pool, ENTSO-E, Tibber, Octopus, Amber and Frank Energie. Handles 5, 15, 30 and 60 minute prices, cents and MWh, and days on which the clock changes.
- **Prices from built-in integrations** that have no forecast sensor: Nord Pool, Tibber, EnergyZero and Amber Electric.
- **Fixed prices.** Day, night and weekend rates for contracts without changing prices.
- **Export.** Net metering, a fixed amount, or a separate price sensor with a factor and a surcharge.
- **A plan per quarter of an hour, up to 48 hours ahead.** Takes solar, house load, losses, wear and power limits into account. Can be told never to charge from the grid or never to export from the battery.
- **A dashboard card** with prices, plan and expected battery level.
- **Ten languages:** English, Dutch, German, French, Spanish, Italian, Polish, Swedish, Danish and Norwegian. It follows the language of Home Assistant. All but English and Dutch still need a check by a native speaker, and corrections are welcome.

## Install

1. Add this repository as a custom repository, type *Integration*: in HACS, or in the built-in Marketplace on Home Assistant 2026.11 and newer.
2. Download it and restart Home Assistant.
3. Go to **Settings > Devices & services > Add integration** and choose **Growatt Battery Price Planner**. Fill in your API token. The battery is then found and paired by itself.
4. Add the card **Battery plan** to a dashboard. It is included, so there is nothing else to install.

## What you need

- A Growatt inverter with a battery, and its **API token**. You find the token in the ShinePhone app: **Me**, your user name, **API Token**. Home Assistant's own Growatt integration is not needed.
- A price sensor with the coming hours, one of the integrations above, or a fixed contract.
- Optional: a sensor with the power that your house uses, and a solar forecast set up in the Energy dashboard.

## Sensors

| Sensor | Meaning |
|---|---|
| Planned mode | `self`, `hold`, `charge` or `discharge` right now. The whole plan is in the attributes |
| Battery level | State of charge, as Growatt reports it |
| Next change | When the planned mode changes |
| Expected saving | Compared with normal use of the battery, over the whole plan |

## Change the plan yourself

Your own choice always wins. Press **Change** on the card, then drag a block to another time, or tap it to make it longer, shorter, something else, or to remove it. You can also add a block. The card shows what your change costs compared with the suggested plan, and one button brings the suggestion back.

Blocks that you do not touch stay at their times, though they can become shorter when less energy is needed. A change ends when its time has passed.

The same is possible in automations, with the actions `set_block`, `move_block`, `remove_block` and `reset_plan` on the sensor *Planned mode*.

## Control your battery (experimental)

1. Does another company control your battery, such as your energy supplier? **Turn that off first.** Two systems at once work against each other.
2. Go to the settings of the integration, choose **Control (experimental)** and confirm. The integration checks if Growatt allows it for your inverter.
3. Turn on the switch **Control battery**.

It uses Growatt's remote control (VPP). While the switch is on, Growatt's own schedule waits. It is not changed, and continues when you turn the switch off.

| Plan | What it sends |
|---|---|
| Normal use | Remote control on, no power command |
| Hold | 0% |
| Charge | 100% |
| Discharge | -100% |

- Every power command has a duration and should end with the planned block, also if Home Assistant stops.
- Your settings are saved first. They are put back when you turn the switch off, and while Home Assistant restarts.
- It stops and tells you when changes keep failing, or when something else keeps changing the same settings.

**Not confirmed on a real inverter yet:** that a command ends by itself, that 0% really holds the battery and what it then does with solar, and models other than the MOD 10KTL3-HU.

## Planned

A score against the best possible plan.

Not affiliated with Growatt.

## Development

```
pip install pytest-homeassistant-custom-component ruff tzdata
pytest
```

`core/` contains plain Python and never imports Home Assistant. `control.py` is the only file that changes the inverter, through `api.py`.
