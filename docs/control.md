# Control your battery (experimental)

## Turn it on

1. Does another company control your battery, such as your energy supplier? **Turn that off first.** Two systems at once work against each other. Growatt's own smart schedule can stay on, it waits.
2. Go to **Settings > Devices & services > Growatt Battery Price Planner**, press the gear, and choose **Control (experimental)**. The integration checks if Growatt allows it for your inverter.
3. Open the device and turn on the switch **Control battery**. This takes about half a minute, because Growatt accepts one command every five seconds.

The card then says *This plan controls your battery*. Turn the switch off and Growatt takes over again.

## What it sends

It uses Growatt's remote control (VPP). Growatt's own schedule is not changed.

| Plan | Command |
|---|---|
| Normal use | Remote control on, no power command: the battery covers the house |
| Hold | 0% |
| Charge | 100% |
| Discharge | -100% |

- Every power command has a duration, and should end with the planned block.
- Your settings are saved first. They are put back when you turn the switch off, and while Home Assistant restarts.
- It stops and tells you when changes keep failing, or when something else keeps changing the same settings.
- If Home Assistant stops suddenly, for example in a power cut, the last command can stay active until Home Assistant runs again.

## What has been tested

| Inverter | Pairing and level | Discharge | Normal use | Give back to Growatt | Charge | Hold | Command ends by itself |
|---|---|---|---|---|---|---|---|
| MOD 10KTL3-HU with APX battery | Yes | Yes | Yes | Yes | Not yet | Not yet | Not yet |

The commands were sent by hand in this test, not by the integration. SPH, SPA, WIT and other MIN, MOD and MID models have not been tried.

Did you try it? [Tell us how it went](https://github.com/acurlio/battery-price-planner/issues/new?template=tested_inverter.yml).
