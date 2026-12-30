# How the plan is made

Every quarter of an hour, and when the prices change, the planner looks as far ahead as there are prices, up to 48 hours. For each quarter it can choose one of four modes:

| Mode | What the battery does |
|---|---|
| Normal use | Stores solar that is left over, and covers the house |
| Hold | Keeps the energy for later. Solar that is left over is still stored |
| Charge | Charges at full power, also from the grid |
| Discharge | Discharges at full power. What the house does not use is sold |

It compares all useful combinations with dynamic programming: it starts at the last quarter and works back, so that every choice counts what it means for the hours after it. This finds the cheapest plan for the given prices and forecasts, apart from small rounding.

**What it takes into account**

- Buying and selling price
- Losses when charging and discharging, and wear if you fill in a cost
- Power limits, capacity and the lowest level
- Your expected use and solar
- What the energy that is left at the end is worth

**Keeping it calm.** Changing mode must earn about as much as a tenth of a kWh costs. Without that, the plan would jump around for a fraction of a cent.

**Your own changes.** A block that you set is fixed. The planner plans the rest around it, and leaves the blocks that you did not touch at their times.

**Expected saving** is the difference with normal use of the battery over the same hours. It is a forecast, not a promise: it depends on your use and the sun.

**Best choice today** is the plan that would have been best if it had started at midnight with the battery level of that moment. For the hours that are still to come it uses the same forecasts as the plan. On the day of installation it starts later.

**The past on the card** is worked out from the battery level that Growatt reports. It needs a day before it is complete, because the integration can only remember what it has seen.
