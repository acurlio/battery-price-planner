# Control your battery

Control is available for inverters on which every command was tried **through this integration**, including what happens when Home Assistant goes down. For now that is one model: the **MOD 10KTL3-HU**. On other models the planner watches, plans and shows what it would do.

## Turn it on

1. Does another company control your battery, such as your energy supplier? **Turn that off first.** Two systems at once work against each other. Growatt's own smart schedule can stay on, it waits.
2. Go to **Settings > Devices & services > Growatt Battery Price Planner**, press the gear, and choose **Control (experimental)**. The integration checks if your model was tested.
3. Open the device and turn on the switch **Control battery**. This takes about a minute, because Growatt accepts one command every five seconds.

The card then says *This plan controls your battery*. Turn the switch off and Growatt takes over again.

## What has been tested

| Inverter | Firmware | Battery | Date |
|---|---|---|---|
| MOD 10KTL3-HU | DOAA060303 (build DO1.0, communication ZBDC-0019) | APX 5.0P-B1, 20 kWh | 31 December 2026 |

All commands were sent by the integration. The power was read from the electricity meter every five seconds.

| Command | Seen effect |
|---|---|
| Charge | About 10 kW from the grid, over three phases, within 10 seconds |
| Discharge | About 9 kW to the grid, within 10 seconds |
| Hold | The battery stands still (125 to 167 W of its own use). The house uses the grid, solar surplus goes to the grid |
| Normal use | After charging and after discharging, the command stops within 10 seconds. After one minute the battery covers the house, also when a device of 2 kW switches on |
| Command ends by itself | A test version that hands nothing back was switched off during a discharge, as if Home Assistant went down. Nothing was sent for 7 minutes. The battery stopped 2 minutes after the end of the block, and covered the house |
| Continue after a cut | The integration picks up the plan again. The old command does not come back |
| Give back to Growatt | Within 5 seconds. All settings had their old values again |

Not tested on a real inverter: stopping at the lowest level (only in the automatic tests), and other firmware. Growatt does not give the firmware to the integration, so it cannot check that. SPH, SPA, WIT and all other MIN, MOD and MID models have not been tried, and are refused.

Do you have another model? [Tell us](https://github.com/acurlio/battery-price-planner/issues/new?template=tested_inverter.yml).

## How it works

It uses Growatt's remote control (VPP). Growatt's own schedule is not changed.

| Plan | Command |
|---|---|
| Normal use | Remote control on, no power command: the battery covers the house. A command that is running is ended with 0% for one minute |
| Hold | 0%: the battery stands still, solar surplus goes to the grid |
| Charge | 100% |
| Discharge | -100% |

- A command that was not tested on your model is not sent. The battery does its normal work instead.
- Every power command has a duration and ends one to two minutes after the planned block, also when Home Assistant is down. Every change goes through 0%, so an old power or an old duration never comes back.
- A discharge stops at the level of *Never discharge below*, also in a block that you made yourself. Growatt gives a new level every five minutes. In between, the integration counts along at full power, so it stops in time. Growatt's level can be a few minutes old itself, so the battery can end slightly lower. Is the level unknown, then the battery is not discharged.
- In normal use, the limit in your inverter counts.
- Your settings are saved first. They are put back when you turn the switch off, and while Home Assistant restarts.
- It stops and tells you when requests to Growatt keep failing, also when Growatt gives an empty answer, or when something else keeps changing the same settings.

## For developers

The list of tested inverters is `TESTED` in `control.py`. An entry needs the model, the firmware and the seen effect of each command in the tables above. The model of the inverter and battery is in the diagnostics of the integration: **Settings > Devices & services > Growatt Battery Price Planner**, the three dots, **Download diagnostics**. They hold no token or serial number. Growatt does not give the firmware there. You find it on server.growatt.com, with the mark behind the serial number under *My Photovoltaic Devices*.
