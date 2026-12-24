"""Operational Events: the only data the agent may write (ADR 0005).

Two steps: a preview validates an event and returns a preview id; recording takes only a
previewed event, validates it again and appends it. Nothing is ever edited or deleted: a
mistake is fixed by recording a correcting event that references the original, which then
stops counting. Events reach the metrics on the next pipeline run.
"""

from __future__ import annotations

import datetime as dt
import json
import uuid
from zoneinfo import ZoneInfo

from fleet_intelligence.marts import with_provenance

SAO_PAULO = ZoneInfo("America/Sao_Paulo")
EVENT_TYPES = ("maintenance", "refuelling", "odometer_reading")
MAINTENANCE_KINDS = ("preventive", "corrective")
FIELDS = {
    "maintenance": ("kind", "cost", "downtime_days"),
    "refuelling": ("liters", "cost", "odometer_km"),
    "odometer_reading": ("odometer_km",),
}
AMOUNTS = ("cost", "downtime_days", "liters", "odometer_km")
EVENT_COLUMNS = (
    "event_id", "recorded_at", "type", "plate", "date", "kind", "cost", "downtime_days",
    "liters", "odometer_km", "note", "corrects_event_id",
)
NEXT_RUN = "It will be reflected in the metrics after the next pipeline run."
# An event counts until a later event corrects it. For queries aliasing the event as e.
IN_EFFECT = (
    "not exists (select 1 from operational_events c where c.corrects_event_id = e.event_id)"
)


def ensure_tables(con) -> None:
    """Create the event store if it doesn't exist. Building the warehouse never drops it."""
    con.execute(
        """
        create table if not exists operational_events (
            event_id varchar primary key,
            recorded_at timestamp not null,
            type varchar not null,
            plate varchar not null,
            date date not null,
            kind varchar,
            cost double,
            downtime_days double,
            liters double,
            odometer_km double,
            note varchar,
            corrects_event_id varchar
        )
        """
    )
    con.execute(
        """
        create table if not exists operational_event_previews (
            preview_id varchar primary key,
            created_at timestamp not null,
            event json not null,
            recorded_event_id varchar
        )
        """
    )


@with_provenance
def preview_operational_event(con, event: dict, today: dt.date | None = None) -> dict:
    """Normalize and validate an Operational Event without recording it. A valid event gets
    a preview id, which `record_operational_event` needs."""
    ensure_tables(con)
    today = today or dt.datetime.now(SAO_PAULO).date()
    normalized, problems = _normalize(event)
    if not problems:
        problems = _validate(con, normalized, today)
    if problems:
        return {"valid": False, "event": normalized, "problems": problems}
    preview_id = str(uuid.uuid4())
    con.execute(
        "insert into operational_event_previews values (?, ?, ?, null)",
        [preview_id, dt.datetime.now(SAO_PAULO).replace(tzinfo=None), json.dumps(normalized)],
    )
    return {
        "valid": True,
        "preview_id": preview_id,
        "event": normalized,
        "problems": [],
        "next_step": "Show this to the Fleet Manager; record it only after they confirm.",
    }


@with_provenance
def record_operational_event(con, preview_id: str, today: dt.date | None = None) -> dict:
    """Append a previewed Operational Event, after validating it again."""
    ensure_tables(con)
    today = today or dt.datetime.now(SAO_PAULO).date()
    row = con.execute(
        "select event, recorded_event_id from operational_event_previews where preview_id = ?",
        [preview_id],
    ).fetchone()
    if row is None:
        return _rejected("Unknown preview: preview the event first.")
    if row[1] is not None:
        return _rejected(f"This preview was already recorded as event {row[1]}.")
    event = json.loads(row[0])
    problems = _validate(con, event, today)
    if problems:
        return _rejected("The event is no longer valid: " + " ".join(problems))

    event_id = str(uuid.uuid4())
    now = dt.datetime.now(SAO_PAULO).replace(tzinfo=None)
    values = {**{c: None for c in EVENT_COLUMNS}, **event, "event_id": event_id, "recorded_at": now}
    con.execute("begin")
    try:
        con.execute(
            f"insert into operational_events ({', '.join(EVENT_COLUMNS)}) "
            f"values ({', '.join('?' * len(EVENT_COLUMNS))})",
            [values[c] for c in EVENT_COLUMNS],
        )
        con.execute(
            "update operational_event_previews set recorded_event_id = ? where preview_id = ?",
            [event_id, preview_id],
        )
        con.commit()
    except Exception:
        con.rollback()
        raise
    return {"recorded": True, "event_id": event_id, "event": event, "message": f"Recorded. {NEXT_RUN}"}


