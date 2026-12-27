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
from statistics import mean, median, pstdev

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "garmin.json"
IST = timezone(timedelta(hours=5, minutes=30))
MEASURED = ["hrvMs", "breathPerMin", "restingHr", "stress",
            "bodyBattery", "sleepScore", "sleepMinutes", "steps"]
EXTRA_MEASURED = ["spo2", "hrvBaselineLow", "hrvBaselineUpper",
                  "sleepStart", "sleepEnd", "sleepStartMin", "sleepEndMin",
                  "deepSleepMin", "lightSleepMin", "remSleepMin", "awakeMin",
                  "sleepStageTotalMin", "sleepStageCoveragePct", "sleepStageQuality"]
ACTIVITY_DAILY = ["activeCalories", "moderateIntensityMinutes",
                  "vigorousIntensityMinutes", "intensityMinutes",
                  "dailyDistanceKm", "floorsAscended"]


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


def at_path(obj, *keys):
    """Sirf named nested path padho — galat component score uthne se bache."""
    cur = obj
    for k in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return float(cur) if isinstance(cur, (int, float)) and not isinstance(cur, bool) else None


def valid(v, lo, hi):
    """Impossible sensor/API value ko measured sach mat mano."""
    return v if v is not None and lo <= v <= hi else None


def unwrap(items):
    """Garmin Personal API kabhi list, kabhi {data:[...]} deta hai.

    Wrapper na khule toh daily summary/HRV history se gayab ho jata hai
    aur sirf sleep record bachta hai — 27 Dec wala data bug yahi tha.
    """
    if isinstance(items, list):
        return items
    if isinstance(items, dict):
        for k in ("data", "items", "results", "summaries", "dailySummaries",
                  "hrvSummaries", "sleepSummaries", "dailySleepSummaries"):
            if isinstance(items.get(k), list):
                return items[k]
        return [items] if items else []
    return []


def latest(items):
    rows = unwrap(items)
    return rows[-1] if rows else {}


DATE_KEYS = ["calendarDate", "date", "summaryDate", "dayDate", "startDate", "localDate"]


def entry_date(obj):
    """API item ki asli calendar date; nested dailySleepDTO bhi dekho."""
    if isinstance(obj, list):
        for item in obj:
            d = entry_date(item)
            if d:
                return d
        return None
    if not isinstance(obj, dict):
        return None
    for k in DATE_KEYS:
        v = obj.get(k)
        if isinstance(v, str) and len(v) >= 10:
            try:
                return date.fromisoformat(v[:10]).isoformat()
            except ValueError:
                pass
    # Sleep/HRV payloads date ko nested DTO mein rakh sakte hain.
    for k in ("dailySleepDTO", "sleepDTO", "hrvSummary", "summary"):
        d = entry_date(obj.get(k))
        if d:
            return d
    return None


def _richness(obj):
    if isinstance(obj, dict):
        return sum(_richness(v) for v in obj.values())
    if isinstance(obj, list):
        return sum(_richness(v) for v in obj)
    return 1 if obj is not None else 0


def by_date(items):
    """Ek date par kai record aaye toh sabse poora rakho, aakhri wala nahi."""
    out = {}
    for it in unwrap(items):
        d = entry_date(it)
        if d and (d not in out or _richness(it) > _richness(out[d])):
            out[d] = it
    return out


def is_legacy_default(entry):
    """Pehle script (27 Dec 04:42) ke default number asli data nahi the.

    Woh script data na mile toh HRV 50, saans 14, dil 55, stress 30,
    battery 50, sleep 70 bhar deta tha aur sleepMinutes/steps 0 rakhta
    tha. Naya script in dono ko kabhi 0 nahi likhta (null likhta hai),
    isliye dono 0 wala saved record purana default-filled hai — use
    history/top mein kabhi wapas mat lao.
    """
    if not isinstance(entry, dict):
        return False
    if entry.get("sleepMinutes") == 0 and entry.get("steps") == 0:
        return True
    # Baad ke fix ne 0 ko null kar diya tha, isliye default signature bhi dekho:
    # chhah ke chhah number bilkul default + neend samay/steps/stages gayab.
    defaults = {"hrvMs": 50, "breathPerMin": 14, "restingHr": 55,
                "stress": 30, "bodyBattery": 50, "sleepScore": 70}
    return (all(entry.get(k) == v for k, v in defaults.items())
            and entry.get("sleepMinutes") is None and entry.get("steps") is None
            and entry.get("sleepStart") is None and entry.get("deepSleepMin") is None)


def _clock(dto, local_key, gmt_key):
    """Garmin sleep timestamp -> IST wall-clock (HH:MM, minute-of-day).

    Local timestamp epoch mein local wall time hota hai (UTC jaise padho);
    GMT timestamp ko IST mein badlo. Na mile toh (None, None) — fake nahi.
    """
    for key, tz in ((local_key, timezone.utc), (gmt_key, IST)):
        v = at_path(dto, key)
        if v and v > 1e11:  # epoch ms
            t = datetime.fromtimestamp(v / 1000, tz)
            return t.strftime("%H:%M"), t.hour * 60 + t.minute
        if v and v > 1e8:  # epoch s (kabhi-kabhi)
            t = datetime.fromtimestamp(v, tz)
            return t.strftime("%H:%M"), t.hour * 60 + t.minute
    return None, None



def _stage_minutes(dto, night):
    """Garmin sleep stages explicit fields se; missing stage null, fake zero nahi.

    Kuch payloads mein seconds, kuch mein minutes field aata hai. Dono ko
    alag-alag pehchano taaki minute ko second samajh kar data kharab na ho.
    """
    specs = {
        "deepSleepMin": ("deepSleepSeconds", "deepSleepDurationInSeconds", "deepSleepMinutes"),
        "lightSleepMin": ("lightSleepSeconds", "lightSleepDurationInSeconds", "lightSleepMinutes"),
        "remSleepMin": ("remSleepSeconds", "remSleepDurationInSeconds", "remSleepMinutes"),
        "awakeMin": ("awakeSleepSeconds", "awakeDurationInSeconds", "awakeSleepMinutes", "awakeMinutes"),
    }
    out = {}
    for field, keys in specs.items():
        value = None
        for src in (dto, night):
            for key in keys:
                raw = at_path(src, key)
                if raw is None:
                    continue
                minutes = raw if key.endswith("Minutes") else raw / 60
                if 0 <= minutes <= 24 * 60:
                    value = int(round(minutes))
                    break
            if value is not None:
                break
        out[field] = value
    core = [out[k] for k in ("deepSleepMin", "lightSleepMin", "remSleepMin")]
    out["sleepStageTotalMin"] = sum(core) if all(v is not None for v in core) and sum(core) > 0 else None
    return out


