// Counterpart of pdnav.mechanisms.trial_fit. Only registry criteria enter the export.
function trialFit(trial, profile = {}, year = new Date().getFullYear()) {
  const reasons = [];
  const eligible = "likely_eligible",
    excluded = "likely_excluded",
    review = "check_with_team";
  const known = (v) => v != null && (Array.isArray(v) || !["", "none", "unknown"].includes(String(v).toLowerCase()));
  function check(field, criterion, predicate) {
    const v = profile[field];
    const missing = !known(v) || (Array.isArray(v) && (!v.length || v.includes("unknown")));
    const match = missing ? null : predicate(v);
    reasons.push({ field, criterion, decision: match == null ? review : match ? eligible : excluded });
  }
  const ask = (field, criterion) => reasons.push({ field, criterion, decision: review });
  const [min, max] = trial.ageText.map((value) => {
    const m = /^(\d+(?:\.\d+)?)\s*(year|month|week|day)/i.exec(value || "");
    return m ? +m[1] / { year: 1, month: 12, week: 52, day: 365 }[m[2].toLowerCase()] : null;
  });
  if (min != null || max != null)
    check("age", (trial.ageText[0] || "Any age") + " – " + (trial.ageText[1] || "no maximum"), (v) =>
      typeof v !== "number" ? null : (min == null || v >= min) && (max == null || v <= max),
    );
  if (["FEMALE", "MALE"].includes(trial.sex))
    check("sex", trial.sex, (v) => String(v).toUpperCase() === trial.sex);

  const split =
    /(?:^|\n)\s*(?:key\s+)?exclusion(?:\s+criteria)?\s*[:：]?[ \t]*(?:\n|$)|\bexclusion criteria\s*[:：]/i;
  const criteria = trial.criteria || "";
  const heading = split.exec(criteria);
  const blocks = heading
    ? [criteria.slice(0, heading.index), criteria.slice(heading.index + heading[0].length)]
    : [criteria];
  blocks.forEach((block, index) => {
    const exc = index === 1;
    for (const line of block.split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/)) {
      const text = line.replace(/^[ *\-\t]+|[ *\-\t]+$/g, "");
      const flag = (field, required) => check(field, text, (v) => v === (required !== exc));
      if (
        /\bDBS\b|deep brain stimulation|neurosurgery|focused ultrasound/i.test(text) &&
        (exc || /prior|history|previous|without|no /i.test(text))
      )
        flag("dbs", !/without|no (?:prior|previous)/i.test(text));
      if (/de novo|untreated|drug.na.ve|not (?:taking|on) levodopa|levodopa.na.ve/i.test(text)) {
        if (profile.on_levodopa === false && !/not (?:taking|on) levodopa/i.test(text))
          ask("treatment history", text);
        else check("on_levodopa", text, (v) => Boolean(v) === exc);
      } else if (
        /(?:on|taking|receiving|treated with|stable dose of) (?:oral )?(?:levodopa|L[- ]dopa)/i.test(text)
      ) {
        flag("on_levodopa", true);
      }
      const optional = /with or without|regardless of|presence or absence|may (?:have|include)/i.test(text);
      if (!optional && /motor fluctuations?|wearing.off/i.test(text))
        flag("motor_fluctuations", !/without|no motor/i.test(text));
      const genes = fitGenes(text);
      if (genes.length && !optional && /carrier|mutation|variant|positive/i.test(text))
        check("genetics", text, (v) => fitGenes(v.join(" ")).some((g) => genes.includes(g)) !== exc);
      if (/Hoehn|H\s*&\s*Y/i.test(text)) {
        const range = fitStage(text);
        if (!range || /\b(?:on|off) (?:state|medication)/i.test(text)) ask("stage at assessment", text);
        else {
          const [lo, hi, left, right] = range;
          check("hoehn_yahr", text, (v) =>
            Number.isFinite(+v)
              ? ((left ? +v >= lo : +v > lo) && (right ? +v <= hi : +v < hi)) !== exc
              : null,
          );
        }
      }
      if (
        !exc &&
        /stable (?:dose|medication|treatment)|responsiveness to levodopa|limited prior exposure|doparesponsive|dyskinesia|dysphagia|functional constipation|neurocognitive|(?:MoCA|MMSE|MATTIS)\b|exercise program|scheduled for|unaided vision|seen at the|ambulat\w* independently|walk independently|not exercising regularly/i.test(
          text,
        )
      )
        ask("additional screening", text);
      const duration =
        /(?:within|at most|at least|less than|more than|≤|≥)\s*(?:the (?:past|last) )?(\d+)\s*years?/i.exec(
          text,
        );
      if (duration && /diagnos|disease duration/i.test(text)) {
        const bound = +duration[1];
        if (/^\d+$/.test(profile.diagnosis_year) && year - profile.diagnosis_year === bound)
          ask("exact diagnosis date", text);
        else
          check("diagnosis_year", text, (v) => {
            if (!Number.isInteger(+v)) return null;
            const years = year - +v;
            const within = /^(at least|≥)/i.test(duration[0])
              ? years >= bound
              : /^more than/i.test(duration[0])
                ? years > bound
                : /^less than/i.test(duration[0])
                  ? years < bound
                  : years <= bound;
            return within !== exc;
          });
      }
    }
  });
  if (!reasons.length || !["age", "sex", "diagnosis_year"].some((k) => known(profile[k])))
    ask("eligibility", "Confirm the participation criteria with the study team.");
  const fit = [excluded, review, eligible].find((d) => reasons.some((r) => r.decision === d));
  return { fit, reasons };
}
function fitGenes(text) {
  return (text.toUpperCase().match(/\b(?:LRRK2|GBA1?|PRKN|PARK2|SNCA|PINK1|PARK7|VPS35)\b/g) || []).map(
    (g) => ({ GBA: "GBA1", PARK2: "PRKN" })[g] || g,
  );
}
function fitStage(text) {
  const roman = { I: 1, II: 2, III: 3, IV: 4, V: 5 };
  text = text.replaceAll("\\", "").replace(/\b(?:IV|III|II|I|V)\b/g, (m) => roman[m]);
  const range =
    /(?:stages?\s*)?([0-5](?:\.5|\.0)?)\s*(?:[-–&]|or|to|through|and)\s*([0-5](?:\.5|\.0)?)\b/i.exec(text);
  if (range) return [+range[1], +range[2], true, true];
  const marker = /Hoehn|H\s*&\s*Y|\bHYS\b/i.exec(text);
  if (!marker) return null;
  const tail = text.slice(marker.index);
  const hit = /(?<![\d.])([0-5](?:\.5|\.0)?)(?![\d.])/.exec(tail);
  if (!hit) return null;
  const n = +hit[1];
  if (/≤|<=|less than or equal|or less|or lower|up to|at most/i.test(tail)) return [0, n, true, true];
  if (/≥|>=|greater than or equal|or higher|or above|at least/i.test(tail)) return [n, 5, true, true];
  if (/<|less than|below/i.test(tail)) return [0, n, true, false];
  if (/>|greater than|above/i.test(tail)) return [n, 5, false, true];
  return [n, n, true, true];
}
if (typeof module !== "undefined") module.exports = trialFit;
