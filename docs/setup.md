# Settings

You can change all of these later: **Settings > Devices & services > Growatt Battery Price Planner**, then the gear.

## API token

In the ShinePhone app: **Me**, your user name, **API Token**. The token stays in your Home Assistant and is sent only to Growatt. The right regional server is found by itself.

## Battery

Growatt fills in what it knows, usually the model and the capacity. Look up the rest: the planner does not guess.

| Setting | Meaning |
|---|---|
| Capacity | Usable size of the battery in kWh |
| Maximum charge and discharge power | Look it up in the datasheets of your battery and inverter, and use the lowest of the two |
| Never discharge below | A plan does not discharge below this. In normal use the limit in your inverter counts, so keep this the same or higher |
| Round-trip efficiency | How much of the energy comes out again. 85 to 90% is common |
| Wear cost | Cost per kWh taken out. With 0 the planner also uses small price differences |
| Charge from the grid | Turn off to charge from solar only |
| Sell energy from the battery | Turn off to use the battery for your own home only |

## Electricity prices

**From a price sensor.** Any sensor that has the coming prices in its attributes. Choose the sensor with your complete price if you have one. If your supplier has separate sensors for today and tomorrow, choose both.

**From an integration.** Nord Pool, Tibber, EnergyZero and Amber Electric give their prices without a sensor.

**Fixed prices.** One price, or a day and night price.

**Price per quarter or per hour.** Many markets now have a price for every quarter of an hour, but not every contract does. Choose what your supplier bills:

| Choice | What the planner does |
|---|---|
| Quarter of an hour | Uses the prices as your source gives them |
| Hour | Uses the average of the four quarters of each hour, for buying and for selling |

Does your source only have prices per hour? Then both choices give the same plan.

Is your price without taxes? Then use *Multiply by* and *Add per kWh*:

> Market price 0.08, VAT 21%, energy tax and supplier fee together 0.13 including VAT.
> Multiply by `1.21`, add `0.13`. The planner uses 0.08 x 1.21 + 0.13 = 0.2268.

This matters. With prices that are too low, a plan can look better than it is.

## Selling to the grid

| Choice | When |
|---|---|
| The same as I pay | Net metering |
| A fixed amount, or nothing | A fixed feed-in rate. Enter 0 if you get nothing |
| A price that changes | You get the market price. Choose that sensor, with a factor and a bonus or fee |

## Your home

**Home power use** is a sensor with the power that your house uses, *without* the battery. The planner learns your pattern from the past three weeks. Without a sensor it uses the average per day that you fill in.

**Solar forecast** comes from the forecasts that you set up in the Energy dashboard.
