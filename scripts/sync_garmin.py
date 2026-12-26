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


DATE_KEYS = ["calendarDate", "date", "summaryDate", "dayDate", "startDate", "localDate"]


def entry_date(obj):
    """API item ki asli calendar date; na mile toh None (guess nahi)."""
    if not isinstance(obj, dict):
        return None
    for k in DATE_KEYS:
        v = obj.get(k)
        if isinstance(v, str) and len(v) >= 10:
            try:
                return date.fromisoformat(v[:10]).isoformat()
            except ValueError:
                pass
    return None


def by_date(items):
    out = {}
    if isinstance(items, list):
        for it in items:
            d = entry_date(it)
            if d:
                out[d] = it
    return out


def measured_for(day, night, hrv_day, battery_item, stress_item):
    sleep_secs = find_first(night, ["sleepTimeSeconds", "totalSleepSeconds"])
    stress = find_first(day, ["averageStressLevel", "avgStressLevel", "stressLevel"])
    if stress is None:
        stress = find_first(stress_item, ["value", "stressLevel"])
    battery = find_first(day, ["bodyBatteryMostRecentValue", "bodyBatteryHighestValue", "bodyBattery"])
    if battery is None:
        battery = find_first(battery_item, ["value"])
    steps = find_first(day, ["totalSteps", "steps"])
    return {
        "hrvMs": find_first(hrv_day, ["lastNightAvg", "weeklyAvg", "hrvValue", "value"]),
        "breathPerMin": find_first(night, ["averageRespirationValue", "respirationValue",
                                           "avgRespiration", "breathPerMin"]),
        "restingHr": find_first(day, ["restingHeartRate", "restingHr"]),
        "stress": stress,
        "bodyBattery": battery,
        "sleepScore": find_first(night, ["sleepScore", "overallScore", "score"]),
        "sleepMinutes": int(sleep_secs // 60) if sleep_secs else None,
        # 0 steps din shuru mein adhura data hai — unavailable hi sach hai
        "steps": int(steps) if steps else None,
    }


def history_from_api(summaries, sleep, hrv, battery, stress):
    """API ke saare din history mein — baseline pehle sync se hi asli bane."""
    days, nights, hrvs = by_date(summaries), by_date(sleep), by_date(hrv)
    bats, strs = by_date(battery), by_date(stress)
    entries = []
    for d in sorted(set(days) | set(nights) | set(hrvs)):
        m = measured_for(days.get(d, {}), nights.get(d, {}), hrvs.get(d, {}),
                         bats.get(d, {}), strs.get(d, {}))
        sc = analyse(m)
        entries.append({"date": d, **{k: m.get(k) for k in MEASURED},
                        "recovery": sc["recovery"], "auraScore": sc["auraScore"],
                        "naadiScore": sc["naadiScore"], "strain": sc["strain"],
                        "chandra": sc["chandra"], "surya": sc["surya"],
                        "dominant": sc["dominant"], "dosha": sc["dosha"],
                        "illnessRisk": sc["illnessRisk"],
                        "_measured": m, "_scores": sc})
    return entries


def analyse(d):
    """Scores sirf tab, jab saare zaroori measured inputs hon."""
    need = ["hrvMs", "breathPerMin", "restingHr", "stress", "bodyBattery", "sleepScore"]
    if any(d.get(k) is None for k in need):
        return {"chandra": None, "surya": None, "dominant": None,
                "naadiScore": None, "recovery": None, "auraScore": None,
                "illnessRisk": None, "strain": None, "dosha": None}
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
    # Strain 0-21 (WHOOP style) — stress + Body Battery kharch + steps se, sab auto
    strain = d["stress"] / 100 * 13 + (100 - d["bodyBattery"]) / 100 * 4
    if d.get("steps"):
        strain += min(d["steps"] / 10000, 1) * 4
    strain = round(clamp(strain, 0, 21), 1)
    # Vata-Pitta-Kapha pura auto — HRV/saans/stress/neend pattern se
    # (traditional andaza hai, HRV seedha dosha nahi napta, diagnosis nahi)
    hrv_low = clamp((65 - d["hrvMs"]) / 40, 0, 1)
    stress_n = d["stress"] / 100
    breath_fast = clamp((d["breathPerMin"] - 12) / 6, 0, 1)
    sleep_poor = 1 - d["sleepScore"] / 100
    rhr_high = clamp((d["restingHr"] - 50) / 25, 0, 1)
    bb_low = 1 - d["bodyBattery"] / 100
    act_low = 1 - min(d["steps"] / 8000, 1) if d.get("steps") else 0.5
    v = 20 + 30 * hrv_low + 25 * stress_n + 15 * breath_fast + 20 * sleep_poor
    p = 20 + 20 * rhr_high + 25 * stress_n + 15 * breath_fast + 20 * bb_low
    k = 15 + 25 * act_low + 20 * (1 - stress_n) + 20 * bb_low + 10 * (d["sleepScore"] / 100)
    total = v + p + k
    vata, pitta = round(v / total * 100), round(p / total * 100)
    kapha = 100 - vata - pitta
    dosha = {"vata": vata, "pitta": pitta, "kapha": kapha,
             "dominant": "Vata" if vata >= pitta and vata >= kapha
             else "Pitta" if pitta >= kapha else "Kapha"}
    return {"chandra": chandra, "surya": 100 - chandra,
            "dominant": "Chandra" if chandra >= 55 else "Surya" if chandra <= 45 else "Santulan",
            "naadiScore": naadi, "recovery": recovery, "auraScore": aura,
            "illnessRisk": risk, "strain": strain, "dosha": dosha}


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
                if isinstance(h, dict) and h.get("date"):
                    try:
                        date.fromisoformat(str(h["date"])[:10])
                    except ValueError:
                        continue
                    merged[str(h["date"])[:10]] = h
        # Top-level din bhi save karo — chahe history khaali ho ya
        # wahi date ho (pehla sync history ke bina aaya tha).
        if prev.get("date"):
            keep = MEASURED + ["recovery", "auraScore", "naadiScore", "strain",
                               "chandra", "surya", "dominant", "dosha", "illnessRisk"]
            merged.setdefault(str(prev["date"])[:10],
                              {"date": str(prev["date"])[:10],
                               **{k: prev.get(k) for k in keep}})
    for e in (api_entries or []):  # API asli source hai, usi ka din jeetega
        merged[e["date"]] = {k: v for k, v in e.items() if not k.startswith("_")}
    merged[today_iso] = entry
    return [merged[d] for d in sorted(merged)][-365:]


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


LABELS = {"hrvMs": "HRV", "breathPerMin": "Saans rate", "restingHr": "Resting heart rate",
          "stress": "Stress", "bodyBattery": "Body Battery", "sleepScore": "Sleep score",
          "sleepMinutes": "Neend ka samay", "steps": "Steps"}


def build_insights(d, scores, history, bases):
    """Engine insights — page sirf dikhayegi, faisla yahin asli data se banta hai."""
    present = [k for k in MEASURED if d.get(k) is not None]
    missing = [LABELS[k] for k in MEASURED if d.get(k) is None]
    out = {"dataQuality": round(100 * len(present) / len(MEASURED)), "missing": missing,
           "decision": None, "why": None, "morning": [], "simple": None, "trend": {}}
    prev = [h for h in history if h.get("auraScore") is not None]
    if len(prev) >= 2 and scores["auraScore"] is not None:
        out["trend"]["auraDelta"] = scores["auraScore"] - prev[-2]["auraScore"]
    b7 = bases.get("7", {})
    if b7.get("ready") and b7.get("hrvMs") is not None and d.get("hrvMs") is not None:
        out["trend"]["hrvVs7DayAvg"] = round(d["hrvMs"] - b7["hrvMs"], 1)
    if scores["recovery"] is None:
        out["decision"] = "Insight ke liye data unavailable hai."
        out["simple"] = "Watch sync karo — data aate hi aaj ka faisla yahan ayega."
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
    return out


def build_output(prev, measured, today_iso, synced_at, api_entries=None):
    scores = analyse(measured)
    entry = {"date": today_iso,
             **{k: measured.get(k) for k in MEASURED},
             "recovery": scores["recovery"], "auraScore": scores["auraScore"],
             "naadiScore": scores["naadiScore"], "strain": scores["strain"],
             "chandra": scores["chandra"], "surya": scores["surya"],
             "dominant": scores["dominant"], "dosha": scores["dosha"],
             "illnessRisk": scores["illnessRisk"]}
    history = merge_history(prev, today_iso, entry, api_entries)
    bases = baselines(history, today_iso)
    return {
        "source": "garmin-personal-api",
        "device": "Garmin Forerunner 165",
        "date": today_iso,
        "syncedAt": synced_at,
        **{k: (round(v, 1) if isinstance(v, float) else v) for k, v in measured.items()},
        **scores,
        "history": history,
        "historyMeta": {"savedDays": len(history),
                        "firstDate": history[0]["date"] if history else None,
                        "lastDate": history[-1]["date"] if history else None,
                        "autoSave": "Roz subah 7 + shaam 7 baje IST auto sync; "
                                    "har date ka data history mein save hota hai (365 din)."},
        "baselines": bases,
        "insights": build_insights(measured, scores, history, bases),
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
    summaries = sleep = hrv = battery = stress = None
    with PersonalApiAuthenticator() as auth:
        token = auth.obtain_token(api_key)
    with GarminPersonalApiClient(token.access_token) as client:
        for window in (90, 30, 14):  # bada window na chale toh chhota — sync rukna nahi chahiye
            s_, e_ = (today - timedelta(days=window - 1)).isoformat(), today.isoformat()
            try:
                summaries = client.get_daily_summaries(s_, e_)
                sleep = client.get_daily_sleep_summaries(s_, e_)
                hrv = client.get_daily_hrv_summaries(s_, e_)
                break
            except Exception:
                if window == 14:
                    raise
        try:
            battery = client.get_daily_body_battery(s_, e_)
        except Exception:
            battery = []
        try:
            stress = client.get_daily_stress(s_, e_)
        except Exception:
            stress = []

    api_entries = history_from_api(summaries, sleep, hrv, battery, stress)
    complete = [en for en in api_entries if en["_scores"]["recovery"] is not None]
    if complete:  # sabse naya poora din — aaj adhura ho toh kal ka poora sach dikhega
        chosen = complete[-1]
        measured, data_date = chosen["_measured"], chosen["date"]
    elif api_entries:
        chosen = api_entries[-1]
        measured, data_date = chosen["_measured"], chosen["date"]
    else:  # date field na mile toh purana tareeka
        measured = measured_for(latest(summaries), latest(sleep), latest(hrv),
                                latest(battery), latest(stress))
        data_date = today.isoformat()
    e = data_date
    prev = None
    if OUT.exists():
        try:
            prev = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:
            prev = None
    out = build_output(prev, measured, e,
                       datetime.now(IST).isoformat(timespec="minutes"), api_entries)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Sync ho gaya: {e} Aura {out['auraScore']} Naadi {out['naadiScore']} "
          f"{out['dominant']} {out['chandra']}% Risk {out['illnessRisk']} "
          f"History {len(out['history'])} din")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
