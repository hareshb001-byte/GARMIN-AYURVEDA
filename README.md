# NADI VED 2.0 — Ancient Wisdom · Modern Intelligence

Garmin Forerunner 165 ka health-first animated dashboard.
Recovery, Sleep, HRV, Resting HR, saans, stress, Body Battery aur roz ka
history upar hai; Aura, Chandra-Surya aur Vata-Pitta-Kapha neeche
traditional interpretation ke roop mein alag chinhit hain.

Site: https://hareshb001-byte.github.io/GARMIN-AYURVEDA/

## Accuracy rules

- Sirf Garmin measured data; manual entry nahi, fake number nahi.
- Jo signal nahi mila woh `null` / "Data unavailable" hai.
- Recovery = Sleep 30% + HRV 30% + Resting HR 15% + Saans 10% +
  Body Battery 10% + Stress 5%.
- HRV pehle Garmin balanced range se, phir apne pichhle dinon ke median
  baseline se judge hota hai. Baseline kam ho toh confidence Low saaf dikhta hai.
- Health/illness signal ek number se nahi banta; personal baseline se kai
  adverse badlav (HRV, Resting HR, saans, sleep, stress) ek saath dekhe jate hain.
- History har date ka ek entry, 365 din tak auto save; purana data delete nahi hota.
- Dosha/Chandra-Surya/Aura traditional andaza hai, medical diagnosis nahi.

## Data flow

Garmin 165 → Garmin Connect → GitHub Actions (roz 7 AM / 7 PM IST) →
`scripts/sync_garmin.py` official Garmin Personal API se pichhle 31 din tak
ke summaries la kar history/baseline/insights banata hai →
`data/garmin.json` → ye page.

API key sirf GitHub secret `GARMIN_PERSONAL_API_KEY` mein hai.
Password/key kabhi repo ya chat mein nahi dalna.

Garmin 165 mein skin temperature nahi hai. Ye wellness guidance hai,
medical diagnosis nahi; lakshan ho toh doctor.

## 2.0 upgrades

- Premium mobile dashboard (Home · Health · History · Nadi tabs preserved)
- Advanced HRV + respiration pattern vs personal baseline
- Body Battery / recovery intelligence, sleep + stress trends
- Chandra/Surya + Vata/Pitta/Kapha traditional interpretation (alag chinhit)
- Seven Chakra educational meditation module
- AI Morning + Evening Wellness Reports (engine insights se)
- Guided breathing/meditation tracker (session phone localStorage mein)
- 7/30/90-day analytics, data quality + confidence
- Personalized lifestyle recommendations asli data se
