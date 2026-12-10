# The agent reads pre-computed metrics through typed tools, never writes SQL

Equivalent Annual Cost, Economic Life and the Defender vs Challenger comparison are computed once, in dbt marts covered by data tests. The agent only calls typed tools (for example `get_vehicle_cost(plate)`, `get_renewal_candidates(year)`) and explains what they return; the LLM never does arithmetic or queries the database directly. A figure the Fleet Manager takes to finance has to be reproducible and auditable, and text-to-SQL can silently drop the discount or double-count a cost on any given question.

## Consequences

A question the tools don't cover gets "I can't answer that yet" instead of an improvised query. Covering it means adding a tested mart and a tool, which is slower but keeps one source of truth.

Writes follow the same rule: the agent can only record Operational Events, after showing a preview and getting confirmation. Events are append-only and enter the metrics on the next dbt run, never by editing computed numbers.
