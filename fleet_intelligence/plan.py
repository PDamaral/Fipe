"""The Renewal Plan: which Vehicles to renew each year, and the Renewal Capital it takes."""

from __future__ import annotations

from fleet_intelligence import charts, marts
from fleet_intelligence.marts import with_provenance

MAX_PLAN_YEARS = 10  # must match the dbt var plan_horizon_years


@with_provenance
def get_renewal_plan(
    con, first_year: int, last_year: int, capital_cap_per_year: float | None = None
) -> dict:
    """Which Vehicles to renew in each year from `first_year` to `last_year`, and the capital
    each year takes. With a cap, Renewals deferred in an earlier year go first, then the
    year's new Renewal Candidates, biggest savings first within each; one that doesn't fit
    what is left of the year's capital is deferred again (ADR 0009)."""
    snapshot_date = marts.require_planning_year(con, first_year)
    if not first_year <= last_year < first_year + MAX_PLAN_YEARS:
        raise ValueError(f"Plan between 1 and {MAX_PLAN_YEARS} years, first year to last.")
    if capital_cap_per_year is not None and capital_cap_per_year <= 0:
        raise ValueError("The capital cap per year must be positive.")
    _, snapshot_year = marts.fipe_snapshot(con)
    if capital_cap_per_year is None and first_year == snapshot_year + 1:
        return _plan_from_mart(con, first_year, last_year, snapshot_date)

    renewed: set[str] = set()
    deferred_since: dict[str, int] = {}  # plate -> first year it was deferred
    years = []
    deferred: list[dict] = []
    for year in range(first_year, last_year + 1):
        capital_left = capital_cap_per_year
        implements = marts.implement_decisions(con, year)
        candidates = [c for c in marts.renewal_candidates(con, year) if c.plate not in renewed]
        # ADR 0009: Renewals deferred earlier go first (oldest deferral first), then the
        # year's new Renewal Candidates; within each group, biggest savings first. A deferred
        # Defender that is no longer a candidate simply leaves the queue.
        candidates.sort(
            key=lambda c: (
                deferred_since.get(c.plate, year),
                -c.savings_from_renewing,
                c.plate,
            )
        )
        still_candidates = {c.plate for c in candidates}
        deferred_since = {p: y for p, y in deferred_since.items() if p in still_candidates}
        renewals, deferred = [], []
        for candidate in candidates:
            if capital_left is not None and candidate.renewal_capital > capital_left:
                deferred_since.setdefault(candidate.plate, year)
                deferred.append(
                    {
                        "plate": candidate.plate,
                        "vehicle_class": candidate.vehicle_class,
                        "savings_from_renewing": candidate.savings_from_renewing,
                        "capital": candidate.renewal_capital,
                        "deferred_since": deferred_since[candidate.plate],
                    }
                )
                continue
            renewals.append(_renewal(candidate, implements.get(candidate.plate, [])))
            renewed.add(candidate.plate)
            deferred_since.pop(candidate.plate, None)
            if capital_left is not None:
                capital_left -= candidate.renewal_capital
        years.append(
            {
                "year": year,
                "renewals": renewals,
                "total_capital": round(sum(r["capital"] for r in renewals), 2),
                "deferred": deferred,
            }
        )
    return {
        "first_year": first_year,
        "last_year": last_year,
        "capital_cap_per_year": capital_cap_per_year,
        "fipe_snapshot_date": snapshot_date,
        "currency": "BRL",
        "years": years,
        # Still deferred in the last year: renewing them needs more capital or more time.
        "not_renewed_within_horizon": deferred,
        "chart": _capital_chart(years, capital_cap_per_year),
    }


def _plan_from_mart(con, first_year: int, last_year: int, snapshot_date: str) -> dict:
    """The plan without a cap is the tested mart, read as it is (ADR 0009)."""
    renewed_by_year, totals = marts.uncapped_renewal_plan(con, last_year)
    years = []
    for year in range(first_year, last_year + 1):
        plates = renewed_by_year.get(year, [])
        candidates = {c.plate: c for c in marts.renewal_candidates(con, year)}
        implements = marts.implement_decisions(con, year)
        years.append(
            {
                "year": year,
                "renewals": [_renewal(candidates[p], implements.get(p, [])) for p in plates],
                "total_capital": totals[year],
                "deferred": [],
            }
        )
    return {
        "first_year": first_year,
        "last_year": last_year,
        "capital_cap_per_year": None,
        "fipe_snapshot_date": snapshot_date,
        "currency": "BRL",
        "years": years,
        "not_renewed_within_horizon": [],
        "chart": _capital_chart(years, None),
    }


def _capital_chart(years: list[dict], cap: float | None) -> dict:
    return charts.renewal_capital([(y["year"], y["total_capital"]) for y in years], cap)


def _renewal(candidate: marts.RenewalCandidate, implements: list) -> dict:
    return {
        "plate": candidate.plate,
        "vehicle_class": candidate.vehicle_class,
        "savings_from_renewing": candidate.savings_from_renewing,
        "challenger": {
            "fipe_model": candidate.challenger_fipe_model,
            "price": candidate.challenger_price,
        },
        "defender_resale_value": candidate.defender_resale_value,
        "implements": [
            {
                "implement_id": i.implement_id,
                "implement": i.implement,
                "decision": i.decision,
                "capital": i.capital,
            }
            for i in implements
        ],
        "capital": candidate.renewal_capital,
    }
