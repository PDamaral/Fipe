# Operating costs are projected from the class curve, scaled by each Vehicle's own history

Economic Life needs a Vehicle's cost at ages it hasn't reached yet, and at ages before its history window. Depreciation comes from the FIPE age curve (ADR 0007). For operating costs (fuel, Preventive and Corrective Maintenance, tires, Downtime), the assumptions catalog gives each Vehicle Class an expected cost curve by year of life. Each Vehicle's history then scales that curve with one factor per component: observed cost divided by the expected cost for the same months. A truck that has spent 40% more on Corrective Maintenance than its class gets a curve 40% higher at every age, so its Economic Life comes sooner.

## Considered Options

- **Class curve from fleet data**: average observed cost by age across Vehicles of the class, like the FIPE curve. With about 14 Vehicles per class the cells are sparse, and an individual Vehicle that wears badly never stands out.
- **Catalog curve only**: simple, but history and Operational Events would never change a Renewal decision; they would only explain the past.

## Consequences

The yearly costs the agent shows are the fitted curve, not raw sums of events. Each cost component's factor is reported next to it ("runs 2.0x its class on Corrective Maintenance"), so the link to the history stays visible. A Vehicle with no history has every factor at 1.
