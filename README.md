# NADI VED — Nadi Analysis Engine

**HRV + Breath + Physiological pattern analysis**
**Nadi Ved Wellness Report — Personalized state analysis**

Focus: **Spiritual progress + Aura extend.** Manual entry kuch nahi —
sab chuni hui watch — Garmin ya Apple Watch — ke sensor / HRV / breathing data se auto.

## Kya hai isme

- **Watch Connect Karo** — do option: **Garmin** (Forerunner 165 · Garmin Connect) aur **Apple Watch** (iPhone · Apple Health). Ek samay par ek main watch; tap karne par uska connect tareeka dikhta hai aur choice yaad rehti hai

- **Recovery / Strain / Sleep rings** (Whoop-style theme: kaala, hara, laal, neela)
- **Aura Score** — roz aura badha ya gira
- **Nadi Analysis Engine** — HRV + saans + body pattern mila kar state
- **Naadi Score** — Ayurveda naadi ka digital andaz
- **Chandra / Surya Nadi** — saans, HRV aur heart rate pattern se spiritual andaz
- **Ayurveda Dosha Haal** — Vata / Pitta / Kapha
- **Garmin Coach** — aaj ka faisla, kyun, 3 priority, din ka plan,
  diet, vitamins/supplement ki sachi salah
- **Nadi Ved Wellness Report** — personalized state, ek report mein
- **Bimari Warning** — HRV gira + saans badli + RHR bada = 1–2 din pehle alert
- **Spiritual Progress 7 din** — jaap tracker nahi hai

## Files

| File | Kaam |
|---|---|
| `index.html` | Pura dashboard (single file, GitHub Pages ready) |
| `assets/engine.js` | Nadi Analysis Engine logic |
| `data/sample-garmin.json` | Sample demo data (asli data nahi) |
| `.nojekyll` | GitHub Pages ke liye |

## GitHub par lagana (jab bolo tab)

1. GitHub par naya repo banao (naam sujhaya: `nadi-ved`)
2. Is folder ki saari files repo mein dalo
3. Settings → Pages → Branch `main`, folder `/(root)` → Save
4. Link milega: `https://<username>.github.io/nadi-ved/`

> Abhi publish nahi kiya gaya hai — ye sirf preview + taiyaar files hain.
> Repo banana tumhare haath mein hai; Muse GitHub App naya repo nahi bana sakta.

## Asli watch auto-sync (agla step)

- **Garmin:** Garmin Connect ki secure permission se sync hoga — HRV, saans, stress, Body Battery, neend
- **Apple Watch:** data iPhone ke Apple Health se aayega; website seedha watch se nahi jud sakti, isliye iPhone app / shortcut setup lagega. Apple mein Body Battery nahi hota — Recovery/Aura HRV + neend + heart rate se banega
- Kisi bhi account ka password/token **kabhi repo ya chat mein nahi** dalna
- Sync secure tareeke se hoga, phir roz ka data
  `data/sample-garmin.json` ki jagah asli values se update hoga
- Baseline (7–14 din) banne par Chandra/Surya, Dosha aur
  bimari warning aur sahi honge

## Sachi baat

Ye spiritual / wellness andaza hai, **medical diagnosis nahi**.
Garmin Forerunner 165 mein skin temperature nahi hai, isliye bimari
signal HRV + saans + resting heart rate + neend se pakda jayega.
Supplement hamesha khoon test aur doctor ke baad.
