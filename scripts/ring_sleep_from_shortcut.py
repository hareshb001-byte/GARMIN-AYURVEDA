#!/usr/bin/env python3
"""iPhone Shortcut se aaya QRing sleep (Apple Health samples) data/ring-sleep.json me merge karo.

Shortcut GitHub repository_dispatch bhejta hai:
  event_type: ring-sleep
  client_payload: {"samples": [{"value": "Deep", "start": "2026-12-31T01:06:00+05:30",
                                "end": "2026-12-31T02:00:00+05:30"}, ...]}

Ye script GitHub Actions me chalta hai (workflow: .github/workflows/ring-sleep.yml,
jo Haresh ko ek baar khud paste karna hai — Muse GitHub App workflow file push nahi kar sakta).

Rules:
- Sirf aakhri raat ka cluster lo (samples ke beech 3 ghante se bada gap = nayi raat).
- Ek date (wake date) = ek record. Usi date ka purana record sirf naye asli data se badlo.
- Score Apple Health Shortcut se nahi milta -> null. Fake number kabhi nahi.
  (Pehle se score wala record ho aur naya score null ho toh purana score rakho.)
- Garmin data (data/garmin.json) ko haath nahi lagana. Ring main, watch backup.
"""
import json
import os
import sys
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))
DATA_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "ring-sleep.json")

# Apple Health sleep category -> hamara field
CATEGORY = {
    "deep": "deepMin",
    "core": "lightMin",
    "light": "lightMin",
    "rem": "remMin",
    "awake": "awakeMin",
    "asleep": "asleepMin",   # purana generic asleep (stage nahi)
    "in bed": "inBedMin",
    "inbed": "inBedMin",
}


def parse_dt(text):
    text = str(text).strip()
    # Shortcut date format kabhi "31 Dec 2026 at 1:06 AM" jaisa bhi aa sakta hai;
    # guide me ISO format set karwaya jata hai, fir bhi kuch common format try karo.
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M%z",
                "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            dt = datetime.strptime(text.replace("+05:30", "+0530").replace("Z", "+0000"), fmt)
            return dt if dt.tzinfo else dt.replace(tzinfo=IST)
        except ValueError:
            continue
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=IST)


def latest_night(samples):
    """Samples ko time se sort karke aakhri raat ka cluster nikalo."""
    parsed = []
    for s in samples:
        try:
            start, end = parse_dt(s["start"]), parse_dt(s["end"])
        except Exception:
            continue
        if end > start:
            parsed.append({"value": str(s.get("value", "")).strip().lower(),
                           "start": start, "end": end})
    if not parsed:
        return []
    parsed.sort(key=lambda x: x["start"])
    clusters, current, last_end = [], [parsed[0]], parsed[0]["end"]
    for item in parsed[1:]:
        if (item["start"] - last_end).total_seconds() > 3 * 3600:
            clusters.append(current)
            current = []
        current.append(item)
        last_end = max(last_end, item["end"])
    clusters.append(current)
    return clusters[-1]


def build_record(night):
    totals = {"deepMin": 0, "lightMin": 0, "remMin": 0, "awakeMin": 0,
              "asleepMin": 0, "inBedMin": 0}
    seen = set()
    for item in night:
        field = CATEGORY.get(item["value"])
        if not field:
            continue
        minutes = (item["end"] - item["start"]).total_seconds() / 60
        totals[field] += minutes
        seen.add(field)
    # Stage wala data hai toh duration = deep+light+rem; nahi toh generic asleep.
    if seen & {"deepMin", "lightMin", "remMin"}:
        duration = totals["deepMin"] + totals["lightMin"] + totals["remMin"]
    else:
        duration = totals["asleepMin"]
    if duration < 60:  # 1 ghante se kam = asli raat nahi, galat data live mat karo
        return None
    start = min(i["start"] for i in night).astimezone(IST)
    end = max(i["end"] for i in night).astimezone(IST)
    def val(field):
        return round(totals[field]) if field in seen else None
    return {
        "date": end.strftime("%Y-%m-%d"),
        "start": start.strftime("%H:%M"),
        "end": end.strftime("%H:%M"),
        "durationMin": round(duration),
        "deepMin": val("deepMin"),
        "lightMin": val("lightMin"),
        "remMin": val("remMin"),
        "awakeMin": val("awakeMin"),
        "score": None,
    }


def main():
    payload_raw = os.environ.get("RING_PAYLOAD", "") or (sys.argv[1] if len(sys.argv) > 1 else "")
    if not payload_raw:
        print("RING_PAYLOAD khali hai, kuch nahi kiya.")
        return 1
    payload = json.loads(payload_raw)
    samples = payload.get("samples") or []
    record = build_record(latest_night(samples))
    if not record:
        print("Asli raat ka sleep nahi mila (1 ghante se kam / samples khali), purana data safe rakha.")
        return 0

    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)
    records = {r["date"]: r for r in data.get("records", [])}
    old = records.get(record["date"])
    if old and record["score"] is None and old.get("score") is not None:
        record["score"] = old["score"]  # purana asli score mat udao
    records[record["date"]] = record
    data["records"] = [records[d] for d in sorted(records)]
    data["source"] = "QRing via Apple Health (iPhone Shortcut)"
    data["updatedAt"] = datetime.now(IST).strftime("%Y-%m-%dT%H:%M+05:30")
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Ring sleep merge ho gaya: {record['date']} {record['durationMin']} min "
          f"({record['start']}-{record['end']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
