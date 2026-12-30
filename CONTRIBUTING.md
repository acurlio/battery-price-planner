# Contributing

Every bit helps, also if you do not write code.

## Try it on your inverter

Only one model has been tried so far. [Fill in this form](https://github.com/acurlio/battery-price-planner/issues/new?template=tested_inverter.yml), also when everything works.

## Improve a translation

- Settings, sensors and messages: `custom_components/battery_price_planner/translations/<language>.json`
- The card: the line of your language in `TEXT`, at the top of `custom_components/battery_price_planner/www/plan-card.js`

English and Dutch were written with care, the other languages still need a check by someone who speaks them. For a new language, copy the English file and line. A test tells you if a text is missing.

## Write code

You need Python 3.14. The exact versions for testing are in [`.github/workflows/test.yml`](.github/workflows/test.yml).

```
pytest
ruff check .
ruff format .
```

| Where | What |
|---|---|
| `core/` | Prices, tariffs and the planner. Plain Python, never imports Home Assistant |
| `api.py` | Talks to the Growatt cloud |
| `coordinator.py` | Collects everything and makes a new plan every quarter of an hour |
| `control.py` | The only file that decides to change the inverter |
| `www/plan-card.js` | The card, without a build step |

Please add a test for what you change. The tests use a fake Growatt cloud, so you need no inverter.

**Never put an API token or serial number in an issue, a test or a commit.**
