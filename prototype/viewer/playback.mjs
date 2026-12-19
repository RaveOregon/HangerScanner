// Rule 16 playback logic (pure math, node-testable, no THREE). Input: playback.json from prototype/playback_export.py.
// Matrices are row-major 4x4 arrays of 16 numbers. Frames: Z up, metres, sensor +z boresight.
import { mul, axisAngle, translate, I4, flat } from './models.mjs';

export const trackIds = pb => Object.keys((pb && pb.tracks) || {});

/** Pose at time t: position linear between samples, rotation and yaw held from the previous sample. */
export function poseAt(track, t) {
  const P = track.poses;
  if (!P.length) return null;
  if (t <= P[0].t) return P[0];
  const last = P[P.length - 1];
  if (t >= last.t) return last;
  let lo = 0, hi = P.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (P[m].t <= t) lo = m; else hi = m; }
  const a = P[lo], b = P[hi], f = (t - a.t) / (b.t - a.t || 1);
  return { t, p: a.p.map((v, k) => v + (b.p[k] - v) * f), R: a.R, yaw: a.yaw };
}

/** The capture whose window [t, t+dwell_s) contains t, else null. */
export const activeCapture = (track, t) => track.captures.find(c => t >= c.t && t < c.t + c.dwell_s) || null;

/** Sensor pose 4x4 (camera->world) from a pose sample. */
export const sensorMatrix = s => [s.R[0], s.R[1], s.R[2], s.p[0], s.R[3], s.R[4], s.R[5], s.p[1], s.R[6], s.R[7], s.R[8], s.p[2], 0, 0, 0, 1];

export function invRigid(m) {
  m = flat(m);
  const o = [m[0], m[4], m[8], 0, m[1], m[5], m[9], 0, m[2], m[6], m[10], 0, 0, 0, 0, 1];
  for (let r = 0; r < 3; r++) o[4 * r + 3] = -(o[4 * r] * m[3] + o[4 * r + 1] * m[7] + o[4 * r + 2] * m[11]);
  return o;
}

/** world_from_root so that the product's optical frame lands on the sensor pose. */
export const rootForOptical = (sensorM, baseFromOptical) => mul(sensorM, invRigid(baseFromOptical));

/** Ground bot base: on the floor (z = 0) under the sensor, heading = travel yaw. */
export const groundBaseMatrix = (p, yaw) => mul(translate(p[0], p[1], 0), axisAngle([0, 0, 1], yaw));

/** Path length travelled up to time t (m) along the sampled poses, for wheel joint angles. */
export function travelled(track, t) {
  let s = 0;
  const P = track.poses;
  for (let i = 1; i < P.length && P[i - 1].t < t; i++) {
    const b = P[i], a = P[i - 1], f = Math.min(1, (t - a.t) / (b.t - a.t || 1));
    s += f * Math.hypot(b.p[0] - a.p[0], b.p[1] - a.p[1], b.p[2] - a.p[2]);
  }
  return s;
}

/** 12 edges (24 points, LineSegments) of the sensor frustum, near and far planes, in camera frame -> world by `m`. */
export function frustumSegments(fovDeg, rangeM, m) {
  const [fx, fy] = fovDeg, [n, f] = rangeM, hx = Math.tan(fx * Math.PI / 360), hy = Math.tan(fy * Math.PI / 360);
  const ring = d => [[-hx * d, -hy * d, d], [hx * d, -hy * d, d], [hx * d, hy * d, d], [-hx * d, hy * d, d]];
  const N = ring(n), F = ring(f), seg = [];
  for (let i = 0; i < 4; i++) seg.push(N[i], N[(i + 1) % 4], F[i], F[(i + 1) % 4], N[i], F[i]);
  const M = flat(m);
  return seg.map(q => [0, 1, 2].map(r => M[4 * r] * q[0] + M[4 * r + 1] * q[1] + M[4 * r + 2] * q[2] + M[4 * r + 3]));
}

/**
 * What to draw per track. products = manifest products (by name). Returns
 * {parts:[{track, role, product|null, label, note}], gaps:[strings]} -- every part without a product is a named gap.
 */
