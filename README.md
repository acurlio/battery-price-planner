<img src="https://raw.githubusercontent.com/acurlio/battery-price-planner/main/custom_components/battery_price_planner/brand/icon.png" alt="" width="96">

# Growatt Battery Price Planner

[![Tests](https://github.com/acurlio/battery-price-planner/actions/workflows/test.yml/badge.svg)](https://github.com/acurlio/battery-price-planner/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/acurlio/battery-price-planner)](https://github.com/acurlio/battery-price-planner/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

Charge your **Growatt** home battery when electricity is cheap and use or sell the energy when it is expensive. A Home Assistant integration for any electricity price in any country.

You only need your Growatt API token. No extra hardware, no YAML.

<p>
<img src="https://raw.githubusercontent.com/acurlio/battery-price-planner/main/docs/card.png" alt="The card shows today: what the battery did until now, and the plan for the rest of the day" width="380">
<img src="https://raw.githubusercontent.com/acurlio/battery-price-planner/main/docs/edit.png" alt="The same card while a block is being changed" width="380">
</p>

> **Early version.** After setup it only watches. Control of the battery is off by default, and available for one tested model: the MOD 10KTL3-HU. See [what has been tested](docs/control.md#what-has-been-tested).

## What it does

- **Plans per quarter of an hour, up to 48 hours ahead.** Takes prices, solar, your house, losses, wear and power limits into account.
- **Shows the whole day on one card.** Before now you see what the battery really did, after now you see the plan. Below it, a row with the best choice that was possible today.
- **You always have the last word.** Drag a block to another time, change it, remove it or add one. The card shows what your change costs.
- **Controls the battery if you want.** Through Growatt's own cloud, with one switch. Only for tested models, for now the MOD 10KTL3-HU. Turn it off and Growatt takes over again.
- **Ten languages.** English, Dutch, German, French, Spanish, Italian, Polish, Swedish, Danish and Norwegian.

## Install

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=acurlio&repository=battery-price-planner&category=integration)

1. Search for **Growatt Battery Price Planner** in the Marketplace (**Settings > Marketplace**), or in HACS on Home Assistant 2026.10 and older. The button above takes you straight there.
2. Download it and **restart Home Assistant**.
3. Go to **Settings > Devices & services > Add integration** and search for **Growatt**. Choose **Growatt Battery Price Planner**.
4. Fill in your API token. You find it in the ShinePhone app: **Me**, your user name, **API Token**.
5. Follow the screens. [All settings explained](docs/setup.md)

## Add the card

The card is included, there is nothing else to download.

1. Reload your browser once with Ctrl+F5. In the app: close it completely and open it again.
2. Open a dashboard, press the pencil, then **Add card**.
3. Search for **Battery plan** and save.

Not in the list? Choose **Manual** and paste:

```yaml
type: custom:battery-price-plan-card
```

## More

| | |
|---|---|
| [Settings](docs/setup.md) | Every screen of the setup, with examples for your prices |
| [Control](docs/control.md) | Let the plan control your battery, and what has been tested |
| [Automations](docs/automations.md) | Sensors, actions and examples |
| [How it works](docs/how-it-works.md) | How the plan is made |
| [Questions and problems](docs/faq.md) | Read this first if something is not right |
| [Changelog](CHANGELOG.md) | What is new |

## Help

- Does it work with your inverter, or not? [Tell us](https://github.com/acurlio/battery-price-planner/issues/new?template=tested_inverter.yml). That helps the most right now.
- Found a mistake or a bad translation? [Report it](https://github.com/acurlio/battery-price-planner/issues/new/choose) or read [how to contribute](CONTRIBUTING.md).

**Never post your API token.** Anyone who has it can control your inverter.

Not affiliated with Growatt. Use at your own risk.
