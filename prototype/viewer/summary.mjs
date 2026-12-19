// Pure run summary logic (no DOM). Used by index.html and tested in node.
// run_log.json is an array of events: start, sensor, search*, plan, done{result}. A dict log also works.

export function findKey(obj, re, depth = 0) {
  if (!obj || typeof obj !== 'object' || depth > 4) return undefined;
  for (const [k, val] of Object.entries(obj)) if (re.test(k) && val !== null && typeof val !== 'object') return val;
  for (const val of Object.values(obj)) { const r = findKey(val, re, depth + 1); if (r !== undefined) return r; }
  return undefined;
}

const isNum = x => typeof x === 'number' && isFinite(x);
const vec3 = p => Array.isArray(p) && p.length >= 3 && p.slice(0, 3).every(isNum) ? p.slice(0, 3) : null;

// Path points for playback. Looks for explicit pose lists; returns [] when the log has none.
export function extractPath(events) {
  const out = [];
  for (const e of events) {
    if (!e || typeof e !== 'object') continue;
    if (e.event === 'capture' || e.event === 'view') {
      const p = vec3(e.position || e.pos || e.xyz || (e.pose && (e.pose.position || e.pose.t)));
      if (p) out.push({ p, sensor: e.sensor || e.sensor_id });
    }
    for (const key of ['path', 'poses', 'captures', 'frames']) {
      if (Array.isArray(e[key])) for (const q of e[key]) {
        const p = vec3(q) || (q && vec3(q.position || q.pos || q.xyz || (q.pose && (q.pose.position || q.pose.t))));
        if (p) out.push({ p, sensor: q && !Array.isArray(q) ? (q.sensor || q.sensor_id) : undefined });
      }
    }
  }
  return out;
}

// Text for the three RMS cells. Legacy rms_mm is shown only when neither new metric is present.
const mm = v => typeof v === 'number' && isFinite(v) ? v.toFixed(3) + ' mm' : '-';
export function rmsDisplay(s) {
  const hasNew = isNum(s.rmsPointToMeshMm) || isNum(s.rmsSampleToCloudMm);
  return {
    pointToMesh: mm(s.rmsPointToMeshMm),
    sampleToCloud: mm(s.rmsSampleToCloudMm),
    legacy: !hasNew && isNum(s.rmsMm) ? mm(s.rmsMm) + ' (legacy rms_mm fallback)' : '-',
  };
}

export function summarize(logIn, scoreIn) {
  const events = Array.isArray(logIn) ? logIn : [logIn || {}];
  const by = n => events.filter(e => e && e.event === n);
  const last = n => by(n).pop();
  const start = last('start') || {}, plan = last('plan') || {}, done = last('done');
  const res = (done && done.result) || (Array.isArray(logIn) ? {} : logIn || {});
  const score = scoreIn || res.score || {};
  const args = start.args || {};
  const warnings = [];

  const captured = isNum(res.n_captures) ? res.n_captures : findKey(logIn, /^(num_)?captures?(_count)?$|n_captures/i);
  const planned = isNum(plan.views) ? plan.views : (isNum(res.n_planned) ? res.n_planned : undefined);
  const attempted = res.n_attempted;
  const skipped = res.n_skipped_collision;

  if (!done) warnings.push('No "done" event: run did not finish.');
  const cap = isNum(args.max_views) ? args.max_views : undefined;
  if (cap !== undefined && isNum(planned) && planned > cap) warnings.push(`Capped: plan has ${planned} views, max_views is ${cap}.`);
  if (isNum(captured) && isNum(planned) && captured < planned) warnings.push(`Captured ${captured} of ${planned} planned views.`);
  if (done && res.time_is_full_path === false) warnings.push('Time is for the captured part only, not the full path.');
  for (const k of ['partial', 'capped', 'truncated', 'hit_cap', 'timeout'])
    if (findKey(logIn, new RegExp('^' + k + '$', 'i')) === true) warnings.push(`Log flag "${k}" is true.`);

  const ids = res.sensor_ids && typeof res.sensor_ids === 'object' ? Object.keys(res.sensor_ids) : [];
  const crane = ids.filter(k => /^crane/i.test(k)).length;
  const ground = ids.filter(k => /^ground/i.test(k)).length;

  const cov = findKey(score, /^coverage_3mm$/) ?? findKey(score, /coverage/i);
  const cov100 = findKey(score, /^coverage_100mm$/);
  const rms = findKey(score, /^rms_mm$/);
  const rmsP2M = findKey(score, /^rms_point_to_mesh_mm$/);
  const rmsS2C = findKey(score, /^rms_sample_to_cloud_mm$/);
  const time = res.total_time_s ?? res.path_time_s ?? findKey(logIn, /(elapsed|duration|total_time|time_s|seconds)/i);

  return {
    partial: warnings.length > 0, warnings,
    coverage3: cov, coverage100: cov100, rmsMm: rms, rmsPointToMeshMm: rmsP2M, rmsSampleToCloudMm: rmsS2C,
    captured, planned, attempted, skipped, crane, ground, sensors: ids.length,
    timeS: time, object: res.object || args.object, mode: res.mode || args.mode,
    path: extractPath(events),
  };
}


