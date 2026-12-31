# Questions and problems

**I cannot find the integration.**
Restart Home Assistant after the download. Then search for **Growatt** and choose *Growatt Battery Price Planner*, not *Growatt Server*. That one is another integration, which you do not need for this.

**I cannot find the card.**
Reload the browser with Ctrl+F5, or close the app completely. If it is still missing, add a *Manual* card with `type: custom:battery-price-plan-card`.

**Growatt does not accept my token.**
Copy it again from the ShinePhone app, without spaces. If you made a new token there, use that one.

**Growatt wants me to wait.**
Growatt limits how often you may ask. Wait five minutes. Other tools that use the same token may count too.

**There are no prices for tomorrow.**
Most markets publish them in the afternoon. The plan gets longer by itself.

**My sensor "has no prices for the coming hours".**
The sensor must have future prices in its attributes, not only the current price. Look at it under **Developer tools > States**. If the prices are there, please [report it](https://github.com/acurlio/battery-price-planner/issues/new?template=bug.yml) with those attributes, so that the layout can be added.

**The first part of today is empty on the card.**
The integration can only show what it has seen since it was installed. Tomorrow the day is complete.

**The plan holds the battery while I use electricity. Is that right?**
Yes, if a more expensive hour comes later. The energy is worth more then.

**The plan does nothing all day.**
Then the price difference is smaller than the losses and the wear cost. With a fixed price and net metering there is nothing to gain.

**Does it work together with Growatt's smart schedule?**
Yes. While the switch *Control battery* is on, Growatt's schedule waits. Turn it off and Growatt continues. See [Control](control.md).

**Is my token safe?**
It is stored in your Home Assistant, like other passwords there. It is sent only to Growatt, and never written to the log. Never share it: with the token, someone can control your inverter.

**Does it work without internet?**
No. Growatt's cloud is needed for the battery level and for control.
