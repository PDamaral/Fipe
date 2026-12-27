# Fleet Intelligence

[![CI](https://github.com/PDamaral/fleet-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/PDamaral/fleet-intelligence/actions/workflows/ci.yml)

**When should a logistics company renew each vehicle of its own fleet?** Fleet Intelligence answers that question for each Vehicle, with the figures behind the answer. It runs a data pipeline over real FIPE market prices and a modeled fleet, and puts an AI agent on top that a Fleet Manager can simply talk to.

![Fleet Intelligence demo: a Fleet Manager asks which vehicles to renew, why a young one is on the list, the plan under a capital cap, a what-if, and logs a maintenance after confirming](docs/demo.gif)

*`make demo PACE=2`: the scripted conversation against the real tools (rendered from its output).*

```text
🧑 Fleet Manager: Which vehicles should we renew in 2027?
  ⚙ list_renewal_candidates(year=2027)
🤖 Based on the FIPE Snapshot 2026-12-05, renew:
   • OLD3C18 (age 8, Economic Life 6 years): keeping it costs R$ 68.445,80, a new one R$ 39.365,95 a year; renewing saves R$ 29.079,85.
   • LEM0N25 (age 1, Economic Life 4 years): keeping it costs R$ 42.123,00, a new one R$ 39.365,95 a year; renewing saves R$ 2.757,05.

🧑 Fleet Manager: We can spend at most R$ 130.000 a year on renewals. What's the plan for 2027-2028?
  ⚙ get_renewal_plan(first_year=2027, last_year=2028, capital_cap_per_year=130000)
🤖 With a cap of R$ 130.000,00 a year:
   • 2027: renew OLD3C18 (R$ 123.500,00), R$ 123.500,00 in all; deferred: LEM0N25
   • 2028: renew LEM0N25 (R$ 36.000,00), R$ 36.000,00 in all
```

*An excerpt of `make demo`. Every figure comes from the real tools and was also worked out by hand in the tests.*

## The business problem

I worked at a logistics company that runs its own fleet, from motorcycles to heavy trucks, and spent time thinking about how to modernize it. Renewal there was decided by gut feeling or by a simple rule such as "replace at 5 years" or "replace when it's worth less than X on the FIPE table". Both rules miss the point. An old vehicle that is cheap to run can be worth keeping, and a young one that keeps breaking down can be costing more than a new one.

The decision a Fleet Manager actually needs is economic: **is keeping this vehicle one more year more expensive than replacing it?** Answering that needs the vehicle's market value year by year (Depreciation), every operating cost (fuel, maintenance, tires, taxes, insurance, Downtime), and a fair way to compare a cost spread over years with the price of a new vehicle.

## The method

The vocabulary is defined in [`CONTEXT.md`](CONTEXT.md), and every non-obvious decision is in [`docs/adr/`](docs/adr/).

- **Economic Life decides Renewal, not a price or age threshold** ([ADR 0001](docs/adr/0001-economic-life-as-renewal-criterion.md)).
  - **Economic Life:** the number of years of keeping a Vehicle that minimizes its **Equivalent Annual Cost (EAC)**. EAC is the full cost of ownership (purchase minus resale value, plus every yearly cost), discounted and spread evenly over the years kept.
- **Defender vs Challenger** ([ADR 0003](docs/adr/0003-equivalent-annual-cost-defender-challenger.md)).
  - **Defender:** the Vehicle you have. Its cost of keeping it **one more year** (lost resale value plus that year's operating costs) is compared with the EAC of a **Challenger**, a 0 km unit of the same FIPE Model kept for its own Economic Life.
  - **Renewal Candidate:** a Vehicle whose Defender costs more than its Challenger. The savings show which renewals pay off most.
- **Depreciation comes from today's market** ([ADR 0007](docs/adr/0007-fipe-full-snapshot-cross-sectional-depreciation.md)). A full FIPE Snapshot prices every model year of a FIPE Model at once, which gives an age curve: what a 1-year-old, a 2-year-old... unit of that model is worth now.
- **Operating costs follow a class curve, scaled by each Vehicle's own history** ([ADR 0008](docs/adr/0008-cost-projection-class-curve-scaled-by-vehicle.md)).
  - **Class Cost Curve:** each Vehicle Class has a curve of how costs grow with age.
  - **Cost Factors:** a Vehicle's own five years of history give it Cost Factors, for example "2x its class's Corrective Maintenance". A Vehicle that wears faster reaches its Economic Life sooner, as LEM0N25 does above.
- **Implements are costed apart.** Implements are refrigerated boxes and tail lifts. Each one has its own useful life, and at Renewal it is either transferred to the Challenger or replaced, whichever is cheaper.
- **Capital is limited** ([ADR 0009](docs/adr/0009-renewal-plan-allocation.md)). The Renewal Plan says what to renew each year and the net capital it takes. Under a yearly capital cap, Renewals that don't fit are deferred, and deferred ones go first the next year.

## Architecture

```
FIPE API ──> crawl (one task per vehicle type, in parallel) ──> FIPE Snapshot (dated, never overwritten)
                                                                     │
assumptions catalog (each value with its source) ──> synthetic Fleet + 5 years of history
                                                                     │
                                       dbt on DuckDB: staging → intermediate → marts (+ data tests)
                                                                     │
                                   MCP server: typed tools over the marts ──> any MCP client (the LLM)
```

| Layer | Choice | Why |
|---|---|---|
| Market prices | **Real FIPE table**, crawled from the public API ([`fipe_pipeline/`](fipe_pipeline/)) | Brazil's reference price list for used vehicles. Retries and backoff, models that fail are skipped, and every crawl is kept as a dated snapshot. |
| Fleet | **Synthetic**, seeded and reproducible ([ADR 0002](docs/adr/0002-synthetic-fleet-data.md)) | Real fleet data is confidential. 100 Vehicles in seven Vehicle Classes, from Motorcycle to Heavy Truck, with monthly operating history. |
| Assumptions | [`assumptions.toml`](fleet_intelligence/assumptions.toml) | Every number has its source: a public reference (ANP fuel prices, Sefaz-SP IPVA, Detran-SP licensing) or an explicit "author's estimate". The agent can quote any of them. |
| Warehouse and transformation | **DuckDB + dbt** ([ADR 0004](docs/adr/0004-duckdb-dbt-airflow.md)) | Analytical SQL in one file with no server. dbt adds lineage, tested marts and macros for the EAC. |
| Orchestration | **Airflow** ([`dags/`](dags/fleet_intelligence_dag.py)) | Quarterly at night. The Fleet is regenerated only when the seed or the catalog change, and a failing data test fails the run. `make build` runs the same steps without Airflow. |
| Agent | **MCP server, no LLM of its own** ([ADR 0006](docs/adr/0006-mcp-server-as-interface.md)) | Works in Claude Desktop, Claude Code or Cursor, with no API key in this project. |
| Agent safety | **Tools read pre-computed, tested metrics; the agent never writes SQL** ([ADR 0005](docs/adr/0005-agent-reads-precomputed-metrics.md)) | The LLM can't invent a figure. The only writes are append-only Operational Events, recorded after a preview and the Fleet Manager's confirmation. |

### The agent's tools

Every answer names the FIPE Snapshot it is based on (and says so when that snapshot is a partial crawl) and the Pipeline Run that built the metrics.

| Tool | Answers |
|---|---|
| `list_renewal_candidates(year, vehicle_class?)` | Who to renew and how much each saves, whether to transfer each Implement or buy it new, and which Vehicles can't be evaluated and why |
| `get_renewal_plan(first_year, last_year, capital_cap_per_year?)` | What to renew year by year and the net capital it takes, with deferrals under a cap (with a chart) |
| `explain_vehicle_cost(plate)` | Why a Vehicle costs what it does: cost per year of life by component, EAC, Economic Life, comparison with its class, mileage, Implements |
| `get_equivalent_annual_cost_curve(plate)` | The EAC for keeping it 1, 2, 3... years, lowest at its Economic Life (with a chart) |
| `compare_with_peers(plate)` | Its latest year against the other Vehicles of its class at the same age |
| `get_class_cost_breakdown()` | What a Vehicle of each class costs a year, by component (with a chart) |
| `simulate_scenario(year, discount_rate?, fuel_prices?, km_per_month?)` | What-if questions. The same dbt model reruns on a throwaway copy; the official figures never change. |
| `get_assumptions(scope?)` | Every assumption behind the figures, with its source |
| `preview_operational_event` → `record_operational_event`, `list_operational_events` | Logging maintenance, refuelling and odometer readings. Append-only: a mistake is fixed by a correcting event. |

## Quality

- **Golden values worked out by hand.** The tool tests assert figures computed independently from the formulas, never by re-running the code's own logic. Examples: an EAC of R$ 39.365,95 at an Economic Life of 6 years, and R$ 152.500,00 of Renewal capital in 2027. Writing them by hand caught real modeling issues: Implements needed a resale value, and fuel Cost Factors had to compare liters so that price scenarios reach every Vehicle.
- **dbt data tests** run in their own CI step and on every build. They check one row per key in every agent mart, sane Economic Lives, Renewal Plan totals that add up, and more. A failing test fails the Pipeline Run, and the agent keeps answering from the last good one.
- **LLM evaluations** ([ADR 0006](docs/adr/0006-mcp-server-as-interface.md)) check the agent itself: 20 Fleet Manager questions ([`evals/questions.toml`](evals/questions.toml)), each with the tool it must call and the figures it must give. One of them requires an Operational Event to be previewed and never recorded without the Fleet Manager's yes.
  - **Bring your own key:** this repository holds no API key, by design. Anyone can run the evaluations with their own Anthropic key, locally or in a fork ([how](#llm-evaluations-with-your-own-key)). Without a key they are skipped, not failed.
  - **No drift:** on every push, the answer key is checked against the real tools so it can't drift from the data.
  - **A real defect found:** a refused tool call (an unknown plate) reached the client without its reason, so the agent couldn't say what was wrong. It is fixed and covered by a test.

## Try it

Python 3.11.

```bash
make install   # pip install -r requirements-dev.txt
make demo      # the scripted conversation above, against the real tools: no network, no API key
make test      # ruff + pytest (the FIPE API is faked; tools are tested on a warehouse built by the real dbt project)
```

The demo builds the golden warehouse the tests and evaluations use (six Fiorinos with hand-worked figures) and saves its charts to `demo_output/`.

### The full pipeline, and the agent in your MCP client

```bash
make build        # crawl a FIPE Snapshot (the catalog's models only: minutes, not hours) + generate the Fleet + dbt build
make mcp-config   # prints the configuration below with this checkout's paths filled in
```

Paste the output into your MCP client: `claude_desktop_config.json` for Claude Desktop, `.mcp.json` for Claude Code, or Cursor's MCP settings. Then ask it, for example, *"Which vehicles should we renew next year?"*

```json
{
  "mcpServers": {
    "fleet-intelligence": {
      "command": "/absolute/path/to/python",
      "args": ["-m", "fleet_intelligence", "--warehouse", "/absolute/path/to/data/fleet_intelligence.duckdb", "serve"],
      "cwd": "/absolute/path/to/this/repo"
    }
  }
}
```

`make build` stores a **partial** FIPE Snapshot, limited to the catalog's FIPE Models, and every answer says so. For the full table, run the crawl without `--catalog-models` and with `BRANDS="carros motos caminhoes"`, which takes hours because the public API rate-limits.

### In Airflow

Put `dags/`, `fipe_pipeline/`, `fleet_intelligence/` and `transform/` where the scheduler can import them, and install `requirements.txt` in the image. The DAG runs at 02:00 on the 5th of January, April, July and October; the `FLEET_PIPELINE_SCHEDULE` environment variable (a cron expression) changes it. These Airflow Variables are optional:

| Variable | Default | What it does |
|---|---|---|
| `fipe_vehicle_types` | `["carros", "motos", "caminhoes"]` | Vehicle types to crawl |
| `fipe_brand_codes` | every brand | Limit the crawl per vehicle type: `{"carros": ["21", "23"]}` |
| `fipe_catalog_models` | `false` | `true` crawls only the catalog's FIPE Models |
| `fleet_seed` | `42` | The synthetic Fleet's seed; changing it generates a new Fleet |
| `fipe_staging_dir` | `/tmp/fipe` | Where the intermediate extracts go |
| `fleet_warehouse_path` | `/tmp/fipe/fleet_intelligence.duckdb` | The DuckDB warehouse |

### LLM evaluations with your own key

- **Locally:** copy `.env.example` to `.env` (it is git-ignored), add your Anthropic API key, and run `python -m evals.run`. The results are written to `evals/results/` (also git-ignored).
- **In a fork:** add your key as the `ANTHROPIC_API_KEY` Actions secret (Settings → Secrets and variables → Actions), then run the **LLM evals** workflow from the Actions tab. The results appear in the run's summary and are kept as an artifact.

`EVAL_MODEL` picks the model; the default is in [`evals/agent.py`](evals/agent.py).

## Repository map

| Path | What's there |
|---|---|
| [`CONTEXT.md`](CONTEXT.md) | The domain glossary: every term the code and the agent use |
| [`docs/adr/`](docs/adr/) | The nine architecture decisions and the alternatives considered |
| [`fipe_pipeline/`](fipe_pipeline/) | FIPE API client, extraction and dated snapshots |
| [`fleet_intelligence/`](fleet_intelligence/) | Assumptions catalog, synthetic Fleet, warehouse build, tools, MCP server, demo |
| [`transform/`](transform/) | The dbt project: models, macros for the EAC and cost model, data tests |
| [`dags/`](dags/) | The Airflow DAG |
| [`evals/`](evals/) | LLM evaluation questions and runner |
| [`tests/`](tests/) | pytest, with the hand-worked golden data |
| [`legacy/`](legacy/) | The original Power BI report |

## Origin

This project began as my capstone for the Data Engineering postgraduate program at **PUC Minas** (2023): a pipeline that crawled the FIPE table, plus a **Power BI** report of vehicle prices ([`legacy/Dashboard_FIPE.pbix`](legacy/Dashboard_FIPE.pbix), kept for history). That first version was generated in the Astro Cloud IDE and didn't run outside it.

In 2026 I rebuilt it around the question I had actually faced at work. The price list became the foundation, not the product. On top of it now sit a cost model, a renewal decision, a tested warehouse and an agent. The rebuild was planned the way I'd plan it at a company: a domain glossary and ADRs first, then a spec, then thin end-to-end tickets, each built test-first and reviewed. The [spec](https://github.com/PDamaral/fleet-intelligence/issues/4) and the [closed pull requests](https://github.com/PDamaral/fleet-intelligence/pulls?q=is%3Apr+is%3Aclosed) tell that story step by step.

## What I'd do next

- **Real fleet data:** the synthetic Fleet is a stand-in. Loading a real company's fleet and maintenance records means replacing one input table, then tuning the assumptions catalog to that business.
- **Incremental FIPE crawls:** fetch only the models whose price can have changed, instead of the whole table every quarter.
- **Uncertainty:** report the Economic Life with a range, by running the Cost Factors and the Discount Rate through a small Monte Carlo.
