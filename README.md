# NADI VED — Ancient Wisdom · Modern Intelligence

Garmin Forerunner 165 · premium black / emerald / electric blue, Whoop-Oura style.
Measured Garmin data aur traditional Ayurveda interpretation alag-alag chinhit hain.
Jo data nahi mila woh "Data unavailable" hai — fake number kabhi nahi.
7/30/90 din baseline aur anomaly sirf asli jama history se bante hain.

**Focus: Spiritual progress + Aura extend.**
Sirf **Garmin Forerunner 165** ka data — manual entry kuch nahi,
sab HRV + saans + sensor data se auto.

Site: https://hareshb001-byte.github.io/GARMIN-AYURVEDA/

## Page par kya hai (simple Whoop design)

- **Recovery / Sleep / Body Battery rings** — Whoop-style, kaala theme
- **Aura Score** — recovery, neend, HRV, saans mila kar
- **Naadi** — Chandra / Surya Nadi, Naadi Score, HRV, saans, RHR, stress
- **Garmin Coach** — aaj kya karna hai, asli number ke hisaab se
- **Bimari Warning** — HRV gira + saans tez + RHR bada = pehle alert

Jaap tracker nahi hai.

## Data kaise aata hai

- `.github/workflows/garmin-sync.yml` roz subah 7 + shaam 7 baje IST chalta hai
- `scripts/sync_garmin.py` official Garmin Personal API se data la kar
  `data/garmin.json` likhta hai; page wahi padhti hai
- API key sirf GitHub secret `GARMIN_PERSONAL_API_KEY` mein hai —
  password/key kabhi repo ya chat mein nahi dalna

## Sachi baat

Ye spiritual / wellness andaza hai, **medical diagnosis nahi**.
Garmin 165 mein skin temperature nahi hai. Supplement hamesha
khoon test aur doctor ke baad.

## Data flow (asli, static nahi)
Garmin 165 → Garmin Connect → GitHub Actions (roz 7 AM / 7 PM IST, `scripts/sync_garmin.py`,
key sirf `GARMIN_PERSONAL_API_KEY` secret mein) → 90 din tak ka measured data
(HRV, saans, resting HR, stress, Body Battery, sleep) → Nadi Analysis Engine
(history, 7/30/90 baseline, anomaly, Aura/Naadi/Chandra-Surya, AI Coach insights)
→ `data/garmin.json` → ye page. Jo data nahi mila woh `null` / "Data unavailable" —
fake number kabhi nahi. Measured aur traditional interpretation har jagah alag chinhit.
