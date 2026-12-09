from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

ALLOWED_LINE_SOURCES = {"prizepicks", "underdog", "sportsbook"}
MIN_EDGE = {"points": 1.5, "rebounds": 1.0, "assists": 1.0}
MIN_CONFIDENCE = 0.55
STDEV_RATIO = {"points": 0.28, "rebounds": 0.38, "assists": 0.42}
MIN_STDEV = {"points": 3.0, "rebounds": 1.6, "assists": 1.3}
OUT = {"OUT", "DOUBTFUL", "DNP", "INACTIVE", "SUSPENDED"}
LOCK_MINUTES = 15
MAX_AVAILABILITY_AGE_MINUTES = 75


def _dt(value):
    if isinstance(value, datetime):
        parsed = value
    else:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def stdev_for(stat, projection, historical=None):
    if historical is not None and math.isfinite(float(historical)) and float(historical) > 0:
        return float(historical)
    return max(MIN_STDEV[stat], float(projection) * STDEV_RATIO[stat])


def confidence_vs_line(stat, side, projection, line, historical_stdev=None):
    sd = stdev_for(stat, projection, historical_stdev)
    p_over = 1 - 0.5 * (1 + math.erf((float(line) - float(projection)) / sd / math.sqrt(2)))
    return round(p_over if side.upper() == "OVER" else 1 - p_over, 3)


def edge_for(side, projection, line):
    raw = float(projection) - float(line)
    return round(raw if side.upper() == "OVER" else -raw, 2)


def validate_line(line_row, tipoff):
    reasons = []
    if line_row is None or line_row.get("line") is None:
        return False, ["NO_REAL_LINE"]
    source = str(line_row.get("book") or "").lower()
    if source not in ALLOWED_LINE_SOURCES:
        reasons.append(f"SYNTHETIC_OR_UNKNOWN_SOURCE:{source or 'missing'}")
    captured = line_row.get("recorded_at")
    if not captured:
        reasons.append("NO_LINE_TIMESTAMP")
    elif _dt(captured) >= _dt(tipoff):
        reasons.append("LINE_CAPTURED_AFTER_TIP")
    return not reasons, reasons


def validate_availability(row, tipoff):
    if not row or not row.get("checked_at"):
        return False, False, ["NO_AVAILABILITY_CHECK"]
    status = str(row.get("status") or "").upper()
    if status in OUT:
        return False, False, [f"STATUS_{status}"]
    age = (_dt(tipoff) - _dt(row["checked_at"])).total_seconds() / 60
    if age < 0 or age > MAX_AVAILABILITY_AGE_MINUTES:
        return False, False, ["AVAILABILITY_CHECK_STALE"]
    top4 = status not in {"QUESTIONABLE", "GTD"}
    return True, top4, ([] if top4 else ["QUESTIONABLE_NOT_TOP4"])


def before_lock(tipoff, now=None):
    now = _dt(now or datetime.now(timezone.utc))
    tip = _dt(tipoff)
    return now < tip - timedelta(minutes=LOCK_MINUTES)


def evaluate(stat, projection, line_row, availability, tipoff, historical_stdev=None, now=None):
    line_ok, reasons = validate_line(line_row, tipoff)
    available, top4, availability_reasons = validate_availability(availability, tipoff)
    reasons.extend(availability_reasons)
    if not before_lock(tipoff, now):
        reasons.append("AFTER_LOCK")
    side = edge = confidence = None
    if line_ok:
        line = float(line_row["line"])
        side = "OVER" if float(projection) >= line else "UNDER"
        edge = edge_for(side, projection, line)
        confidence = confidence_vs_line(stat, side, projection, line, historical_stdev)
        if edge < MIN_EDGE[stat]:
            reasons.append(f"EDGE_TOO_SMALL:{edge}<{MIN_EDGE[stat]}")
        if confidence < MIN_CONFIDENCE:
            reasons.append(f"LOW_CONFIDENCE:{confidence}")
    publishable = line_ok and available and not reasons
    return {"publishable": publishable, "top4_eligible": publishable and top4,
            "side": side, "edge": edge, "confidence": confidence, "reasons": reasons}
