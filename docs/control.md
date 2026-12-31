# Control your battery

**Not available yet.** The planner watches, plans and shows what it would do. It does not send anything to your inverter.

Control is written, but a command is only offered for an inverter on which it was tried **through this integration**, including what happens when Home Assistant goes down. That has not been done for any inverter yet. If you choose **Control (experimental)** in the settings, the integration tells you so.

## What has been tested

The first table counts. The second one is only a start. A test through the integration with a test version is under way. It showed that switching remote control off and on does not end a command, which is now solved in another way.

**Sent by the integration**

| Inverter | Firmware | Normal use | Discharge | Charge | Hold | Command ends by itself | Give back to Growatt |
|---|---|---|---|---|---|---|---|
| None yet | | | | | | | |

**Sent by hand, with the same commands**

| Inverter | Date | Normal use | Discharge | Charge | Hold | Command ends by itself | Give back to Growatt |
|---|---|---|---|---|---|---|---|
| MOD 10KTL3-HU with APX battery | 30 and 31 December 2026 | Yes, about 0 W at the meter | Yes, 6.6 to 8.9 kW to the grid | Not tried | Not tried | Yes, for a discharge: a command of 3 minutes stopped after 3 minutes and 15 seconds, and nothing else was sent. Normal use followed | Yes, within about 5 seconds, schedule unchanged. The meter showed one short peak of 13.8 kW |

SPH, SPA, WIT and other MIN, MOD and MID models have not been tried.

## How it will work

It uses Growatt's remote control (VPP). Growatt's own schedule is not changed.

| Plan | Command |
|---|---|
| Normal use | Remote control on, no power command: the battery covers the house. A command that is running is ended with 0% for one minute |
| Hold | 0%: the battery stands still, solar surplus goes to the grid |
| Charge | 100% |
| Discharge | -100% |

- A command that was not tested on your model is not sent. The battery does its normal work instead.
- Every power command has a duration and ends with the planned block. The duration is sent before and after the power, so a command never starts with an old one.
- A discharge stops at the level of *Never discharge below*, also in a block that you made yourself. Growatt gives a new level every five minutes. In between, the integration counts along at full power, so it stops in time. Growatt's level can be a few minutes old itself, so the battery can end slightly lower. Is the level unknown, then the battery is not discharged.
- In normal use, the limit in your inverter counts.
- Your settings are saved first. They are put back when you turn the switch off, and while Home Assistant restarts.
- It stops and tells you when requests to Growatt keep failing, also when Growatt gives an empty answer, or when something else keeps changing the same settings.

Does another company control your battery, such as your energy supplier? Two systems at once work against each other, so turn that off before you use control.

## For developers

The list of tested inverters is `TESTED` in `control.py`. An entry needs the model, the firmware and the seen effect of each command in the first table above. The model of the inverter and battery is in the diagnostics of the integration: **Settings > Devices & services > Growatt Battery Price Planner**, the three dots, **Download diagnostics**. They hold no token or serial number. Growatt does not give the firmware there, so look it up in the ShinePhone app.
