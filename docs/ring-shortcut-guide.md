# Ring Sleep Shortcut — Nadi Ved (Muse dependent bina)

Sach pehle: Apple Health ka data khud website/GitHub nahi jata, ye Apple ki rok hai.
Is raste me roz subah **ek tap** Shortcut par lagega, fir ring sleep khud Nadi Ved
me aa jayega. Muse ki zarurat nahi padegi. Score (91/92 wala) Apple Health
Shortcut se nahi milta, woh QRing app me hi rahega — baki sab (time, deep, light,
awake, duration) aa jayega. Fake number kabhi nahi banta.

Rasta: iPhone Shortcut → GitHub ko khabar (repository_dispatch) →
GitHub khud `scripts/ring_sleep_from_shortcut.py` chala ke
`data/ring-sleep.json` me us raat ka record jod deta hai → Nadi Ved site par dikhta hai.
Ring sleep main hai, watch sleep backup — dono alag rehte hain.

Ek-ek step karo, har step ke baad screenshot bhejo. Token chat me kabhi mat bhejo,
woh sirf tumhare phone ke Shortcut me rahega.

## Step 1 — Apna GitHub token banao (sirf is repo ke liye)
1. Phone browser me kholo: https://github.com/settings/tokens?type=beta
2. "Generate new token" dabao, naam likho: `nadi-ved-ring`
3. Expiration: 1 year (khatam ho toh naya banana padega)
4. Repository access: "Only select repositories" → `GARMIN-AYURVEDA` chuno
5. Permissions → Repository permissions → **Contents: Read and write**
6. Generate karo, token copy karke phone ke Notes me safe rakho.
   Chat me mat bhejo.

## Step 2 — GitHub workflow file lagao (ek baar)
Muse GitHub App workflow file push nahi kar sakta, ye ek file tumko paste karni hai.
1. Kholo: https://github.com/hareshb001-byte/GARMIN-AYURVEDA/new/main
2. File naam wali jagah likho: `.github/workflows/ring-sleep.yml`
3. Neeche wala pura content paste karo (Dost file bhejega: ring-sleep-shortcut.yml)
4. "Commit changes" dabao.

## Step 3 — Shortcut banao
Shortcuts app → + (naya) → naam: `Ring Sleep Nadi Ved`
Neeche wale action ek-ek karke jodo:

1. **Find Health Samples**
   - Add Filter: Type **is** `Sleep Analysis`
   - Add Filter: Start Date **is in the last** `2` days
   - Sort by: Start Date, Oldest First. Limit: band (off)
2. **List** (khali rakho) → **Set Variable** naam: `SamplesList`
3. **Repeat with Each** (Health Samples par)
   - **Format Date**: Repeat Item ka Start Date, Format: Custom,
     `yyyy-MM-dd'T'HH:mm:ssXXXXX` → Set Variable `StartText`
   - **Format Date**: Repeat Item ka End Date, wahi format → Set Variable `EndText`
   - **Dictionary**:
     - `value` = Repeat Item ka Value
     - `start` = StartText
     - `end` = EndText
   - **Add to Variable**: Dictionary ko `SamplesList` me jodo
4. **Dictionary** (payload):
   - `event_type` = `ring-sleep`
   - `client_payload` = Dictionary, uske andar `samples` = SamplesList
5. **Get Contents of URL**
   - URL: `https://api.github.com/repos/hareshb001-byte/GARMIN-AYURVEDA/dispatches`
   - Method: POST
   - Headers: `Authorization` = `Bearer TUMHARA_TOKEN`
     (Bearer ke baad space, fir Step 1 wala token)
   - Headers: `Accept` = `application/vnd.github+json`
   - Request Body: JSON → upar wala payload Dictionary
6. **Show Notification**: `Ring sleep bhej diya`

## Roz ka kaam (ek tap)
Subah QRing app kholo (ring sync ho jaye), fir Shortcut `Ring Sleep Nadi Ved`
ek tap. 1-2 minute me Nadi Ved par kal raat ka ring sleep dikhega:
https://hareshb001-byte.github.io/GARMIN-AYURVEDA/

Dhyan do:
- Shortcut chalane par pehli baar Health data ki permission mange toh Allow karo.
- Us raat ring pehna hi nahi toh naya record nahi banega, purana data safe rahega.
- Token khatam/badle toh Shortcut me Authorization wali line me naya token dalna hai.
