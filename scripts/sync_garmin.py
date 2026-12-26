#!/usr/bin/env python3
"""Nadi Ved — Garmin Personal API auto sync.

Reads GARMIN_PERSONAL_API_KEY from the environment (GitHub Actions secret).
The key is never printed, logged, or written to disk in this repo.
Writes data/garmin.json with the latest daily summary + Nadi scores.
Spiritual / wellness estimate only — not a medical diagnosis.
"""
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "garmin.json"
IST = timezone(timedelta(hours=5, minutes=30))


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def find_first(obj, keys):
    """Recursively find first non-null numeric value for any of keys."""
    if isinstance(obj, dict):
        for k in keys:
            v = obj.get(k)
            if isinstance(v, (int, float)) and v:
                return float(v)
        for v in obj.values():
            r = find_first(v, keys)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for item in obj:
            r = find_first(item, keys)
            if r is not None:
                return r
    return None


def latest(items):
    if isinstance(items, list) and items:
        return items[-1]
    return items or {}


def analyse(d):
    chandra = round(clamp(
        50 + (15 - d["breathPerMin"]) * 7 + (d["hrvMs"] - 50) * 0.7
        + (55 - d["restingHr"]) * 1.2 + (35 - d["stress"]) * 0.25, 5, 95))
    naadi = round(clamp(
        0.30 * clamp(60 + (d["hrvMs"] - 50) * 2.5, 0, 100)
        + 0.25 * clamp(95 - abs(d["breathPerMin"] - 14) * 6, 0, 100)
        + 0.20 * clamp(100 - (d["restingHr"] - 45) * 3, 0, 100)
        + 0.15 * clamp(100 - d["stress"], 0, 100)
        + 0.10 * d["bodyBattery"], 0, 100))
    recovery = round(clamp(
        0.35 * d["sleepScore"] + 0.30 * d["bodyBattery"]
        + 0.20 * clamp(60 + (d["hrvMs"] - 50) * 2.5, 0, 100)
        + 0.15 * clamp(100 - d["stress"], 0, 100), 0, 100))
    aura = round(clamp(0.45 * naadi + 0.35 * recovery + 0.20 * d["sleepScore"], 0, 100))
    risk = ("High" if d["hrvMs"] < 42 and d["breathPerMin"] > 17 and d["restingHr"] > 60
            else "Watch" if d["hrvMs"] < 48 or d["breathPerMin"] > 16 or d["restingHr"] > 58
            else "Low")
    return {"chandra": chandra, "surya": 100 - chandra,
            "dominant": "Chandra" if chandra >= 55 else "Surya" if chandra <= 45 else "Santulan",
            "naadiScore": naadi, "recovery": recovery, "auraScore": aura, "illnessRisk": risk}


def main():
    api_key = os.environ.get("GARMIN_PERSONAL_API_KEY", "").strip()
    if not api_key:
        print("GARMIN_PERSONAL_API_KEY secret missing hai — sync nahi hua.", file=sys.stderr)
        return 1
    try:
        from garmin_personal_api import GarminPersonalApiClient, PersonalApiAuthenticator
    except ImportError:
        print("garmin-connect-personal-api-python install nahi hai.", file=sys.stderr)
        return 1

    today = datetime.now(IST).date()
    start = today - timedelta(days=13)
    s, e = start.isoformat(), today.isoformat()

    with PersonalApiAuthenticator() as auth:
        token = auth.obtain_token(api_key)
    with GarminPersonalApiClient(token.access_token) as client:
        summaries = client.get_daily_summaries(s, e)
        sleep = client.get_daily_sleep_summaries(s, e)
        hrv = client.get_daily_hrv_summaries(s, e)
        try:
            battery = client.get_daily_body_battery(s, e)
        except Exception:
            battery = []
        try:
            stress = client.get_daily_stress(s, e)
        except Exception:
            stress = []

    day, night, hrv_day = latest(summaries), latest(sleep), latest(hrv)
    d = {
        "hrvMs": find_first(hrv_day, ["lastNightAvg", "weeklyAvg", "hrvValue", "value"]) or 50,
        "breathPerMin": find_first(night, ["averageRespirationValue", "respirationValue",
                                           "avgRespiration", "breathPerMin"]) or 14.0,
        "restingHr": find_first(day, ["restingHeartRate", "restingHr"]) or 55,
        "stress": find_first(day, ["averageStressLevel", "avgStressLevel", "stressLevel"])
                  or find_first(latest(stress), ["value", "stressLevel"]) or 30,
        "bodyBattery": find_first(day, ["bodyBatteryMostRecentValue", "bodyBatteryHighestValue",
                                        "bodyBattery"]) or find_first(latest(battery), ["value"]) or 50,
        "sleepScore": find_first(night, ["sleepScore", "overallScore", "score"]) or 70,
        "sleepMinutes": int((find_first(night, ["sleepTimeSeconds", "totalSleepSeconds"]) or 0) // 60),
        "steps": int(find_first(day, ["totalSteps", "steps"]) or 0),
    }
    scores = analyse(d)
    out = {
        "source": "garmin-personal-api",
        "device": "Garmin Forerunner 165",
        "date": e,
        "syncedAt": datetime.now(IST).isoformat(timespec="minutes"),
        **{k: (round(v, 1) if isinstance(v, float) else v) for k, v in d.items()},
        **scores,
        "note": "Real Garmin sync. Spiritual / wellness estimate only — not a medical diagnosis.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Sync ho gaya: {e} Aura {scores['auraScore']} Naadi {scores['naadiScore']} "
          f"{scores['dominant']} {scores['chandra']}% Risk {scores['illnessRisk']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
