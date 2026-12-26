// Nadi Analysis Engine
// HRV + Breath + Physiological pattern analysis
// Spiritual / wellness estimate only — not a medical diagnosis.

export function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

/**
 * @param {object} d Daily Garmin summary
 * @param {number} d.hrvMs
 * @param {number} d.breathPerMin
 * @param {number} d.restingHr
 * @param {number} d.stress
 * @param {number} d.bodyBattery
 * @param {number} d.sleepScore
 * @param {number} d.recovery
 * @param {number} d.strain
 */
export function analyseNadi(d) {
  // Chandra = slow breath + high HRV + steady heart + low stress
  const chandra = Math.round(clamp(
    50 + (15 - d.breathPerMin) * 7
       + (d.hrvMs - 50) * 0.7
       + (55 - d.restingHr) * 1.2
       + (35 - d.stress) * 0.25,
    5, 95
  ));

  const naadiScore = Math.round(clamp(
    0.30 * clamp(60 + (d.hrvMs - 50) * 2.5, 0, 100) +
    0.25 * clamp(95 - Math.abs(d.breathPerMin - 14) * 6, 0, 100) +
    0.20 * clamp(100 - (d.restingHr - 45) * 3, 0, 100) +
    0.15 * clamp(100 - d.stress, 0, 100) +
    0.10 * d.bodyBattery,
    0, 100
  ));

  // Early illness pattern: HRV down + breath up + resting HR up.
  // Baseline comparison (7-14 days) is added when real sync is connected.
  const illnessRisk =
    (d.hrvMs < 42 && d.breathPerMin > 17 && d.restingHr > 60) ? "High" :
    (d.hrvMs < 48 || d.breathPerMin > 16 || d.restingHr > 58) ? "Watch" : "Low";

  return {
    chandra,
    surya: 100 - chandra,
    dominant: chandra >= 55 ? "Chandra" : (chandra <= 45 ? "Surya" : "Santulan"),
    naadiScore,
    illnessRisk
  };
}

export function nadiVedReport(d) {
  const r = analyseNadi(d);
  return {
    title: "Nadi Ved Wellness Report",
    state: `${r.dominant}-dominant`,
    chandra: r.chandra,
    surya: r.surya,
    naadiScore: r.naadiScore,
    recovery: d.recovery,
    sleepScore: d.sleepScore,
    illnessRisk: r.illnessRisk,
    disclaimer: "Spiritual / wellness estimate only — not a medical diagnosis."
  };
}
