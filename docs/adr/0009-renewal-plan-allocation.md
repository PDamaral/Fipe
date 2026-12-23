# The uncapped Renewal Plan is a mart; a capital cap is applied at question time

ADR 0005 keeps every official figure in a tested dbt mart. The Renewal Plan has one input a mart can't hold: the capital cap finance gives, which changes per question. So the plan without a cap, starting the year after the FIPE Snapshot, is a mart (`mart_renewal_plan`, with its per-year totals in `mart_renewal_plan_by_year`), covered by data tests. A cap, or a plan starting later, is applied when the question is asked, by one deterministic rule over figures read from tested marts (Renewal Capital, savings), never computed by the LLM. A test pins the two together: with no cap, the question-time rule reproduces the mart exactly.

The rule, year by year:

1. Renewal Candidates deferred in an earlier year come first, oldest deferral first, then biggest savings that year. A deferred Defender that is no longer a Renewal Candidate leaves the queue.
2. Then that year's new Renewal Candidates, biggest savings first.
3. Each is renewed if its Renewal Capital fits what is left of the year's cap; otherwise it is deferred. Smaller Renewals that fit still go ahead.
4. Anything still deferred after the last year is reported as not renewed within the horizon.

## Considered Options

- **Re-rank every year by savings alone**: simpler, but a large Renewal can wait forever behind newer, smaller ones, and finance expects last year's leftovers to come first.
- **The whole plan in dbt for a fixed set of caps**: auditable, but finance's cap is arbitrary, and a menu of caps would be a different product.
