// node _playback_test.mjs  (run from prototype/viewer; needs outputs/playback_demo/playback.json and outputs/collision_smoke/playback.json)
import fs from 'node:fs';
import * as PB from './playback.mjs';
import { mul, apply, det3, fkLinks } from './models.mjs';
let fails = 0;
const ok = (c, m) => { if (!c) { fails++; console.log('FAIL', m); } else console.log('ok  ', m); };
const near = (a, b, e = 1e-6) => Math.abs(a - b) < e;
const pb = JSON.parse(fs.readFileSync('../outputs/playback_demo/playback.json', 'utf8'));
const man = JSON.parse(fs.readFileSync('./models_manifest.json', 'utf8'));
const ids = PB.trackIds(pb);
ok(ids.length === 3, '3 tracks');
const g0 = pb.tracks.ground0;
ok(g0.poses[0].t === 0 && near(g0.poses[1].t - g0.poses[0].t, 0.5), '2 Hz sampling');
const a = PB.poseAt(g0, 3.25);
ok(a && a.p.every(Number.isFinite), 'interpolated pose finite');
ok(PB.poseAt(g0, -5) === g0.poses[0] && PB.poseAt(g0, 1e9) === g0.poses[g0.poses.length - 1], 'clamped ends');
const c = g0.captures[0];
ok(PB.activeCapture(g0, c.t + 0.1) && !PB.activeCapture(g0, c.t - 0.1) && !PB.activeCapture(g0, c.t + c.dwell_s + 0.01), 'capture window on/off');
const sm = PB.sensorMatrix(PB.poseAt(g0, c.t));
ok(near(det3(sm), 1, 1e-3), 'sensor R det +1');
const seg = PB.frustumSegments([40, 30], [0.5, 1.5], sm);
ok(seg.length === 24 && seg.every(p => p.every(Number.isFinite)), 'frustum 24 points');
const zv = PB.sensorMatrix({ p: [0, 0, 0], R: [1, 0, 0, 0, 1, 0, 0, 0, 1] });
ok(PB.frustumSegments([90, 90], [1, 2], zv)[0].every((v, k) => near(v, [-1, -1, 1][k])), '90deg near corner (-1,-1,1)');
const z = man.products.find(p => p.product === 'ZIVID_2_PLUS_L110');
const root = PB.rootForOptical(sm, z.optical_frame.base_from_optical);
const back = mul(root, z.optical_frame.base_from_optical.flat());
ok(back.every((v, k) => near(v, sm[k], 1e-9)), 'root * base_from_optical == sensor pose');
const I = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
ok(mul(sm, PB.invRigid(sm)).every((v, k) => near(v, I[k], 1e-4)), 'invRigid (R rounded to 5 dp in json)');
const gb = PB.groundBaseMatrix([1, 2, 5], Math.PI / 2);
ok(near(apply(gb, [1, 0, 0])[1], 3) && near(apply(gb, [0, 0, 0])[2], 0), 'ground base on floor, yaw applied');
ok(PB.travelled(g0, 1e9) > 5, 'ground0 travelled > 5 m: ' + PB.travelled(g0, 1e9).toFixed(2));
const plan = PB.planParts(pb, man.products);
ok(plan.gaps.some(s => /crane0 crane head/.test(s)) && plan.parts.some(p => p.role === 'base' && p.product === 'MiR250'), 'gaps named; MiR250 base used');
ok(plan.parts.filter(p => p.role === 'sensor').every(p => p.product === null), 'motioncam sensors flagged no-model (not silent)');
const mir = man.products.find(p => p.product === 'MiR250');
ok(PB.wheelJoints(mir).join() === 'left_wheel_joint,right_wheel_joint', 'wheel joints found');
const l0 = fkLinks(mir, {}), l1 = fkLinks(mir, { left_wheel_joint: 1 });
ok(l0.left_wheel_link.some((v, k) => !near(v, l1.left_wheel_link[k])), 'wheel joint changes FK');
const pz = JSON.parse(JSON.stringify(pb)); for (const t of Object.values(pz.tracks)) t.sensor_product = 'ZIVID_2_PLUS_L110';
ok(PB.planParts(pz, man.products).parts.filter(p => p.role === 'sensor').every(p => p.product === 'ZIVID_2_PLUS_L110'), 'zivid sensor maps to a real product');
const stub = JSON.parse(fs.readFileSync('../outputs/collision_smoke/playback.json', 'utf8'));
ok(PB.trackIds(stub).length === 0 && stub.gaps[0].includes('no trajectory'), 'stub states the missing trajectory');
// layout H: manifest layout_h picks real ranger/head/lidar products
{ const prods = ['RANGER_MINI_V2','CRANE_HEAD_H','HESAI_XT32'].map(product => ({ product })); const pr = PB.planParts(pb, prods, { ground_base: 'RANGER_MINI_V2', crane_head: 'CRANE_HEAD_H', lidar: 'HESAI_XT32' }); ok(pr.parts.some(p => p.role === 'lidar') && pr.parts.filter(p => p.role === 'base').every(p => p.product === 'RANGER_MINI_V2') && pr.parts.filter(p => p.role === 'head').every(p => p.product === 'CRANE_HEAD_H'), 'layout_h maps base, head and lidar'); }
// layout H proxies: Photoneo tracks fall back to the datasheet-sized proxy, labelled; T-Mac rides on the crane head
{ const prods = ['RANGER_MINI_V2','CRANE_HEAD_H','HESAI_XT32','MOTIONCAM_3D_M_PLUS_PROXY','LEICA_TMAC_PROXY'].map(product => ({ product, proxy: product.includes('PROXY') }));
  const pr = PB.planParts(pb, prods, { ground_base: 'RANGER_MINI_V2', crane_head: 'CRANE_HEAD_H', lidar: 'HESAI_XT32', motioncam: 'MOTIONCAM_3D_M_PLUS_PROXY', tmac: 'LEICA_TMAC_PROXY' });
  const mc = pr.parts.filter(p => p.role === 'sensor' && /photoneo/i.test(p.note || ''));
  ok(mc.length > 0 && mc.every(p => p.product === 'MOTIONCAM_3D_M_PLUS_PROXY' && p.label.includes('not vendor CAD')), 'motioncam track uses the labelled proxy');
  ok(pr.parts.some(p => p.role === 'tmac' && p.label.includes('not vendor CAD')), 'T-Mac proxy placed on the crane head, labelled'); }
