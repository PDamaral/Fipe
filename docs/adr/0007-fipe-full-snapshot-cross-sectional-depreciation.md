# Full FIPE snapshot stored locally; Depreciation from today's age curve

The public FIPE API returns only the current reference month, and calling it on demand would be slow and rate-limited. We crawl the whole table off-peak, a few times a year, and store each crawl as a dated snapshot; nothing in Fleet Intelligence calls the API at question time. Depreciation is estimated from the cross-sectional curve of one snapshot (the same FIPE Model priced today across model years), so the method works from the first crawl, and the snapshots build a real price history over time that can replace the curve later.

## Considered Options

- **Crawl only the FIPE Models in the Fleet**: a few hundred requests instead of tens of thousands, but adding a Vehicle of a new model would need a fresh crawl, and Challengers outside the Fleet's current models couldn't be priced.
