# Changelog

## 0.7.0

- Control of the battery is only offered for inverters on which every command was tested through this integration. For now that is the MOD 10KTL3-HU. Was control on for another model? Then your inverter gets its own settings back.
- A discharge stops at the lowest level that you chose, also in a block that you made yourself. The level is checked at least every five minutes while discharging.
- Empty answers from Growatt count as a failure, so control stops and tells you. Failed checks are no longer forgotten when the next command succeeds.
- Ending a discharge is tried again after a minute if it fails. Nothing is sent any more after control was closed.
- Every change of command goes through 0%, so an old power or an old duration never comes back.
- After a restart, the switch shows at once that control is on.
- Growatt gives the battery level once every five minutes at most. The planner no longer asks too soon, and remembers the level for after a restart. While discharging it counts along in between, so it stops in time.
- Going back to normal use now really ends a running command. Switching remote control off and on turned out not to do that.
- The plan knows that solar surplus goes to the grid while the battery holds.
- Setup no longer fills in a capacity, power or fixed price that nobody gave. Growatt fills in what it knows, you fill in the rest.
- Diagnostics with the model of your inverter and battery, without token or serial number.

## 0.6.1

- The battery level is a solid line for what really happened, and a dashed line for what is expected.
- The line that marks now is solid.
- Changing a block responds at once. Several clicks in a row are sent as one change, and the new plan is ready sooner.
- New setting: does your contract have a price per quarter of an hour, or per hour? With a price per hour, the planner uses the average of the four quarters.

## 0.6.0

- The card shows the whole day. Before now you see what the battery really did.
- Two rows with a cell per hour: your battery, and the best choice that was possible today.
- Buttons for today, tomorrow or both. In a single day, the blocks are larger and easier to drag.
- Much more documentation.

## 0.5.1

- The integration is found by searching for *Growatt*.
- Pictures in the README.

## 0.5.0

First public version.

- Pairing with only the Growatt API token.
- Plan per quarter of an hour, and a card on which you can change it.
- Ten languages.
- Experimental control of the battery.
