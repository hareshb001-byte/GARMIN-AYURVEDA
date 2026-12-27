# APEX Performance Lab

Garmin Forerunner 165 powered human performance tracker: sleep, HRV baseline,
recovery/readiness, fitness, breath, stress, nutrition guidance, rule-based
coach, history analytics. Evidence-based wellness only; not affiliated with
Dr. Andrew Huberman / Huberman Lab; not medical advice.

## Data flow
Garmin watch -> Garmin app sync -> Garmin Personal API -> GitHub Actions
(`.github/workflows/garmin-sync.yml`, 7 AM + 7 PM IST, secret
`GARMIN_PERSONAL_API_KEY`) -> `scripts/sync_garmin.py` -> `data/garmin.json`
-> static PWA (`index.html`) on GitHub Pages. No fake/demo readings are shown;
missing values render as "Data unavailable".

## Architecture notes
Current: vanilla HTML/CSS/JS PWA + on-device analytics (incremental upgrade,
working sync preserved). Supabase/PostgreSQL, auth and cloud AI require a
secure backend so API keys never ship in frontend code; schema design from the
project brief is the target model for that phase.
