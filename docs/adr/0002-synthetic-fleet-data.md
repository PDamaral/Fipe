# Fleet data is synthetic, FIPE data is real

The Economic Life calculation needs per-Vehicle operating history (mileage, maintenance, fuel, downtime), and the real data from the logistics company that inspired this project can't be published. We generate the Fleet with a seeded synthetic generator whose assumptions (mileage per month, how maintenance grows with age, fuel consumption per vehicle class) are explicit, documented and based on first-hand experience running such a fleet. FIPE Prices stay real, pulled from the public API, so the market side of the model is not invented.

## Consequences

Each generator assumption cites a public reference and carries a note that it must be tuned to the business using it; fitting them to a real fleet is the user's call. Anyone can clone the repo and reproduce every number. Conclusions about a specific Vehicle are illustrative; the method is what carries over to a real fleet.
