"""The Renewal Plan: which Vehicles to renew each year, and the Renewal Capital it takes."""

from __future__ import annotations

from fleet_intelligence import marts

MAX_PLAN_YEARS = 10


def get_renewal_plan(
    con, first_year: int, last_year: int, capital_cap_per_year: float | None = None
) -> dict:
    """Which Vehicles to renew in each year from `first_year` to `last_year`, and the capital
    each year takes. Each year, that year's Renewal Candidates not renewed earlier are taken
    biggest savings first; with a cap, one that doesn't fit what is left of the year's
    capital is deferred and re-evaluated the next year."""
    snapshot_date = marts.require_planning_year(con, first_year)
    if not first_year <= last_year < first_year + MAX_PLAN_YEARS:
        raise ValueError(f"Plan between 1 and {MAX_PLAN_YEARS} years, first year to last.")
    if capital_cap_per_year is not None and capital_cap_per_year <= 0:
        raise ValueError("The capital cap per year must be positive.")

    renewed: set[str] = set()
    years = []
    deferred: list[dict] = []
    for year in range(first_year, last_year + 1):
        capital_left = capital_cap_per_year
        implements = marts.implement_decisions(con, year)
        renewals, deferred = [], []
        for candidate in marts.renewal_candidates(con, year):
            if candidate.plate in renewed:
                continue
            if capital_left is not None and candidate.renewal_capital > capital_left:
                deferred.append(
                    {
                        "plate": candidate.plate,
                        "vehicle_class": candidate.vehicle_class,
                        "savings_from_renewing": candidate.savings_from_renewing,
                        "capital": candidate.renewal_capital,
                    }
                )
                continue
            renewals.append(_renewal(candidate, implements.get(candidate.plate, [])))
            renewed.add(candidate.plate)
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
    }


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