// C3: crane bridge / hoist / cable primitives follow the crane head pose and carry the own-design label
{ const c0 = pb.tracks.crane0, tA = 0, tB = c0.poses[c0.poses.length - 1].t;
  const rA = PB.craneRig(PB.poseAt(c0, tA).p), rB = PB.craneRig(PB.poseAt(c0, tB).p);
  ok(rA.bridge && rA.hoist && rA.cable && rA.bridge.label.includes(PB.RIG_LABEL), 'crane rig primitives exist and are labelled own design');
  ok(rA.hoist.c.some((v, k) => !near(v, rB.hoist.c[k])) && rA.cable.b.some((v, k) => !near(v, rB.cable.b[k])), 'crane hoist and cable position change between t=' + tA + ' and t=' + tB);
  ok(near(rB.cable.b[2], PB.poseAt(c0, tB).p[2]) && rB.cable.a[2] > rB.cable.b[2], 'cable runs from hoist down to the head'); }
// C3: real 20-view stop-and-go cube run moves (ground0 poses change between two times), when the run folder exists
if (fs.existsSync('../outputs/c3_cube20/playback.json')) { const r = JSON.parse(fs.readFileSync('../outputs/c3_cube20/playback.json', 'utf8')), g = r.tracks.ground0;
  ok(PB.travelled(g, 1e9) > 0.1 && PB.poseAt(g, 0).p.some((v, k) => !near(v, PB.poseAt(g, r.t_end_s).p[k], 1e-3)), 'c3_cube20 ground0 moves over ' + r.t_end_s.toFixed(1) + ' s');
  ok(PB.nearestFiducial(r, [0, 0, 0]) && PB.nearestFiducial(r, [0, 0, 0]).kind === 'tls_station', 'nearestFiducial returns a fiducial'); }
else console.log('skip c3_cube20 (run folder missing)');console.log(fails ? fails + ' FAILED' : 'ALL PASSED'); process.exit(fails ? 1 : 0);
