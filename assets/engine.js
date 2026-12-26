// Nadi Analysis Engine — HRV + Breath + Physiological pattern analysis
// Measured (Garmin) alag, traditional interpretation (Aura/Naadi/Chandra) alag.
// Jo input nahi mila, score null — fake number kabhi nahi.
// Asli engine scripts/sync_garmin.py mein chalta hai; ye usi ka JS roop hai.
export function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
const has = v => typeof v === "number" && isFinite(v);

export function analyseNadi(d) {
  const need = ["hrvMs","breathPerMin","restingHr","stress","bodyBattery","sleepScore"];
  if (!d || need.some(k => !has(d[k])))
    return { chandra:null, surya:null, dominant:null, naadiScore:null,
             recovery:null, auraScore:null, illnessRisk:null };
  const chandra = Math.round(clamp(
    50 + (15 - d.breathPerMin) * 7 + (d.hrvMs - 50) * 0.7
       + (55 - d.restingHr) * 1.2 + (35 - d.stress) * 0.25, 5, 95));
  const naadiScore = Math.round(clamp(
    0.30 * clamp(60 + (d.hrvMs - 50) * 2.5, 0, 100) +
    0.25 * clamp(95 - Math.abs(d.breathPerMin - 14) * 6, 0, 100) +
    0.20 * clamp(100 - (d.restingHr - 45) * 3, 0, 100) +
    0.15 * clamp(100 - d.stress, 0, 100) +
    0.10 * d.bodyBattery, 0, 100));
  const recovery = Math.round(clamp(
    0.35 * d.sleepScore + 0.30 * d.bodyBattery +
    0.20 * clamp(60 + (d.hrvMs - 50) * 2.5, 0, 100) +
    0.15 * clamp(100 - d.stress, 0, 100), 0, 100));
  const auraScore = Math.round(clamp(0.45 * naadiScore + 0.35 * recovery + 0.20 * d.sleepScore, 0, 100));
  const illnessRisk =
    (d.hrvMs < 42 && d.breathPerMin > 17 && d.restingHr > 60) ? "High" :
    (d.hrvMs < 48 || d.breathPerMin > 16 || d.restingHr > 58) ? "Watch" : "Low";
  return { chandra, surya: 100 - chandra,
    dominant: chandra >= 55 ? "Chandra" : (chandra <= 45 ? "Surya" : "Santulan"),
    naadiScore, recovery, auraScore, illnessRisk };
}