export const PROXY_LABEL = 'DIMENSION PROXY, not vendor CAD';
export function planParts(pb, products, layoutH = null) {
  const H = layoutH || {}, have = new Set(products.map(p => p.product)), parts = [], gaps = [], seenHead = new Set();
  const proxyOf = n => products.some(q => q.product === n && q.proxy);
  for (const [sid, tr] of Object.entries(pb.tracks || {})) {
    // Photoneo MotionCam tracks (note names Photoneo, no product) use the datasheet-sized layout H proxy when the manifest has one
    const mc = H.motioncam && have.has(H.motioncam) ? H.motioncam : (H.motioncam_proxy || H.motioncam); // real mesh first, dimension proxy as fallback
    const sp = tr.sensor_product || (mc && /photoneo|motioncam/i.test(tr.sensor_product_note || '') ? mc : null);
    const sensorOk = sp && have.has(sp);
    parts.push({ track: sid, role: 'sensor', product: sensorOk ? sp : null, label: sid + (sensorOk ? (proxyOf(sp) ? ' (' + PROXY_LABEL + ')' : '') : ' (no model)'), note: tr.sensor_product_note });
    if (!sensorOk) gaps.push(sid + ' sensor: ' + (tr.sensor_product ? tr.sensor_product + ' not in manifest' : tr.sensor_product_note || 'no product model'));
    if (tr.kind === 'ground') {
      const bp = (H.ground_base && have.has(H.ground_base)) ? H.ground_base : tr.base_product;
      const ok = bp && have.has(bp);
      parts.push({ track: sid, role: 'base', product: ok ? bp : null, label: sid + ' base' + (ok ? (H.ground_base === bp ? ' (' + bp + ')' : ' (stand-in ' + bp + ')') : ' (no model)'), note: tr.base_product_note });
      if (!ok) gaps.push(sid + ' base: no model');
    } else if (!seenHead.has(tr.unit)) {
      seenHead.add(tr.unit);
      const hp = H.crane_head && have.has(H.crane_head) ? H.crane_head : null;
      parts.push({ track: sid, role: 'head', product: hp, label: tr.unit + (hp ? ' crane head (own design)' : ' crane head (no model)'), note: tr.base_product_note });
      if (hp && H.lidar && have.has(H.lidar)) parts.push({ track: sid, role: 'lidar', product: H.lidar, label: tr.unit + ' safety lidar (Hesai XT32)' });
      if (hp && H.tmac && have.has(H.tmac)) parts.push({ track: sid, role: 'tmac', product: H.tmac, label: tr.unit + ' T-Mac target (' + PROXY_LABEL + ')' });
      gaps.push(tr.unit + (hp ? ' bridge/hoist/cable (not drawn): ' : ' crane head/bridge: ') + (tr.base_product_note || 'no product model'));
    }
  }
  return { parts, gaps: [...new Set(gaps)] };
}

/** Wheel joints of a manifest product that spin with travel (continuous joints named *wheel_joint without caster). */
export const wheelJoints = product => (product.joints || []).filter(j => j.type === 'continuous' && /wheel_joint$/.test(j.name) && !/caster/.test(j.name)).map(j => j.name);

/**
 * Crane rig primitives from a crane head position p (world, m). OWN DESIGN, illustrative boxes and a line, not a vendor model:
 * the sim has no bridge, hoist or cable geometry. bridgeZ = height of the girder; spanY = girder length along y (centred on cy).
 * Bridge girder moves in x with the head, hoist trolley moves in y along it, cable hangs from hoist to the head.
 */
export const RIG_LABEL = 'OWN DESIGN, not vendor CAD';
export function craneRig(p, o = {}) {
  const bridgeZ = o.bridgeZ ?? Math.max(p[2] + 2, 6), span = o.spanY ?? 12, cy = o.cy ?? 0;
  return {
    bridge: { c: [p[0], cy, bridgeZ], s: [0.5, span, 0.5], label: 'crane bridge (' + RIG_LABEL + ')' },
    hoist: { c: [p[0], p[1], bridgeZ - 0.45], s: [0.7, 0.7, 0.4], label: 'hoist trolley (' + RIG_LABEL + ')' },
    cable: { a: [p[0], p[1], bridgeZ - 0.65], b: [p[0], p[1], p[2]], label: 'cable (' + RIG_LABEL + ')' },
    head: p.slice(),
  };
}

/** Fiducial nearest to point q (default: none). Returns the fiducial or null. */
export function nearestFiducial(pb, q) {
  let best = null, bd = Infinity;
  for (const f of (pb && pb.fiducials) || []) { const d = Math.hypot(f.xyz[0] - q[0], f.xyz[1] - q[1], f.xyz[2] - q[2]); if (d < bd) { bd = d; best = f; } }
  return best;
}
