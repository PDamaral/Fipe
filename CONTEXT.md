# Fleet Intelligence

Decision support for renewing the owned fleet of a Brazilian logistics company: for each vehicle, when it stops paying to keep it and what replacing it would cost. The primary user is the Fleet Manager.

## Language

### Fleet

**Fleet Manager**:
The person responsible for keeping the fleet running and for proposing which vehicles to renew each year. The primary user of Fleet Intelligence.
_Avoid_: user, operator, admin

**Fleet**:
All vehicles owned by the company and used for deliveries, from motorcycles for small parcels to heavy trucks for large loads.
_Avoid_: frota (in code and docs)

**Vehicle**:
One physical asset in the fleet, identified by its license plate, with an acquisition date and price.
_Avoid_: car, truck, asset, unit (when the specific kind does not matter)

**Implement Useful Life**:
The years an Implement can be used before it has to be replaced. Past it, an Implement can't be transferred to a Challenger. Not the same as a Vehicle's Economic Life.
_Avoid_: economic life (for an Implement), lifespan

**Vehicle Class**:
The kind of job a Vehicle does, which sets its expected mileage, fuel use and wear: Motorcycle, Car, Light Utility, Van, VUC, Medium Truck or Heavy Truck.
_Avoid_: category, type, segment (FIPE's vehicle type is a different, coarser thing)

**VUC**:
Veículo Urbano de Carga, a small truck allowed in city centers where larger trucks are restricted.
_Avoid_: small truck, light truck

**Heavy Truck**:
A tractor unit (cavalo mecânico) that pulls semi-trailers.
_Avoid_: tractor, carreta (the trailer is not the Vehicle)

**Implement**:
Equipment mounted on a Vehicle that FIPE does not price, such as a refrigerated box or a tail lift. Its cost is tracked separately from the Vehicle, so keeping it and buying a new one can be compared on their own.
_Avoid_: body, accessory, equipment

### Market prices

**FIPE**:
Brazil's reference price table for used and new vehicles, published monthly by Fundação Instituto de Pesquisas Econômicas.
_Avoid_: tabela FIPE, price table

**FIPE Model**:
One entry in the FIPE catalog: a FIPE code plus model year plus fuel. Many Vehicles can share one FIPE Model.
_Avoid_: model, version, vehicle (for catalog entries)

**FIPE Price**:
The market value FIPE publishes for one FIPE Model in one reference month.
_Avoid_: valor, market value (when FIPE specifically is meant)

**FIPE Snapshot**:
All FIPE Prices captured in one crawl of the full table, kept with its date and never overwritten.
_Avoid_: extract, load, dump

**Pipeline Run**:
One build of the warehouse: which FIPE Snapshot, which Fleet (synthetic with its seed, or provided), and which assumptions catalog (by its fingerprint) the metrics came from. Kept forever; every answer names the latest one that succeeded.
_Avoid_: job, refresh, load

### Renewal decision

**Economic Life**:
The age at which a Vehicle's average yearly cost of ownership is lowest. Renewing at that age is the target; FIPE Price alone never triggers a renewal.
_Avoid_: useful life (that is an Implement's), lifespan, replacement threshold

**Renewal**:
Replacing a Vehicle with a new one that does the same job. Each Implement on it is either transferred to the new Vehicle or replaced, decided case by case.
_Avoid_: replacement, swap, troca

**Defender**:
The Vehicle currently in the Fleet, considered for one more year of use.
_Avoid_: current vehicle, old vehicle

**Challenger**:
A new (0 km) Vehicle of the Defender's own FIPE Model and Vehicle Class that would take its place, priced by FIPE: Renewal is like-for-like.
_Avoid_: new vehicle, candidate

**Renewal Candidate**:
A Defender whose cost of keeping one more year exceeds the Challenger's Equivalent Annual Cost. A Defender that can't be evaluated (its FIPE Model is missing from the FIPE Snapshot or has no 0 km price) is never one, and never a "keep" either.
_Avoid_: flagged vehicle, vehicle to replace

**Renewal Plan**:
The Renewals proposed for each coming year, with the Renewal Capital each year requires. With a cap on capital per year, Renewals deferred earlier go first, then the year's new Renewal Candidates, biggest savings first; those that don't fit wait for a later year.

**Renewal Capital**:
The net money a Renewal takes when it happens: the Challenger's 0 km price, less what the Defender resells for, plus what each Implement takes (its transfer cost, or a new one's price less the old one's resale).
_Avoid_: CAPEX, investment, budget
_Avoid_: budget, CAPEX plan

**Operational Event**:
A fact about a Vehicle's use recorded by the Fleet Manager: a maintenance, a refuelling or an odometer reading. Never edited or deleted once recorded: a mistake is fixed by a correcting event that replaces it, and the original stays on record.
_Avoid_: log, entry, transaction

**Scenario**:
A what-if: the same cost model rerun with some assumptions changed (Discount Rate, fuel prices, a Vehicle's km per month), on a throwaway copy. Its answers are always labeled as a simulation; the official metrics never change.
_Avoid_: forecast, projection, simulation run

### Cost of ownership

**Equivalent Annual Cost**:
A Vehicle's total cost of ownership over a period, discounted and spread into a constant yearly amount in R$. The yearly figure Economic Life minimizes.
_Avoid_: average cost, annual cost, TCO (when the yearly figure is meant)

**Discount Rate**:
The company's yearly cost of capital, used to bring future costs to present value.
_Avoid_: interest rate, Selic

**Depreciation**:
The loss of a Vehicle's value over a period, measured by the change in its FIPE Price.
_Avoid_: devaluation

**Preventive Maintenance**:
Scheduled service done to avoid failures, such as oil changes and inspections.
_Avoid_: revisão, scheduled maintenance

**Corrective Maintenance**:
Repair after a failure. The cost that grows most with age.
_Avoid_: repair, breakdown cost

**Fixed Costs**:
Yearly costs that don't depend on use: IPVA, insurance and licensing. IPVA follows the FIPE Price.
_Avoid_: overhead, taxes

**Peer Benchmark**:
The average cost of the other Vehicles of a Vehicle's Class in the same year of life (older Vehicles count with the year when they were that age), never counting the Vehicle itself. Where the Cost Factor compares a Vehicle with what its class is expected to cost, the Peer Benchmark compares it with what its peers actually cost.
_Avoid_: class average, fleet average, benchmark (alone)

**Downtime**:
Days a Vehicle can't work because it is in maintenance.
_Avoid_: idle time, parada

**Assumptions Catalog**:
Every number the synthetic Fleet and the cost model start from (mileage, consumption, maintenance curves, tax and insurance rates, fuel prices, Discount Rate), each with its source: a public reference, or marked as the author's illustrative estimate. A starting point to tune to the business, never a measurement of it.
_Avoid_: config, parameters, settings

**Class Cost Curve**:
The operating cost a Vehicle Class is expected to have at each year of life, set by the assumptions catalog.
_Avoid_: benchmark, baseline, standard cost

**Cost Factor**:
How a Vehicle's history compares with its Class Cost Curve for one cost component: 1.0 is as expected, 2.0 is twice. Fuel compares liters, not money, so it measures efficiency and not the price paid. It scales the Vehicle's projected costs at every age.
_Avoid_: multiplier, score, index

**Downtime Cost**:
Downtime valued at the daily rate of renting an equivalent Vehicle.
_Avoid_: lost revenue