@with_provenance
def list_operational_events(con, plate: str) -> dict:
    """Every Operational Event recorded for a Vehicle, oldest first, including those a later
    correction replaced (marked as such). Read-only: building the warehouse creates the
    event store, so it is always there to read."""
    plate = plate.strip().upper()
    rows = con.execute(
        f"""
        select {', '.join(EVENT_COLUMNS)},
               not ({IN_EFFECT}) as corrected
        from operational_events as e
        where plate = ?
        order by recorded_at, event_id
        """,
        [plate],
    ).fetchall()
    events = []
    for row in rows:
        record = dict(zip((*EVENT_COLUMNS, "corrected"), row, strict=True))
        record["date"] = str(record["date"])
        record["recorded_at"] = str(record["recorded_at"])
        events.append({k: v for k, v in record.items() if v is not None})
    return {"plate": plate, "events": events}


def _rejected(reason: str) -> dict:
    return {"recorded": False, "reason": reason}


def _normalize(event: dict) -> tuple[dict, list[str]]:
    problems = []
    event_type = str(event.get("type", "")).strip().lower()
    if event_type not in EVENT_TYPES:
        return dict(event), [f"Type must be one of {', '.join(EVENT_TYPES)}."]
    normalized: dict = {"type": event_type, "plate": str(event.get("plate", "")).strip().upper()}
    try:
        normalized["date"] = dt.date.fromisoformat(str(event.get("date"))).isoformat()
    except ValueError:
        problems.append("Date must be a day in YYYY-MM-DD format.")
        normalized["date"] = event.get("date")
    for field in FIELDS[event_type]:
        value = event.get(field)
        if value is None:
            problems.append(f"{field} is required for a {event_type}.")
        elif field == "kind":
            value = str(value).strip().lower()
            if value not in MAINTENANCE_KINDS:
                problems.append(f"kind must be {' or '.join(MAINTENANCE_KINDS)}.")
            normalized[field] = value
        else:
            try:
                normalized[field] = float(value)
            except (TypeError, ValueError):
                problems.append(f"{field} must be a number.")
    if event.get("note"):
        normalized["note"] = str(event["note"]).strip()
    if event.get("corrects_event_id"):
        normalized["corrects_event_id"] = str(event["corrects_event_id"]).strip()
    unknown = set(event) - {"type", "plate", "date", "note", "corrects_event_id", *FIELDS[event_type]}
    if unknown:
        problems.append(f"Not part of a {event_type}: {', '.join(sorted(unknown))}.")
    return normalized, problems


def _validate(con, event: dict, today: dt.date) -> list[str]:
    problems = []
    vehicle = con.execute(
        "select ano_modelo from fleet_vehicles where plate = ?", [event["plate"]]
    ).fetchone()
    if vehicle is None:
        return [f"No Vehicle with plate {event['plate']} in the Fleet."]
    date = dt.date.fromisoformat(event["date"])
    if date > today:
        problems.append(f"The date {date} is in the future.")
    if date.year < int(vehicle[0]):
        problems.append(f"The date {date} is before the Vehicle's model year {vehicle[0]}.")
    for field in AMOUNTS:
        if field in event and event[field] < 0:
            problems.append(f"{field} can't be negative.")

    corrected = None
    if "corrects_event_id" in event:
        corrected = con.execute(
            "select plate, type from operational_events where event_id = ?",
            [event["corrects_event_id"]],
        ).fetchone()
        if corrected is None:
            problems.append(f"No Operational Event {event['corrects_event_id']} to correct.")
        elif corrected != (event["plate"], event["type"]):
            problems.append("A correction must be for the same Vehicle and type of event.")
        elif _is_corrected(con, event["corrects_event_id"]):
            problems.append(
                f"Event {event['corrects_event_id']} was already corrected: correct the "
                "latest correction instead."
            )

    if "odometer_km" in event:
        problems += _check_odometer(con, event, date)
    return problems


def _is_corrected(con, event_id: str) -> bool:
    (in_effect,) = con.execute(
        f"select {IN_EFFECT} from operational_events as e where event_id = ?", [event_id]
    ).fetchone()
    return not in_effect


def _check_odometer(con, event: dict, date: dt.date) -> list[str]:
    """The odometer never goes backwards: against the Vehicle's history and its events still
    in effect (the one being corrected no longer counts)."""
    replaced = event.get("corrects_event_id")
    readings = con.execute(
        f"""
        select date, odometer_km from operational_events as e
        where plate = ? and odometer_km is not null and {IN_EFFECT}
          and event_id is distinct from ?
        union all
        select last_day(cast(month || '-01' as date)), odometer_km
        from vehicle_monthly_history
        where plate = ? and odometer_km is not null
        """,
        [event["plate"], replaced, event["plate"]],
    ).fetchall()
    km = event["odometer_km"]
    earlier = [r for d, r in readings if d <= date and r > km]
    later = [r for d, r in readings if d >= date and r < km]
    if earlier:
        return [f"The odometer can't go backwards: {max(earlier):,.0f} km was already read on or before {date}."]
    if later:
        return [f"The odometer can't go backwards: {min(later):,.0f} km was read on or after {date}."]
    return []
