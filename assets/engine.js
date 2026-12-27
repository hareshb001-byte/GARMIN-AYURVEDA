// Nadi Analysis Engine — health-first, personal-baseline aware.
// Measured (Garmin) alag, traditional interpretation (Aura/Naadi/Chandra) alag.
// Jo input nahi mila, score null — fake number kabhi nahi.
// Asli engine scripts/sync_garmin.py mein chalta hai; ye usi ka JS roop hai.
export function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
const has = v => typeof v === "number" && isFinite(v);
const median = a => { const s=[...a].sort((x,y)=>x-y),m=s.length>>1; return s.length%2?s[m]:(s[m-1]+s[m])/2; };
function priorMedian(prior,key){
  const vals=(prior||[]).slice(-14).map(h=>h&&h[key]).filter(v=>has(v)&&v>0);
  return [vals.length?median(vals):null,vals.length];
}
export function analyseNadi(d, prior = []) {
  const need = ["hrvMs","breathPerMin","restingHr","stress","bodyBattery","sleepScore"];
  if (!d || need.some(k => !has(d[k])))
    return { chandra:null, surya:null, dominant:null, naadiScore:null,
             recovery:null, auraScore:null, illnessRisk:null, scoreMeta:null };
  const base={}; ["hrvMs","breathPerMin","restingHr","sleepScore","stress","bodyBattery"]
    .forEach(k=>base[k]=priorMedian(prior,k));
  const baselineDays=Math.min(...Object.values(base).map(v=>v[1]));
  let hrvComp, hrvMethod;
  if (has(d.hrvBaselineLow)&&has(d.hrvBaselineUpper)&&d.hrvBaselineUpper>d.hrvBaselineLow){
    const mid=(d.hrvBaselineLow+d.hrvBaselineUpper)/2;
    hrvComp=clamp(75+(d.hrvMs-mid)/Math.max(mid,1)*160,0,100);
    hrvMethod="Garmin HRV balanced range";
  } else if (base.hrvMs[0]&&base.hrvMs[1]>=3){
    hrvComp=clamp(72+(d.hrvMs/base.hrvMs[0]-1)*180,0,100);
    hrvMethod=`Apne pichhle ${base.hrvMs[1]} din ke HRV median se`;
  } else {
    hrvComp=clamp(60+(d.hrvMs-50)*2.2,0,100);
    hrvMethod="Provisional HRV scale — personal baseline ban raha hai";
  }
  const rhrComp=base.restingHr[0]&&base.restingHr[1]>=3
    ? clamp(78-(d.restingHr-base.restingHr[0])*7,0,100)
    : clamp(100-(d.restingHr-45)*3,0,100);
  const breathComp=base.breathPerMin[0]&&base.breathPerMin[1]>=3
    ? clamp(82-Math.abs(d.breathPerMin-base.breathPerMin[0])*14,0,100)
    : clamp(95-Math.abs(d.breathPerMin-14)*6,0,100);
  const components={sleep:Math.round(d.sleepScore),hrv:Math.round(hrvComp),
    restingHr:Math.round(rhrComp),breathing:Math.round(breathComp),
    stress:Math.round(clamp(100-d.stress,0,100)),bodyBattery:Math.round(d.bodyBattery)};
  const recovery=Math.round(clamp(.30*components.sleep+.30*components.hrv+
    .15*components.restingHr+.10*components.breathing+
    .10*components.bodyBattery+.05*components.stress,0,100));
  const chandra=Math.round(clamp(50+(15-d.breathPerMin)*7+(d.hrvMs-50)*.7+
    (55-d.restingHr)*1.2+(35-d.stress)*.25,5,95));
  const naadiScore=Math.round(clamp(.35*components.hrv+.25*components.breathing+
    .20*components.restingHr+.10*components.stress+.10*components.bodyBattery,0,100));
  const auraScore=Math.round(clamp(.45*naadiScore+.35*recovery+.20*d.sleepScore,0,100));
  const adverse=[];
  if(baselineDays>=7){
    if(d.hrvMs<=base.hrvMs[0]*.85)adverse.push("HRV usual se kam");
    if(d.restingHr>=base.restingHr[0]+4)adverse.push("Resting HR usual se zyada");
    if(d.breathPerMin>=base.breathPerMin[0]+1.5)adverse.push("Saans usual se tez");
    if(d.sleepScore<=base.sleepScore[0]-15)adverse.push("Sleep usual se kam");
    if(d.stress>=base.stress[0]+15)adverse.push("Stress usual se zyada");
  }
  const illnessRisk=baselineDays<7?"Baseline pending":
    adverse.length>=3?"High":adverse.length===2?"Watch":"Low";
  const confidence=baselineDays>=14?"High":baselineDays>=7?"Medium":"Low — baseline ban raha hai";
  return { chandra, surya:100-chandra,
    dominant:chandra>=55?"Chandra":chandra<=45?"Surya":"Santulan",
    naadiScore, recovery, auraScore, illnessRisk,
    scoreMeta:{confidence,baselineDays,components,adverseSignals:adverse,hrvMethod,
      method:"Sleep 30% + HRV 30% + Resting HR 15% + Saans 10% + Body Battery 10% + Stress 5%"} };
}