def _percentile(vals, q):
    vals = sorted(vals)
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    pos = (len(vals) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (pos - lo)


def hrv_usual_range(prior, current, day_date=None):
    """Personal HRV usual range: pichhle 28 din ka beech wala 50% (IQR).

    Aaj ka din range banane mein shamil nahi hota. 3 din se provisional,
    7 din se pakka, 14 din se high confidence. Range na bane toh None.
    """
    rows = prior or []
    if day_date:
        ref = date.fromisoformat(day_date)
        rows = [h for h in rows if h.get("date")
                and 0 < (ref - date.fromisoformat(str(h["date"])[:10])).days <= 28]
    vals = [float(h["hrvMs"]) for h in rows
            if isinstance(h.get("hrvMs"), (int, float)) and 5 <= h["hrvMs"] <= 300]
    if len(vals) < 3 or current is None:
        return None
    low, high, med = _percentile(vals, .25), _percentile(vals, .75), median(vals)
    status = "range ke andar" if low <= current <= high else "usual se kam" if current < low else "usual se zyada"
    return {"low": round(low, 1), "high": round(high, 1), "median": round(med, 1),
            "days": len(vals), "status": status,
            "confidence": "High" if len(vals) >= 14 else "Pakka" if len(vals) >= 7 else "Provisional",
            "method": "Pichhle dinon ka beech wala 50% (25th–75th percentile); aaj shamil nahi"}


def measured_for(day, night, hrv_day, battery_item, stress_item, steps_item=None):
    """Explicit Garmin fields only; weekly/highest/component values are not today."""
    dto = night.get("dailySleepDTO") if isinstance(night, dict) else None
    dto = dto if isinstance(dto, dict) else (night if isinstance(night, dict) else {})
    stages = _stage_minutes(dto, night)
    sleep_secs = at_path(dto, "sleepTimeSeconds")
    if not sleep_secs and stages["sleepStageTotalMin"]:
        sleep_secs = stages["sleepStageTotalMin"] * 60
    sleep_minutes = int(round(sleep_secs / 60)) if sleep_secs and 30 * 60 <= sleep_secs <= 24 * 3600 else None
    stage_coverage = None
    stage_quality = "Data unavailable"
    if stages["sleepStageTotalMin"] and sleep_minutes:
        stage_coverage = round(stages["sleepStageTotalMin"] / sleep_minutes * 100, 1)
        stage_quality = ("Pakka" if 90 <= stage_coverage <= 110 else
                         "Theek" if 75 <= stage_coverage <= 125 else "Adhura — Garmin stage total sleep time se mel nahi khata")
    elif stages["sleepStageTotalMin"]:
        stage_quality = "Stages mile, kul neend samay unavailable"
    sleep_score = at_path(dto, "sleepScores", "overall", "value")
    if sleep_score is None:
        sleep_score = at_path(night, "sleepScores", "overall", "value")
    if sleep_score is None:
        sleep_score = at_path(dto, "sleepScore")
    # Saans sirf neend wali — waking respiration alag metric hai, mix nahi.
    respiration = at_path(dto, "averageRespirationValue")
    if respiration is None:
        respiration = at_path(night, "averageRespirationValue")
    # Daily summaries v2 grouped/nested hai: movement.steps.value,
    # heartRate.restingValue, stress.avgLevel, intensityMinutes.moderate.
    # Purana code sirf flat totalSteps/restingHeartRate padhta tha, isliye
    # steps/HR/stress hamesha null rahe (27 Dec diagnosis).
    stress = at_path(day, "averageStressLevel")
    if stress is None:
        stress = at_path(day, "stress", "avgLevel")
    if stress is None:
        stress = at_path(stress_item, "averageStressLevel")
    if stress is None:
        stress = at_path(stress_item, "overallStressLevel")
    battery = at_path(day, "bodyBatteryMostRecentValue")
    if battery is None:
        battery = at_path(battery_item, "bodyBatteryMostRecentValue")
    if battery is None and isinstance(battery_item, dict):
        # Body Battery report ka time-series: aakhri [time, level] hi
        # sabse recent asli level hai; din ka max current nahi hota.
        vals = battery_item.get("bodyBatteryValuesArray")
        if isinstance(vals, list):
            for row in reversed(vals):
                if (isinstance(row, (list, tuple)) and len(row) >= 2
                        and isinstance(row[1], (int, float))
                        and not isinstance(row[1], bool)):
                    battery = float(row[1])
                    break
    steps = at_path(day, "totalSteps")
    if steps is None:
        steps = at_path(day, "movement", "steps", "value")
    if steps is None:
        steps = at_path(steps_item, "totalSteps")
    # HRV: last-night only. weeklyAvg is baseline, aaj ka HRV nahi.
    hrv = at_path(hrv_day, "lastNightAvg")
    if hrv is None:
        hrv = at_path(hrv_day, "hrvSummary", "lastNightAvg")
    sleep_start, sleep_start_min = _clock(dto, "sleepStartTimestampLocal", "sleepStartTimestampGMT")
    sleep_end, sleep_end_min = _clock(dto, "sleepEndTimestampLocal", "sleepEndTimestampGMT")
    spo2 = at_path(dto, "averageSpO2Value")
    if spo2 is None:
        spo2 = at_path(dto, "avgSleepSpO2")
    if spo2 is None:
        spo2 = at_path(day, "averageSpo2")
    _mod = valid(at_path(day, "moderateIntensityMinutes")
                 if at_path(day, "moderateIntensityMinutes") is not None
                 else at_path(day, "intensityMinutes", "moderate"), 0, 1440)
    _vig = valid(at_path(day, "vigorousIntensityMinutes")
                 if at_path(day, "vigorousIntensityMinutes") is not None
                 else at_path(day, "intensityMinutes", "vigorous"), 0, 1440)
    _intensity = (_mod or 0) + 2 * (_vig or 0) if (_mod is not None or _vig is not None) else None
    return {
        "hrvMs": valid(hrv, 5, 300),
        "breathPerMin": valid(respiration, 4, 40),
        "restingHr": valid(at_path(day, "restingHeartRate")
                           if at_path(day, "restingHeartRate") is not None
                           else at_path(day, "heartRate", "restingValue")
                           if at_path(day, "heartRate", "restingValue") is not None
                           else at_path(night, "restingHeartRate"), 25, 130),
        "stress": valid(stress, 0, 100),
        "bodyBattery": valid(battery, 0, 100),
        "sleepScore": valid(sleep_score, 0, 100),
        "sleepMinutes": sleep_minutes,
        # 0 steps adhura/no-wear data ho sakta hai — unavailable hi sach hai
        "steps": int(steps) if steps and 0 < steps <= 200000 else None,
        "sleepStart": sleep_start, "sleepEnd": sleep_end,
        "sleepStartMin": sleep_start_min, "sleepEndMin": sleep_end_min,
        "spo2": valid(spo2, 50, 100),
        # Neend ke stages — explicit Garmin fields, coverage quality ke saath
        **stages,
        "sleepStageCoveragePct": stage_coverage,
        "sleepStageQuality": stage_quality,
        "hrvBaselineLow": valid(at_path(hrv_day, "baseline", "balancedLow")
                                if at_path(hrv_day, "baseline", "balancedLow") is not None
                                else at_path(hrv_day, "hrvSummary", "baseline", "balancedLow"), 5, 300),
        "hrvBaselineUpper": valid(at_path(hrv_day, "baseline", "balancedUpper")
                                  if at_path(hrv_day, "baseline", "balancedUpper") is not None
                                  else at_path(hrv_day, "hrvSummary", "baseline", "balancedUpper"), 5, 300),
        # Activity daily summary — Garmin summary ke explicit fields only
        "activeCalories": valid(at_path(day, "activeKilocalories")
                                if at_path(day, "activeKilocalories") is not None
                                else at_path(day, "wellnessActiveKilocalories"), 0, 10000),
        "moderateIntensityMinutes": _mod,
        "vigorousIntensityMinutes": _vig,
        "intensityMinutes": _intensity,
        "dailyDistanceKm": (lambda v: round(v / 1000, 2) if v and 0 < v <= 300000 else None)(
            at_path(day, "totalDistanceMeters")
            if at_path(day, "totalDistanceMeters") is not None
            else at_path(steps_item, "totalDistance")),
        "floorsAscended": valid(at_path(day, "floorsAscended"), 0, 1000),
    }

def _prior_median(prior, key, day_date=None, days=14):
    rows = prior or []
    if day_date:
        ref = date.fromisoformat(day_date)
        rows = [h for h in rows if h.get("date")
                and 0 < (ref - date.fromisoformat(str(h["date"])[:10])).days <= days]
    vals = [h[key] for h in rows
            if isinstance(h.get(key), (int, float)) and h[key] > 0]
    return (median(vals), len(vals)) if vals else (None, 0)


def analyse(d, prior=None, day_date=None):
    """Health score personal baseline se; baseline kam ho toh confidence kam.

    Recovery measured health signals se banta hai. Aura/Naadi/Chandra/Dosha
    traditional interpretation hain aur health score se alag label hote hain.
    """
    need = ["hrvMs", "breathPerMin", "restingHr", "stress", "bodyBattery", "sleepScore"]
    missing = [k for k in need if d.get(k) is None]
    if missing:
        return {"chandra": None, "surya": None, "dominant": None,
                "naadiScore": None, "recovery": None, "auraScore": None,
                "illnessRisk": None, "strain": None, "dosha": None,
                "scoreMeta": {"confidence": "Data unavailable", "baselineDays": 0,
                              "missing": missing, "method": "Core Garmin signal missing hai"}}
    base = {k: _prior_median(prior, k, day_date) for k in
            ("hrvMs", "breathPerMin", "restingHr", "sleepScore", "stress", "bodyBattery")}
    baseline_days = min(v[1] for v in base.values()) if base else 0
    # HRV component: Garmin balanced range mile toh woh, warna personal median,
    # warna provisional absolute scale (confidence mein saaf dikhega).
    if d.get("hrvBaselineLow") and d.get("hrvBaselineUpper") and d["hrvBaselineUpper"] > d["hrvBaselineLow"]:
        mid = (d["hrvBaselineLow"] + d["hrvBaselineUpper"]) / 2
        hrv_comp = clamp(75 + (d["hrvMs"] - mid) / max(mid, 1) * 160, 0, 100)
        hrv_method = "Garmin HRV balanced range"
    elif base["hrvMs"][0] and base["hrvMs"][1] >= 3:
        hrv_comp = clamp(72 + (d["hrvMs"] / base["hrvMs"][0] - 1) * 180, 0, 100)
        hrv_method = f"Apne pichhle {base['hrvMs'][1]} din ke HRV median se"
    else:
        hrv_comp = clamp(60 + (d["hrvMs"] - 50) * 2.2, 0, 100)
        hrv_method = "Provisional HRV scale — personal baseline ban raha hai"
    rhr_base, rhr_n = base["restingHr"]
    rhr_comp = (clamp(78 - (d["restingHr"] - rhr_base) * 7, 0, 100)
                if rhr_base and rhr_n >= 3 else clamp(100 - (d["restingHr"] - 45) * 3, 0, 100))
    breath_base, breath_n = base["breathPerMin"]
    breath_comp = (clamp(82 - abs(d["breathPerMin"] - breath_base) * 14, 0, 100)
                   if breath_base and breath_n >= 3
                   else clamp(95 - abs(d["breathPerMin"] - 14) * 6, 0, 100))
    components = {
        "sleep": round(d["sleepScore"]),
        "hrv": round(hrv_comp),
        "restingHr": round(rhr_comp),
        "breathing": round(breath_comp),
        "stress": round(clamp(100 - d["stress"], 0, 100)),
        "bodyBattery": round(d["bodyBattery"]),
    }
    recovery = round(clamp(
        0.30 * components["sleep"] + 0.30 * components["hrv"]
        + 0.15 * components["restingHr"] + 0.10 * components["breathing"]
        + 0.10 * components["bodyBattery"] + 0.05 * components["stress"], 0, 100))
    chandra = round(clamp(
        50 + (15 - d["breathPerMin"]) * 7 + (d["hrvMs"] - 50) * 0.7
        + (55 - d["restingHr"]) * 1.2 + (35 - d["stress"]) * 0.25, 5, 95))
    naadi = round(clamp(
        0.35 * components["hrv"] + 0.25 * components["breathing"]
        + 0.20 * components["restingHr"] + 0.10 * components["stress"]
        + 0.10 * components["bodyBattery"], 0, 100))
    aura = round(clamp(0.45 * naadi + 0.35 * recovery + 0.20 * d["sleepScore"], 0, 100))
    # Illness signal: ek number se nahi, personal baseline se kai adverse badlav.
    adverse = []
    if baseline_days >= 7:
        if base["hrvMs"][0] and d["hrvMs"] <= base["hrvMs"][0] * 0.85:
            adverse.append("HRV usual se kam")
        if rhr_base and d["restingHr"] >= rhr_base + 4:
            adverse.append("Resting HR usual se zyada")
        if breath_base and d["breathPerMin"] >= breath_base + 1.5:
            adverse.append("Saans usual se tez")
        if base["sleepScore"][0] and d["sleepScore"] <= base["sleepScore"][0] - 15:
            adverse.append("Sleep usual se kam")
        if base["stress"][0] is not None and d["stress"] >= base["stress"][0] + 15:
            adverse.append("Stress usual se zyada")
        risk = "High" if len(adverse) >= 3 else "Watch" if len(adverse) == 2 else "Low"
    else:
        risk = "Baseline pending"
    strain = d["stress"] / 100 * 13 + (100 - d["bodyBattery"]) / 100 * 4
    if d.get("steps"):
        strain += min(d["steps"] / 10000, 1) * 4
    strain = round(clamp(strain, 0, 21), 1)
    hrv_low = clamp((65 - d["hrvMs"]) / 40, 0, 1)
    stress_n = d["stress"] / 100
    breath_fast = clamp((d["breathPerMin"] - 12) / 6, 0, 1)
    sleep_poor = 1 - d["sleepScore"] / 100
    rhr_high = clamp((d["restingHr"] - 50) / 25, 0, 1)
    bb_low = 1 - d["bodyBattery"] / 100
    act_low = 1 - min(d["steps"] / 8000, 1) if d.get("steps") else 0.5
    v = 20 + 30 * hrv_low + 25 * stress_n + 15 * breath_fast + 20 * sleep_poor
    p_ = 20 + 20 * rhr_high + 25 * stress_n + 15 * breath_fast + 20 * bb_low
    k = 15 + 25 * act_low + 20 * (1 - stress_n) + 20 * bb_low + 10 * (d["sleepScore"] / 100)
    total = v + p_ + k
    vata, pitta = round(v / total * 100), round(p_ / total * 100)
    kapha = 100 - vata - pitta
    dosha = {"vata": vata, "pitta": pitta, "kapha": kapha,
             "dominant": "Vata" if vata >= pitta and vata >= kapha
             else "Pitta" if pitta >= kapha else "Kapha"}
    confidence = "High" if baseline_days >= 14 else "Medium" if baseline_days >= 7 else "Low — baseline ban raha hai"
    deltas = {}
    for key in ("hrvMs", "breathPerMin", "restingHr", "sleepScore", "stress", "bodyBattery"):
        med, n = base[key]
        if med is not None and n >= 3:
            deltas[key] = {"usual": round(med, 1), "delta": round(d[key] - med, 1), "days": n}
    return {"chandra": chandra, "surya": 100 - chandra,
            "dominant": "Chandra" if chandra >= 55 else "Surya" if chandra <= 45 else "Santulan",
            "naadiScore": naadi, "recovery": recovery, "auraScore": aura,
            "illnessRisk": risk, "strain": strain, "dosha": dosha,
            "scoreMeta": {"confidence": confidence, "baselineDays": baseline_days,
                          "components": components, "deltas": deltas,
                          "adverseSignals": adverse, "hrvMethod": hrv_method,
                          "hrvUsualRange": hrv_usual_range(prior, d["hrvMs"], day_date),
                          "method": "Sleep 30% + HRV 30% + Resting HR 15% + Saans 10% + Body Battery 10% + Stress 5%"}}


def _txt(obj, *keys):
    for k in keys:
        v = obj.get(k) if isinstance(obj, dict) else None
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None


def normalize_activities(raw):
    raw = unwrap(raw)
    """Garmin search_activities ke asli exercise; field na mile toh null."""
    items = raw if isinstance(raw, list) else []
    if isinstance(raw, dict):
        for k in ("activities", "activityList", "items", "results"):
            if isinstance(raw.get(k), list):
                items = raw[k]; break
    out = []
    for a in items:
        if not isinstance(a, dict):
            continue
        start = _txt(a, "startTimeLocal", "startTimeGMT", "beginTimestamp", "startDate")
        local = _txt(a, "startTimeLocal")
        d = (local[:10] if local and len(local) >= 10 else None) or entry_date(a) \
            or (start[:10] if start and len(start) >= 10 else None)
        if not d:
            continue
        try:
            date.fromisoformat(d)
        except ValueError:
            continue
        atype = a.get("activityType") if isinstance(a.get("activityType"), dict) else {}
        type_key = _txt(atype, "typeKey", "typeId") or _txt(a, "activityTypeKey", "sportTypeKey")
        dur_s = (at_path(a, "duration") or at_path(a, "elapsedDuration")
                 or at_path(a, "movingDuration"))
        dist_m = at_path(a, "distance")
        out.append({
            "id": a.get("activityId") if isinstance(a.get("activityId"), (int, str)) else None,
            "date": d,
            "startTime": start,
            "name": _txt(a, "activityName", "name") or (type_key.replace("_", " ").title() if type_key else "Exercise"),
            "type": type_key,
            "durationMin": round(dur_s / 60, 1) if dur_s and 0 < dur_s <= 86400 else None,
            "distanceKm": round(dist_m / 1000, 2) if dist_m and 0 < dist_m <= 500000 else None,
            "calories": valid(at_path(a, "calories"), 0, 20000),
            "avgHr": valid(at_path(a, "averageHR") or at_path(a, "avgHeartRate"), 30, 230),
            "maxHr": valid(at_path(a, "maxHR") or at_path(a, "maxHeartRate"), 30, 240),
            "aerobicEffect": valid(at_path(a, "aerobicTrainingEffect"), 0, 5),
            "anaerobicEffect": valid(at_path(a, "anaerobicTrainingEffect"), 0, 5),
            "steps": int(at_path(a, "steps")) if at_path(a, "steps") and 0 < at_path(a, "steps") <= 200000 else None,
        })
    out.sort(key=lambda x: (x["date"], x.get("startTime") or ""), reverse=True)
    return out[:100]


def activity_summary(activities, today_iso):
    """Aaj + pichhle 7 din exercise total — sirf asli activities se."""
    today = date.fromisoformat(today_iso)
    def agg(rows):
        return {"sessions": len(rows),
                "durationMin": round(sum(r["durationMin"] for r in rows if r.get("durationMin")), 1) if any(r.get("durationMin") for r in rows) else None,
                "distanceKm": round(sum(r["distanceKm"] for r in rows if r.get("distanceKm")), 2) if any(r.get("distanceKm") for r in rows) else None,
                "calories": round(sum(r["calories"] for r in rows if r.get("calories"))) if any(r.get("calories") for r in rows) else None}
    week = [a for a in activities if 0 <= (today - date.fromisoformat(a["date"])).days < 7]
    todays = [a for a in activities if a["date"] == today_iso]
    return {"today": agg(todays), "last7Days": agg(week),
            "recent": activities[:10],
            "note": "Garmin watch par record ki gayi exercise hi dikhegi; record na ho toh Data unavailable."}


def has_measured(entry):
    """Asli measured value wala din hi history/baseline mein gina jayega.

    Garmin API kabhi 30 din ki date list deta hai jisme zyadaatar din
    ke saare field null hote hain. Woh khaali din savedDays, XP, streak
    aur baseline ko jhootha bada kar dete the (27 Dec 2026: 31 din
    dikhe, asli sirf 2). Khaali din kabhi save nahi hoga.
    """
    if not isinstance(entry, dict):
        return False
    return any(isinstance(entry.get(k), (int, float))
               for k in MEASURED + EXTRA_MEASURED + ACTIVITY_DAILY)


def history_from_api(summaries, sleep, hrv, battery, stress, activities=None, today_iso=None, steps=None):
    """API ke saare din history mein; har din sirf usse pehle ke baseline se."""
    days, nights, hrvs = by_date(summaries), by_date(sleep), by_date(hrv)
    bats, strs = by_date(battery), by_date(stress)
    stps = by_date(steps)
    entries = []
    all_dates = set(days) | set(nights) | set(hrvs) | set(bats) | set(strs) | set(stps)
    if today_iso:
        all_dates = {d for d in all_dates if d <= today_iso}
    for d in sorted(all_dates):
        m = measured_for(days.get(d, {}), nights.get(d, {}), hrvs.get(d, {}),
                         bats.get(d, {}), strs.get(d, {}), stps.get(d, {}))
        if not has_measured(m):
            continue  # khaali null din history mein nahi jayega
        sc = analyse(m, entries, d)
        entries.append({"date": d, **{k: m.get(k) for k in MEASURED + EXTRA_MEASURED + ACTIVITY_DAILY},
                        "exercises": [a for a in (activities or []) if a.get("date") == d],
                        "recovery": sc["recovery"], "auraScore": sc["auraScore"],
                        "naadiScore": sc["naadiScore"], "strain": sc["strain"],
                        "chandra": sc["chandra"], "surya": sc["surya"],
                        "dominant": sc["dominant"], "dosha": sc["dosha"],
                        "illnessRisk": sc["illnessRisk"], "scoreMeta": sc["scoreMeta"],
                        "_measured": m, "_scores": sc})
    return entries

def _merge_entry(old, new):
    """Same date par adhura naya record poore purane ko na mitaye.

    Naya non-null value jeetega; null/empty aaye toh usi date ka pehle
    sync hua asli value bacha rahega. Alag date kabhi mix nahi hoti.
    """
    if not isinstance(old, dict):
        return dict(new)
    out = dict(old)
    for k, v in new.items():
        if v is None or v == [] or v == {} or v == "Data unavailable":
            out.setdefault(k, v)
        elif k in ("sleepMinutes", "steps") and v == 0 and out.get(k):
            continue  # 0 = adhura/no-wear, purana asli value rakho
        else:
            out[k] = v
    return out


def merge_history(prev, today_iso, entry, api_entries=None):
    """Har din auto save: purani history kabhi delete nahi hoti.

    Ek date = ek entry. Dobara sync ho toh usi date ka entry fresh
    measured data se update hota hai, duplicate nahi banta. Aakhri
    365 din (poora saal) save rehte hain.
    """
    merged = {}
    if isinstance(prev, dict):
        if isinstance(prev.get("history"), list):
            for h in prev["history"]:
                if isinstance(h, dict) and h.get("date") and not is_legacy_default(h):
                    h = dict(h)
                    for _k in ("sleepMinutes", "steps"):
                        if h.get(_k) == 0:
                            h[_k] = None
                    try:
                        date.fromisoformat(str(h["date"])[:10])
                    except ValueError:
                        continue
                    merged[str(h["date"])[:10]] = h
        # Top-level din bhi save karo — chahe history khaali ho ya
        # wahi date ho (pehla sync history ke bina aaya tha).
        if prev.get("date") and not is_legacy_default(prev):
            keep = MEASURED + EXTRA_MEASURED + ACTIVITY_DAILY + ["exercises", "recovery", "auraScore", "naadiScore", "strain",
                               "chandra", "surya", "dominant", "dosha", "illnessRisk", "scoreMeta"]
            top_entry = {"date": str(prev["date"])[:10],
                         **{k: prev.get(k) for k in keep}}
            merged[top_entry["date"]] = _merge_entry(merged.get(top_entry["date"]), top_entry)
    for e in (api_entries or []):  # API fresh hai, par adhura record poora din na mitaye
        clean = {k: v for k, v in e.items() if not k.startswith("_")}
        merged[e["date"]] = _merge_entry(merged.get(e["date"]), clean)
    merged[today_iso] = _merge_entry(merged.get(today_iso), entry)
    # Purane khaali null din bhi hatao — savedDays/XP/streak sachha rahe.
    # Aaj ka din hamesha rahega, chahe data abhi adhura ho.
    kept = [merged[d] for d in sorted(merged)
            if d == today_iso or has_measured(merged[d])]
    return kept[-365:]


def baselines(history, today_iso):
    """7/30/90 din baseline + anomaly — sirf asli history se."""
    today = date.fromisoformat(today_iso)
    out = {}
    # 7-din baseline ke liye pichhle 14 din mein kam se kam 7 asli observation;
    # ek din miss ho toh poora baseline bekaar nahi hota.
    for days, span, needed in ((7, 14, 7), (30, 45, 14), (90, 120, 30)):
        window = [h for h in history if has_measured(h)
                  and 0 < (today - date.fromisoformat(h["date"])).days <= span]
        base = {"daysCollected": len(window), "daysNeeded": needed,
                "windowDays": span, "ready": len(window) >= needed}
        if base["ready"]:
            for k in ("hrvMs", "breathPerMin", "restingHr", "sleepScore", "recovery", "auraScore"):
                vals = [h[k] for h in window if isinstance(h.get(k), (int, float))]
                base[k] = round(median(vals), 1) if vals else None
        out[str(days)] = base
    # Anomaly: aaj vs pichhle 7 din (kam se kam 7 din history chahiye)
    anomaly = {"ready": False, "flags": []}
    prev7 = [h for h in history if has_measured(h)
             and 0 < (today - date.fromisoformat(h["date"])).days <= 14][-14:]
    today_entry = next((h for h in history if h["date"] == today_iso), None)
    if len(prev7) >= 7 and today_entry:
        anomaly["ready"] = True
        checks = [("hrvMs", "HRV", -1), ("breathPerMin", "Saans rate", 1),
                  ("restingHr", "Resting heart rate", 1), ("sleepScore", "Sleep score", -1)]
        for key, label, bad_dir in checks:
            vals = [h[key] for h in prev7 if isinstance(h.get(key), (int, float))]
            cur = today_entry.get(key)
            if len(vals) >= 7 and isinstance(cur, (int, float)):
                mu, sd = median(vals), pstdev(vals) or 1.0
                z = (cur - mu) / sd
                if z * bad_dir >= 1.5:
                    anomaly["flags"].append(
                        f"{label} aaj {cur:g} hai, usual {mu:.1f} se "
                        f"{'neeche' if cur < mu else 'upar'} — dhyaan do")
    out["anomaly"] = anomaly
    return out


LABELS = {"hrvMs": "HRV", "breathPerMin": "Saans rate", "restingHr": "Resting heart rate",
          "stress": "Stress", "bodyBattery": "Body Battery", "sleepScore": "Sleep score",
          "sleepMinutes": "Neend ka samay", "steps": "Steps"}


def dincharya(history):
    """Dincharya sirf sona-uthna (Garmin auto) — khana/manual kuch nahi.

    Usual bedtime/wake + lay (consistency) asli raaton se. 3 raat se
    kam ho toh baseline ban raha hai, fake usual nahi.
    """
    rows = [h for h in history if isinstance(h.get("sleepStartMin"), (int, float))
            and isinstance(h.get("sleepEndMin"), (int, float))]
    if rows:
        last_d = date.fromisoformat(str(rows[-1]["date"])[:10])
        rows = [h for h in rows
                if 0 <= (last_d - date.fromisoformat(str(h["date"])[:10])).days <= 14]
    out = {"nights": len(rows), "ready": len(rows) >= 3,
           "lastNightDate": rows[-1].get("date") if rows else None,
           "lastBedtime": rows[-1].get("sleepStart") if rows else None,
           "lastWake": rows[-1].get("sleepEnd") if rows else None,
           "usualBedtime": None, "usualWake": None,
           "consistency": None, "label": "Baseline ban raha hai",
           "tonightTarget": None,
           "note": "Sirf sona-uthna Garmin se auto hai; khana auto nahi hota, isliye yahan nahi hai."}
    if not out["ready"]:
        return out
    bed = [(h["sleepStartMin"] + 720) % 1440 for h in rows]  # aadhi raat paar safe
    wake = [h["sleepEndMin"] for h in rows]
    fmt = lambda m: f"{int(m // 60) % 24:02d}:{int(round(m % 60)) % 60:02d}"
    out["usualBedtime"] = fmt((median(bed) - 720) % 1440)
    out["usualWake"] = fmt(median(wake))
    spread = (pstdev(bed) + pstdev(wake)) / 2
    score = round(clamp(100 - spread * 1.2, 0, 100))
    out["consistency"] = score
    out["label"] = "Pakki lay ✦" if score >= 80 else "Theek lay" if score >= 60 else "Lay tooti hui"
    out["tonightTarget"] = out["usualBedtime"]
    return out


def build_insights(d, scores, history, bases):
    """Engine insights — page sirf dikhayegi, faisla yahin asli data se banta hai."""
    present = [k for k in MEASURED if d.get(k) is not None]
    missing = [LABELS[k] for k in MEASURED if d.get(k) is None]
    meta = scores.get("scoreMeta") or {}
    out = {"dataQuality": round(100 * len(present) / len(MEASURED)), "missing": missing,
           "confidence": meta.get("confidence"), "baselineDays": meta.get("baselineDays", 0),
           "components": meta.get("components", {}), "deltas": meta.get("deltas", {}),
           "adverseSignals": meta.get("adverseSignals", []),
           "decision": None, "why": None, "morning": [], "simple": None, "trend": {},
           "morningReport": None, "eveningReport": None, "analytics": {}, "lifestyle": [], "diet": None, "illnessAlert": None}
    prev = [h for h in history if h.get("auraScore") is not None]
    if len(prev) >= 2 and scores["auraScore"] is not None:
        gap = (date.fromisoformat(str(prev[-1]["date"])[:10])
               - date.fromisoformat(str(prev[-2]["date"])[:10])).days
        if 0 < gap <= 7:
            out["trend"]["auraDelta"] = scores["auraScore"] - prev[-2]["auraScore"]
    b7 = bases.get("7", {})
    if b7.get("ready") and b7.get("hrvMs") is not None and d.get("hrvMs") is not None:
        out["trend"]["hrvVs7DayAvg"] = round(d["hrvMs"] - b7["hrvMs"], 1)
    _risk = scores.get("illnessRisk")
    _adv = meta.get("adverseSignals", [])
    out["illnessAlert"] = {
        "level": "high" if _risk == "High" else "watch" if _risk == "Watch" else
                 "baseline" if _risk == "Baseline pending" else "safe" if _risk == "Low" else "unavailable",
        "notify": _risk in ("Watch", "High"),
        "title": ("Bimari early signal — dhyaan do" if _risk == "High" else
                  "Bimari early signal — sambhal ke" if _risk == "Watch" else
                  "Early signal baseline ban raha hai" if _risk == "Baseline pending" else
                  "Early signal safe hai" if _risk == "Low" else "Early signal data unavailable"),
        "signals": _adv,
        "action": ("Aaj pura aaram, paani zyada, jaldi sona. Lakshan ho toh doctor." if _risk == "High" else
                   "Aaj halka din, zor kam, neend poori. Kal signal phir check hoga." if _risk == "Watch" else
                   "7 din baseline poora hote hi pakka sanket milega." if _risk == "Baseline pending" else
                   "Neend aur routine banaye rakho." if _risk == "Low" else
                   "Watch sync karo — data aate hi signal banega."),
        "note": "Wellness early sanket hai, medical diagnosis nahi."}
    if scores["recovery"] is None:
        out["decision"] = "Insight ke liye data unavailable hai."
        out["simple"] = "Watch sync karo — data aate hi aaj ka faisla yahan ayega."
        out["dincharya"] = dincharya(history)
        return out
    rec, dom = scores["recovery"], scores["dominant"]
    out["decision"] = ("Aaj dhyaan + halka din — man shaant hai, aura badhane ka sahi samay hai."
                       if dom == "Chandra" else
                       "Aaj shareer taiyaar hai — kaam aur sadhna dono ka din hai." if rec >= 67 else
                       "Aaj zor kam, aaram zyada — recovery pehle, baaki baad mein.")
    out["why"] = (f"Kyun: Recovery {rec}%, Body Battery {d['bodyBattery']:g}, HRV {d['hrvMs']:g} ms, "
                  f"saans {d['breathPerMin']:g}/min, resting heart rate {d['restingHr']:g} bpm, "
                  f"stress {d['stress']:g}. Ye sab Garmin measured hai; Chandra/Surya iski traditional vyakhya hai.")
    out["simple"] = (f"Aaj 3 baat mein: Recovery {rec}% matlab shareer "
                     f"{'taiyaar hai' if rec >= 67 else 'sambhal ke chale' if rec >= 34 else 'aaram maang raha hai'}, "
                     f"neend {d['sleepScore']:g}%, aur nadi {dom} (traditional andaza).")
    med = (["Dhyaan: 20 min gehri saans",
            f"Chandra pravritti (traditional) + saans {d['breathPerMin']:g}/min — man pehle se shaant hai, aaj dhyaan gehra jayega."]
           if dom == "Chandra" else
           ["Dhyaan: 10 min lambi saans chhodo",
            f"Stress {d['stress']:g} zyada hai — 4 gin kar saans lo, 6 gin kar chhodo, phir 10 min shaant baitho."]
           if d["stress"] >= 50 else
           ["Dhyaan: 15 min shaant baithna", f"Saans {d['breathPerMin']:g}/min sthir hai — aam dhyaan ka sahi din hai."])
    out["morning"] = [med,
        ["Shareer: zor kam", f"Recovery {rec}% — bhaari exercise taal do, halki chaal sahi rahegi."] if rec < 67
        else ["Shareer: taiyaar", "Recovery hara hai — aaj kaam aur sadhna dono chalenge."],
        ["Neend ki lay", "Aaj dopahar baad caffeine band, raat samay par sona — kal HRV upar rakhna hai."],
        ["Khana / supplement", "Halka sattvic khana, subah ki dhoop. Vitamin/supplement test aur doctor ke baad hi."]]
    if scores["illnessRisk"] in ("Watch", "High"):
        out["morning"].insert(0, ["Bimari signal par dhyaan",
            "HRV/saans/resting HR ka pattern aaram maang raha hai — aaj halka khana, jaldi sona. Lakshan ho toh doctor."])
    # Nadi Ved 2.0 — morning/evening report + 7/30/90 analytics, asli history se
    def _avg(rows, key):
        vals = [h[key] for h in rows if isinstance(h.get(key), (int, float))]
        return round(sum(vals) / len(vals)) if vals else None
    ref = date.fromisoformat(str(history[-1]["date"])[:10]) if history else None
    for n in (7, 30, 90):
        part = [h for h in history if ref
                and 0 <= (ref - date.fromisoformat(str(h["date"])[:10])).days < n]
        out["analytics"][str(n)] = {"days": len(part),
            "recoveryAvg": _avg(part, "recovery"), "hrvAvg": _avg(part, "hrvMs"),
            "sleepAvg": _avg(part, "sleepScore"), "stressAvg": _avg(part, "stress")}
    out["morningReport"] = (f"Recovery {rec}% · Sleep {d['sleepScore']:g}% · HRV {d['hrvMs']:g} ms · "
        f"saans {d['breathPerMin']:g}/min. " +
        ("Shareer taiyaar hai." if rec >= 67 else "Halka din rakho." if rec >= 34 else "Aaram pehle.") +
        f" Traditional: {dom} nadi.")
    out["eveningReport"] = (f"Strain {scores.get('strain')} / 21 · Body Battery {d['bodyBattery']:g} · "
        f"stress {d['stress']:g}. " +
        ("Urja kam hai — jaldi sona." if d["bodyBattery"] < 40 else "Neend ki lay banaye rakho."))

    # Diet + paani — HRV/stress/Recovery/neend/steps se auto (Garmin intake nahi napta)
    _hrv, _stress, _steps = d.get("hrvMs"), d.get("stress"), d.get("steps")
    _lo, _hi, _why = 2.0, 2.5, []
    if _stress is not None and _stress >= 50:
        _lo += 0.3; _hi += 0.3; _why.append(f"stress {_stress:g} zyada")
    elif _stress is not None and _stress >= 30:
        _why.append(f"stress {_stress:g} beech ka")
    if _steps:
        if _steps >= 10000:
            _lo += 0.5; _hi += 0.5; _why.append(f"{int(_steps)} steps")
        elif _steps >= 7000:
            _lo += 0.3; _hi += 0.3; _why.append(f"{int(_steps)} steps")
    if rec < 34:
        _why.append(f"Recovery {rec}% kam")
    _items = []
    _b7hrv = b7.get("hrvMs") if b7.get("ready") else None
    if _b7hrv and _hrv is not None and _hrv < _b7hrv * 0.85:
        _items.append(["🫁", "HRV usual se kam — halka, protein wala khana",
                       f"HRV {_hrv:g} ms, usual {round(_b7hrv)} ms — dal, dahi/paneer, sabzi; bhaari tala aur der raat khana taal do. Dopahar baad caffeine band."])
    elif rec >= 67:
        _items.append(["☀️", "Recovery achhi — aam santulit khana",
                       f"Recovery {rec}%, HRV {_hrv:g} ms — protein + sabzi + aam roti/chawal; kasrat ke baad protein aur paani."])
    else:
        _items.append(["🌿", "Halka sattvic khana",
                       f"Recovery {rec}%, HRV {_hrv:g} ms — khichdi/dal-sabzi jaisa halka khana; raat ka khana sone se 2-3 ghante pehle."])
    if _stress is not None and _stress >= 50:
        _items.append(["◐", "Stress zyada — caffeine/shakkar kam",
                       f"Stress {_stress:g} hai — chai/coffee dopahar baad band, meetha/tala kam. Supplement bina test/doctor nahi."])
    elif _stress is not None and _stress >= 30:
        _items.append(["◐", "Stress beech ka — caffeine seema mein",
                       f"Stress {_stress:g} hai — chai/coffee subah tak, dopahar baad band; khana samay par."])
    if d.get("sleepScore") is not None and d["sleepScore"] < 75:
        _items.append(["🌙", "Neend kam — raat halki",
                       f"Sleep {d['sleepScore']:g}% hai — raat ka khana halka aur jaldi; kal HRV/Recovery sudhrenge."])
    _dosha = scores.get("dosha") or {}
    if _dosha.get("dominant"):
        _dom = _dosha["dominant"]
        _items.append(["✦", f"{_dom} ke hisaab se (traditional)",
                       {"Kapha": f"Kapha {_dosha.get('kapha')}% zyada — garam, halka, kam meetha/tala.",
                        "Vata": f"Vata {_dosha.get('vata')}% zyada — garam, naram khana samay par; thanda/sookha kam.",
                        "Pitta": f"Pitta {_dosha.get('pitta')}% zyada — thanda paani, kheera/nariyal, mirch-masala kam."}[_dom]])
    out["diet"] = {"water": f"{_lo:.1f}–{_hi:.1f} litre",
                   "waterNote": (f"Aaj ka lakshya · {round(_lo/0.25)}–{round(_hi/0.25)} glass (250 ml) · "
                                 "din bhar thoda-thoda, ek saath zyada nahi"
                                 + (f" · {', '.join(_why)}" if _why else "")
                                 + ". Sone se 1 ghanta pehle kam karo. Garmin intake nahi napta — ye salah hai."),
                   "items": _items[:4]}
    out["lifestyle"] = [m[0] + " — " + m[1] for m in out["morning"]]
    out["dincharya"] = dincharya(history)
    return out



SCORE_KEYS = ["recovery", "auraScore", "naadiScore", "strain", "chandra",
              "surya", "dominant", "dosha", "illnessRisk", "scoreMeta"]


def choose_top(prev, api_entries, today_iso=None):
    """Top par sabse naya POORA din — API aur saved history dono mein se.

    Bug fix (27 Dec): API ne sirf 13 Dec ka adhura sleep record diya aur
    purana code use hi top par rakh diya, jabki history mein 27 Dec ka
    poora din (Recovery/HRV) safe tha. Ab purana adhura din naye poore
    din ko kabhi peeche nahi dhakel sakta. Poora = recovery ban saka.
    Koi poora din na ho toh sabse naya din, tie par fresh API jeetega.
    """
    cands = []  # (date, fresh_rank, measured, scores)
    for e in (api_entries or []):
        if today_iso and e["date"] > today_iso:
            continue
        cands.append((e["date"], 1, e["_measured"], e["_scores"]))
    if isinstance(prev, dict):
        rows = [h for h in (prev.get("history") or [])
                if isinstance(h, dict) and h.get("date") and not is_legacy_default(h)]
        if prev.get("date") and not is_legacy_default(prev):
            rows.append(prev)
        seen = {}
        for h in rows:  # same date ka sabse poora record rakho
            d = str(h["date"])[:10]
            try:
                date.fromisoformat(d)
            except ValueError:
                continue
            if today_iso and d > today_iso:
                continue
            if d not in seen or _richness(h) > _richness(seen[d]):
                seen[d] = h
        hist_sorted = [seen[d] for d in sorted(seen)]
        for h in hist_sorted:
            d = str(h["date"])[:10]
            measured = {k: h.get(k) for k in MEASURED + EXTRA_MEASURED + ACTIVITY_DAILY}
            if measured.get("sleepMinutes") == 0:
                measured["sleepMinutes"] = None
            if measured.get("steps") == 0:
                measured["steps"] = None
            # Derived score hamesha measured data se dobara banao —
            # purana saved score (jaise bina baseline "Low" risk) galat
            # ho sakta hai; measured number kabhi nahi badalte.
            prior = [x for x in hist_sorted if str(x["date"])[:10] < d]
            scores = analyse(measured, prior, d)
            cands.append((d, 0, measured, scores))
    if not cands:
        return None
    core = ["hrvMs", "breathPerMin", "restingHr", "stress", "bodyBattery", "sleepScore"]
    complete = [c for c in cands if all(c[2].get(k) is not None for k in core)]
    pool = complete or cands
    chosen = max(pool, key=lambda c: (c[0], c[1]))
    return chosen[2], chosen[0], chosen[3]


def build_output(prev, measured, today_iso, synced_at, api_entries=None, scores=None, activities=None, activity_date=None):
    if scores is None:
        prior = []
        if isinstance(prev, dict) and isinstance(prev.get("history"), list):
            prior = [h for h in prev["history"] if str(h.get("date", "")) < today_iso]
        scores = analyse(measured, prior)
    entry = {"date": today_iso,
             **{k: measured.get(k) for k in MEASURED + EXTRA_MEASURED + ACTIVITY_DAILY},
             "exercises": [a for a in (activities or []) if a.get("date") == today_iso],
             "recovery": scores["recovery"], "auraScore": scores["auraScore"],
             "naadiScore": scores["naadiScore"], "strain": scores["strain"],
             "chandra": scores["chandra"], "surya": scores["surya"],
             "dominant": scores["dominant"], "dosha": scores["dosha"],
             "illnessRisk": scores["illnessRisk"], "scoreMeta": scores.get("scoreMeta")}
    history = merge_history(prev, today_iso, entry, api_entries)
    # Har din ke derived score usi din ke measured data + usse pehle ke
    # baseline se dobara banao — merge mein purana score naye measured
    # ke saath chipak kar galat number na de.
    recomputed = []
    for h in history:
        m = {k: h.get(k) for k in MEASURED + EXTRA_MEASURED + ACTIVITY_DAILY}
        sc = analyse(m, recomputed, h["date"])
        recomputed.append({**h, **{k: sc[k] for k in SCORE_KEYS}})
    history = recomputed
    top_entry = next((h for h in history if h["date"] == today_iso), None)
    if top_entry is not None:
        measured = {k: top_entry.get(k) for k in MEASURED + EXTRA_MEASURED + ACTIVITY_DAILY}
        scores = {k: top_entry.get(k) for k in SCORE_KEYS}
    bases = baselines(history, activity_date or today_iso)
    return {
        "source": "garmin-personal-api",
        "device": "Garmin Forerunner 165",
        "date": today_iso,
        "syncedAt": synced_at,
        "lastSyncAttemptAt": synced_at,
        "dataDate": today_iso,
        **{k: (round(v, 1) if isinstance(v, float) else v) for k, v in measured.items()},
        **scores,
        "history": history,
        "historyMeta": {"savedDays": len(history),
                        "firstDate": history[0]["date"] if history else None,
                        "lastDate": history[-1]["date"] if history else None,
                        "autoSave": "Roz subah 7 + shaam 7 baje IST auto sync; "
                                    "har date ka data history mein save hota hai (365 din)."},
        "activities": (activities or [])[:30],
        "activitySummary": activity_summary(activities or [], activity_date or today_iso),
        "baselines": bases,
        "insights": build_insights(measured, scores, history, bases),
        "note": "Measured = Garmin sensor data. Aura/Naadi/Chandra-Surya = "
                "traditional interpretation, medical diagnosis nahi. "
                "Jo data nahi mila woh null hai — fake number kabhi nahi.",
        "dataNote": (f"Data {today_iso} ka hai; aakhri sync try {synced_at}."
                     if not activity_date or activity_date == today_iso else
                     f"Data {today_iso} ka hai, aaj ({activity_date}) ka naya poora din "
                     "Garmin se nahi aaya. Watch ko Garmin app se sync karo; "
                     "agle auto sync (subah 7 / shaam 7 IST) mein naya data ayega."),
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
    summaries = sleep = hrv = battery = stress = steps = None
    with PersonalApiAuthenticator() as auth:
        token = auth.obtain_token(api_key)
    with GarminPersonalApiClient(token.access_token) as client:
        s_, e_ = (today - timedelta(days=30)).isoformat(), today.isoformat()
        # Har source alag try karo — ek fail ho toh baaki ka data na mare.
        for attr, fn in (("summaries", client.get_daily_summaries),
                         ("sleep", client.get_daily_sleep_summaries),
                         ("hrv", client.get_daily_hrv_summaries)):
            try:
                val = fn(s_, e_)
            except Exception:
                try:
                    val = fn((today - timedelta(days=13)).isoformat(), e_)
                except Exception:
                    val = []
            if attr == "summaries":
                summaries = val
            elif attr == "sleep":
                sleep = val
            else:
                hrv = val
        try:
            battery = client.get_daily_body_battery(s_, e_)
        except Exception:
            battery = []
        # Steps/stress endpoint ka cap 28 din hai — 31 din mangne par
        # Garmin 400 deta hai aur pura source khaali ho jata tha.
        s28 = (today - timedelta(days=27)).isoformat()
        try:
            stress = client.get_daily_stress(s28, e_)
        except Exception:
            stress = []
        try:
            steps = client.get_daily_steps(s28, e_)
        except Exception:
            steps = []
        try:
            raw_activities = client.search_activities(start=0, limit=100, start_date=s_, end_date=e_)
        except Exception:
            raw_activities = []

    activities = normalize_activities(raw_activities)
    print("Sources (din count): summaries", len(by_date(summaries)),
          "sleep", len(by_date(sleep)), "hrv", len(by_date(hrv)),
          "battery", len(by_date(battery)), "stress", len(by_date(stress)),
          "steps", len(by_date(steps)))
    api_entries = history_from_api(summaries, sleep, hrv, battery, stress, activities,
                                   today_iso=today.isoformat(), steps=steps)
    prev = None
    if OUT.exists():
        try:
            prev = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:
            prev = None
    # Top = sabse naya poora din, API + saved history dono dekh kar.
    # API sirf purana adhura din de toh top peeche nahi jayega.
    picked = choose_top(prev, api_entries, today.isoformat())
    if picked:
        measured, data_date, chosen_scores = picked
    else:
        # Date wala koi record nahi — undated data ko aaj ka mat bano.
        measured = {k: None for k in MEASURED + EXTRA_MEASURED + ACTIVITY_DAILY}
        measured["sleepStageQuality"] = "Data unavailable"
        data_date, chosen_scores = today.isoformat(), None
    e = data_date
    out = build_output(prev, measured, e,
                       datetime.now(IST).isoformat(timespec="minutes"), api_entries,
                       chosen_scores, activities, activity_date=today.isoformat())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Sync ho gaya: {e} Aura {out['auraScore']} Naadi {out['naadiScore']} "
          f"{out['dominant']} {out['chandra']}% Risk {out['illnessRisk']} "
          f"History {len(out['history'])} din")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
