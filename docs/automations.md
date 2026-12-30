# Sensors, actions and automations

The names below are the English ones. In another language the entity IDs are different: look them up on the device page.

## Sensors

| Sensor | Meaning |
|---|---|
| Planned mode | `self` (normal use), `hold`, `charge` or `discharge` right now |
| Next change | When the planned mode changes |
| Battery level | State of charge, as Growatt reports it |
| Expected saving | Compared with normal use of the battery, over the whole plan |

The attributes of *Planned mode* hold the plan (`plan`), the prices and expected level per quarter of an hour (`forecast`) and the day so far (`past`).

## Actions

All of them have the sensor *Planned mode* as their target.

| Action | What it does |
|---|---|
| `battery_price_planner.set_block` | Decides what the battery does between `start` and `end` |
| `battery_price_planner.move_block` | Moves the block at the time `block` to `start` |
| `battery_price_planner.remove_block` | Leaves out the block at the time `block` |
| `battery_price_planner.reset_plan` | Back to the suggested plan |

## Examples

**Message when the battery starts to charge**

```yaml
triggers:
  - trigger: state
    entity_id: sensor.battery_planner_planned_mode
    to: charge
actions:
  - action: notify.notify
    data:
      message: >
        The battery charges until
        {{ as_timestamp(states('sensor.battery_planner_next_change')) | timestamp_custom('%H:%M') }}.
```

**Keep the battery for the evening when you charge your car**

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.car_charging
    to: "on"
actions:
  - action: battery_price_planner.set_block
    target:
      entity_id: sensor.battery_planner_planned_mode
    data:
      start: "{{ now() }}"
      end: "{{ now() + timedelta(hours=2) }}"
      mode: hold
```

**Turn on the boiler while the battery charges at a low price**

```yaml
triggers:
  - trigger: state
    entity_id: sensor.battery_planner_planned_mode
actions:
  - action: "switch.turn_{{ 'on' if trigger.to_state.state == 'charge' else 'off' }}"
    target:
      entity_id: switch.boiler
```

## Colours of the card

Set these in your theme:

```yaml
plan-charge-color: "#1a9aa0"
plan-discharge-color: "#dd7a2c"
```
