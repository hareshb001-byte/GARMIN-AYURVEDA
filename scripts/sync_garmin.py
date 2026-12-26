#!/usr/bin/env python3
"""NADI VED — Garmin Personal API auto sync.

Ancient Wisdom · Modern Intelligence.
Rule: NEVER fake. Jo Garmin se nahi mila woh null rahega aur page
"Data unavailable" dikhayegi. Scores tabhi bante hain jab unke
measured inputs maujood hon. History isi file (data/garmin.json)
mein din-ba-din jama hoti hai — 7/30/90 baseline aur anomaly
usi asli history se bante hain, pehle "baseline ban raha hai".

Key sirf GARMIN_PERSONAL_API_KEY env (GitHub secret) se aati hai;
kabhi print/log/write nahi hoti.
"""
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import mean, pstdev

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "garmin.json"
IST = timezone(timedelta(hours=5, minutes=30))
MEASURED = ["hrvMs", "breathPerMin", "restingHr", "stress",
            "bodyBattery", "sleepScore", "sleepMinutes", "steps"]


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def find_first(obj, keys):
    """Pehla numeric value; na mile toh None (fake default kabhi nahi)."""
    if isinstance(obj, dict):
        for k in keys:
            v = obj.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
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
    """Scores sirf tab, jab saare zaroori measured inputs hon."""
    need = ["hrvMs", "breathPerMin", "restingHr", "stress", "bodyBattery", "sleepScore"]
    if any(d.get(k) is None for k in need):
        return {"chandra": None, "surya": None, "dominant": None,
                "naadiScore": None, "recovery": None, "auraScore": None,
                "illnessRisk": None}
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
            "naadiScore": naadi, "recovery": recovery, "auraScore": aura,
            "illnessRisk": risk}


def merge_history(prev, today_iso, entry):
    """Purani history + aaj ka entry (aaj dobara sync ho toh replace)."""
    hist = []
    if isinstance(prev, dict) and isinstance(prev.get("history"), list):
        hist = [h for h in prev["history"] if isinstance(h, dict) and h.get("date")]
    elif isinstance(prev, dict) and prev.get("date") and prev.get("date") != today_iso:
        # Pehli baar: pichhla din history mein le lo (asli measured hi)
        hist = [{"date": prev["date"],
                 **{k: prev.get(k) for k in MEASURED + ["recovery", "auraScore", "naadiScore"]}}]
    hist = [h for h in hist if h["date"] != today_iso]
    hist.append(entry)
    hist.sort(key=lambda h: h["date"])
    return hist[-120:]  # 90 din baseline ke liye kaafi se zyada


def baselines(history, today_iso):
    """7/30/90 din baseline + anomaly — sirf asli history se."""
    today = date.fromisoformat(today_iso)
    out = {}
    for days in (7, 30, 90):
        window = [h for h in history
                  if 0 < (today - date.fromisoformat(h["date"])).days <= days]
        base = {"daysCollected": len(window), "daysNeeded": days, "ready": len(window) >= days}
        if base["ready"]:
            for k in ("hrvMs", "breathPerMin", "restingHr", "sleepScore", "recovery", "auraScore"):
                vals = [h[k] for h in window if isinstance(h.get(k), (int, float))]
                base[k] = round(mean(vals), 1) if vals else None
        out[str(days)] = base
    # Anomaly: aaj vs pichhle 7 din (kam se kam 7 din history chahiye)
    anomaly = {"ready": False, "flags": []}
    prev7 = [h for h in history if 0 < (today - date.fromisoformat(h["date"])).days <= 7]
    today_entry = next((h for h in history if h["date"] == today_iso), None)
    if len(prev7) >= 7 and today_entry:
        anomaly["ready"] = True
        checks = [("hrvMs", "HRV", -1), ("breathPerMin", "Saans rate", 1),
                  ("restingHr", "Resting heart rate", 1), ("sleepScore", "Sleep score", -1)]
        for key, label, bad_dir in checks:
            vals = [h[key] for h in prev7 if isinstance(h.get(key), (int, float))]
            cur = today_entry.get(key)
            if len(vals) >= 7 and isinstance(cur, (int, float)):
                mu, sd = mean(vals), pstdev(vals) or 1.0
                z = (cur - mu) / sd
                if z * bad_dir >= 1.5:
                    anomaly["flags"].append(
                        f"{label} aaj {cur:g} hai, 7-din average {mu:.1f} se "
                        f"{'neeche' if cur < mu else 'upar'} — dhyaan do")
    out["anomaly"] = anomaly
    return out


def build_output(prev, measured, today_iso, synced_at):
    scores = analyse(measured)
    entry = {"date": today_iso,
             **{k: measured.get(k) for k in MEASURED},
             "recovery": scores["recovery"], "auraScore": scores["auraScore"],
             "naadiScore": scores["naadiScore"]}
    history = merge_history(prev, today_iso, entry)
    return {
        "source": "garmin-personal-api",
        "device": "Garmin Forerunner 165",
        "date": today_iso,
        "syncedAt": synced_at,
        **{k: (round(v, 1) if isinstance(v, float) else v) for k, v in measured.items()},
        **scores,
        "history": history,
        "baselines": baselines(history, today_iso),
        "note": "Measured = Garmin sensor data. Aura/Naadi/Chandra-Surya = "
                "traditional interpretation, medical diagnosis nahi. "
                "Jo data nahi mila woh null hai — fake number kabhi nahi.",
    }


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
    sleep_secs = find_first(night, ["sleepTimeSeconds", "totalSleepSeconds"])
    measured = {
        "hrvMs": find_first(hrv_day, ["lastNightAvg", "weeklyAvg", "hrvValue", "value"]),
        "breathPerMin": find_first(night, ["averageRespirationValue", "respirationValue",
                                           "avgRespiration", "breathPerMin"]),
        "restingHr": find_first(day, ["restingHeartRate", "restingHr"]),
        "stress": find_first(day, ["averageStressLevel", "avgStressLevel", "stressLevel"])
                  or find_first(latest(stress), ["value", "stressLevel"]),
        "bodyBattery": find_first(day, ["bodyBatteryMostRecentValue", "bodyBatteryHighestValue",
                                        "bodyBattery"]) or find_first(latest(battery), ["value"]),
        "sleepScore": find_first(night, ["sleepScore", "overallScore", "score"]),
        "sleepMinutes": int(sleep_secs // 60) if sleep_secs else None,
        "steps": (lambda v: int(v) if v is not None else None)(
            find_first(day, ["totalSteps", "steps"])),
    }
    prev = None
    if OUT.exists():
        try:
            prev = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:
            prev = None
    out = build_output(prev, measured, e,
                       datetime.now(IST).isoformat(timespec="minutes"))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Sync ho gaya: {e} Aura {out['auraScore']} Naadi {out['naadiScore']} "
          f"{out['dominant']} {out['chandra']}% Risk {out['illnessRisk']} "
          f"History {len(out['history'])} din")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
