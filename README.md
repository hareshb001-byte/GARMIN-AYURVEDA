# NADI VED — Body Growth · Neend · Early Signal

Garmin Forerunner 165 ka focused animated dashboard. Sirf teen important
cheezein, clutter nahi:

1. **Neend Perfect Track** — sleep score, samay, usual, 7 raat ki lay,
   aaj raat ka lakshya.
2. **Bimari Early Signal** — HRV, Resting HR, saans, neend, stress aur
   Body Battery apne personal usual se ek saath badle toh pehla sanket.
3. **Body Growth** — Neend/HRV/Recovery ka 7-din trend pichhle 7 din se,
   Body Battery, Strain, Steps aur aaj ka growth kadam.

Site: https://hareshb001-byte.github.io/GARMIN-AYURVEDA/

## Accuracy rules

- Sirf Garmin measured data; manual entry nahi, fake number nahi.
- Jo signal nahi mila woh "Data unavailable" hai.
- Recovery = Sleep 30% + HRV 30% + Resting HR 15% + Saans 10% +
  Body Battery 10% + Stress 5%.
- Early Signal ek number se nahi banta; personal baseline (7+ din) se kai
  adverse badlav ek saath dekhe jate hain. Baseline kam ho toh saaf
  "Baseline ban raha hai" dikhta hai.
- History har date ka ek entry, 365 din tak auto save; purana data
  delete nahi hota. Page par sirf Neend · HRV · Recovery dikhta hai.
- Ye wellness sanket hai, medical diagnosis nahi. Lakshan ho toh doctor.
- Garmin 165 mein skin temperature nahi hai.

## Data flow

Garmin 165 → Garmin Connect → GitHub Actions (roz 7 AM / 7 PM IST) →
`scripts/sync_garmin.py` official Garmin Personal API se pichhle dinon ke
summaries la kar history/baseline/insights banata hai →
`data/garmin.json` → ye page.

API key sirf GitHub secret `GARMIN_PERSONAL_API_KEY` mein hai.
Password/key kabhi repo ya chat mein nahi dalna.
