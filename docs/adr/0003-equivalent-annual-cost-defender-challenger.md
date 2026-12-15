# Equivalent Annual Cost with a Defender vs Challenger comparison

A plain average of yearly costs is easier to explain but ignores that buying a truck ties up capital. We compute Economic Life with the Equivalent Annual Cost at a configurable Discount Rate, and flag a Renewal Candidate by comparing the Defender's cost of one more year against the Challenger's Equivalent Annual Cost, using FIPE's 0 km price for the Challenger. This is the standard engineering-economics replacement method, and it gives the Fleet Manager the question finance actually asks: "what does keeping it one more year cost compared to buying new?"

## Consequences

Downtime Cost is valued at the daily rate of renting an equivalent Vehicle, not lost revenue: rental rates are observable, lost revenue would need a model of freight demand that is out of scope.

The Challenger is a new Vehicle of the Defender's own FIPE Model (like-for-like), so the comparison is the one a Fleet Manager actually makes: "keep this one another year, or buy the same model new?" Its Equivalent Annual Cost follows the Class Cost Curve with no history (every Cost Factor 1.0). Keeping the Defender one more year costs its value at the start of the year times (1 + Discount Rate), minus its value at the end, plus that year's operating and Fixed Costs, which is in the same end-of-year terms as an Equivalent Annual Cost.
