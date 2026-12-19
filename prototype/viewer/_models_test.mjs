// node _models_test.mjs [out.json]  -- checks models.mjs math + buildModels against models_manifest.json.
// Run from prototype/viewer. No THREE needed: buildModels runs against a tiny fake THREE.
import fs from 'node:fs';
import { execFileSync } from 'node:child_process';
import * as M from './models.mjs';

const ROOT = '../../assets/models/';
const man = JSON.parse(fs.readFileSync('./models_manifest.json', 'utf8'));
const prod = n => man.products.find(p => p.product === n);
const out = { checks: {}, details: {} };
const ok = (name, cond, detail) => { out.checks[name] = !!cond; if (detail !== undefined) out.details[name] = detail; if (!cond) process.exitCode = 1; };
const close = (a, b, t = 1e-6) => a.length === b.length && a.every((v, i) => Math.abs(v - b[i]) <= t);
const col = (m, c) => [m[c], m[4 + c], m[8 + c]];
const stl = p => M.parseSTL(fs.readFileSync(ROOT + p).buffer.slice(0));
const stlBuf = p => { const b = fs.readFileSync(ROOT + p); return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength); };
const link = (p, n) => p.links.find(l => l.name === n);

// 1. syntax
for (const f of ['models.mjs', 'summary.mjs']) { execFileSync(process.execPath, ['--check', f]); }
const html = fs.readFileSync('./index.html', 'utf8');
const script = html.match(/<script type="module">([\s\S]*?)<\/script>/)[1];
fs.writeFileSync('_index_module.tmp.mjs', script);
try { execFileSync(process.execPath, ['--check', '_index_module.tmp.mjs']); ok('syntax: models.mjs, summary.mjs, index.html module script', true); }
catch (e) { ok('syntax: index.html module script', false, String(e.stderr)); }
fs.unlinkSync('_index_module.tmp.mjs');
for (const id of ['mVis', 'mCol', 'mFov', 'mLab', 'mGo', 'mScene', 'mInfo']) ok('index.html has #' + id, html.includes('id="' + id + '"'));
ok('index.html keeps cloud/run-log loaders', ['plyFile', 'logFile', 'scoreFile', 'runGo', 'plyGo'].every(i => html.includes('id="' + i + '"')) && html.includes('showCloud(parsePLY'));

// 2. FK zero pose == python trimesh root_from_link; handedness (det +1) for every transform
let fkMax = 0, nDet = 0, badDet = 0;
for (const p of man.products) {
  const fk = M.fkLinks(p);
  for (const l of p.links) {
    for (let i = 0; i < 16; i++) fkMax = Math.max(fkMax, Math.abs(fk[l.name][i] - l.root_from_link.flat()[i]));
    for (const s of [...l.visual, ...l.collision]) { nDet++; if (M.det3(M.shapeMatrix(s)) <= 0) badDet++; if (s.type === 'mesh' && !(s.scale.every(v => v > 0))) badDet++; }
    nDet++; if (Math.abs(M.det3(fk[l.name]) - 1) > 1e-6) badDet++;
  }
}
ok('FK zero pose matches python root_from_link (max abs err < 1e-6)', fkMax < 1e-6, { max_abs_err: fkMax });
ok('all link frames are proper rotations (det=+1) and mesh scales positive: no mirroring, Three.js is right-handed like URDF', badDet === 0, { checked: nDet });

// 3. Zivid: metres, optical frame, FOV orientation vs optical frame (source frames)
const zres = {};
for (const name of ['ZIVID_2_PLUS_M130', 'ZIVID_2_PLUS_M60', 'ZIVID_2_PLUS_L110', 'ZIVID_3_XL250']) {
  const p = prod(name), fk = M.fkLinks(p), base = link(p, 'base_link'), fovL = link(p, 'fov_mesh_frame');
  const vis = base.visual[0], fov = fovL.visual[0];
  const vb = M.boundsOf(stl(vis.mesh), M.shapeMatrix(vis));
  const O = fk.optical_frame;
  const pos = stl(fov.mesh), mat = M.mul(fk.fov_mesh_frame, M.shapeMatrix(fov));
  let c = [0, 0, 0], n = 0, zmin = Infinity, zmax = -Infinity;
  for (let i = 0; i < pos.length; i += 3) {
    const w = M.apply(mat, [pos[i], pos[i + 1], pos[i + 2]]).map((v, k) => v - O[4 * k + 3]);
    c = c.map((v, k) => v + w[k]); n++;
    const z = w[0] * O[2] + w[1] * O[6] + w[2] * O[10]; zmin = Math.min(zmin, z); zmax = Math.max(zmax, z);
  }
  c = c.map(v => v / n);
  const cl = Math.hypot(...c), cosZ = (c[0] * O[2] + c[1] * O[6] + c[2] * O[10]) / cl;
  const zAxis = col(O, 2);
  zres[name] = { visual_extent_m: vb.ext.map(v => +v.toFixed(4)), optical_z_in_base: zAxis.map(v => +v.toFixed(3)), fov_centroid_cos_to_optical_z: +cosZ.toFixed(4), fov_depth_range_m: [+zmin.toFixed(3), +zmax.toFixed(3)] };
  ok(name + ': visual mesh is metre-sized (all extents < 0.4 m)', Math.max(...vb.ext) < 0.4 && Math.max(...vb.ext) > 0.1);
  ok(name + ': FOV centroid lies on optical +z axis (cos>0.999)', cosZ > 0.999);
  ok(name + ': FOV starts in front of the lens (zmin>0) and reaches > 0.5 m', zmin > 0 && zmax > 0.5);
  ok(name + ': optical z axis points along base +x (camera looks forward, within 3 deg tilt)', zAxis[0] > 0.998);
}
out.details.zivid_fov_orientation = zres;

// 4. PhoXi mm -> m
for (const [n, len] of [['PhoXi_S', 0.2956], ['PhoXi_M', 0.4156]]) {
  const p = prod(n), v = link(p, 'scanner').visual[0], raw = M.boundsOf(stl(v.mesh)), m = M.boundsOf(stl(v.mesh), M.shapeMatrix(v));
  ok(n + ': raw STL is millimetres (max extent > 100) and shapeMatrix scales to metres', Math.max(...raw.ext) > 100 && Math.abs(Math.max(...m.ext) - len) < 2e-3, { raw_max_mm: +Math.max(...raw.ext).toFixed(1), metres_max: +Math.max(...m.ext).toFixed(4) });
  ok(n + ': JS bounds equal python manifest bounds_link_m', close(m.ext.map(v => +v.toFixed(6)), v.bounds_link_m.extent, 2e-6));
}

// 5. MiR: metre size, joint poses move wheel/caster links as expected
{
  const p = prod('MiR250'), b = link(p, 'base_link').visual[0], bb = M.boundsOf(stl(b.mesh), M.shapeMatrix(b));
  ok('MiR250 base mesh extents ~0.80 x 0.58 m', Math.abs(bb.ext[0] - 0.8) < 0.01 && Math.abs(bb.ext[1] - 0.58) < 0.01, bb.ext);
  const scene = man.scene, pose = scene.placements.find(x => x.product === 'MiR250').pose;
  const zero = M.fkLinks(p), posed = M.fkLinks(p, pose);
  const th = pose.left_wheel_joint, wl = col(posed.left_wheel_link, 0);
  ok('left wheel spin about +y: x axis becomes (cos,0,-sin)', close(wl, [Math.cos(th), 0, -Math.sin(th)]), { wl });
  ok('wheel spin leaves wheel centre in place', close([3, 7, 11].map(i => posed.left_wheel_link[i]), [3, 7, 11].map(i => zero.left_wheel_link[i])));
  const q = pose.fl_caster_rotation_joint;
  const rot = col(posed.fl_caster_rotation_link, 0);
  ok('caster rotation about +z: x axis becomes (cos,sin,0)', close(rot, [Math.cos(q), Math.sin(q), 0]), { rot });
  const j = p.joints.find(x => x.name === 'fl_caster_wheel_joint');
  const off = j.origin.xyz, expect = [Math.cos(q) * off[0] - Math.sin(q) * off[1], Math.sin(q) * off[0] + Math.cos(q) * off[1], off[2]];
  const hub = [3, 7, 11].map(i => posed.fl_caster_rotation_link[i]);
  const got = [3, 7, 11].map(i => posed.fl_caster_wheel_link[i]).map((v, k) => v - hub[k]);
  ok('caster wheel swings around the hub with caster rotation (offset rotated by q about z)', close(got.slice(0, 2), expect.slice(0, 2), 1e-6) && Math.abs(got[2] - expect[2]) < 1e-6, { got, expect });
  const angles = ['fl', 'fr', 'bl', 'br'].map(k => pose[k + '_caster_rotation_joint']);
  ok('test pose shows 4 distinct caster angles and both drive wheels turned', new Set(angles.map(a => a.toFixed(2))).size === 4 && Math.abs(pose.left_wheel_joint) > 0.3 && Math.abs(pose.right_wheel_joint) > 0.3, angles);
  ok('every pose joint exists and is continuous', Object.keys(pose).every(k => p.joints.some(x => x.name === k && x.type === 'continuous')));
}

// 6. scene layout
{
  const names = new Set(man.products.map(p => p.product));
  ok('scene: every placement references a product, all 7 products placed', man.scene.placements.every(x => names.has(x.product)) && man.scene.placements.length === 7 && man.scene.up === 'z');
  const ys = man.scene.placements.map(x => x.world_from_root[7] + ',' + x.world_from_root[3]);
  ok('scene: placements do not coincide', new Set(ys).size === ys.length);
  ok('scene placements are proper rotations', man.scene.placements.every(x => Math.abs(M.det3(x.world_from_root) - 1) < 1e-6));
}

// 7. STL parser: ascii fallback + garbage
{
  const asc = new TextEncoder().encode('solid t\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1 0 0\nvertex 0 1 0\nendloop\nendfacet\nendsolid').buffer;
  ok('parseSTL reads ascii (3 vertices)', M.parseSTL(asc).length === 9);
  let threw = false; try { M.parseSTL(new Uint8Array(100).buffer); } catch (_) { threw = true; }
  ok('parseSTL rejects non-STL bytes', threw);
}

// 8. buildModels against a fake THREE (no GPU): categories, toggles, missing mesh error, pose update
{
  class O3 { constructor() { this.children = []; this.matrix = { set: (...a) => { this.m = a; } }; this.position = { set() {} }; this.visible = true; this.userData = {}; }
    add(c) { this.children.push(c); } }
  const T = { Group: O3, Object3D: O3, Mesh: class extends O3 { constructor(g, m) { super(); this.geometry = g; this.material = m; } },
    BufferGeometry: class { setAttribute(k, a) { this.pos = a; } computeVertexNormals() {} rotateX() {} },
    BufferAttribute: class { constructor(a, n) { this.array = a; this.n = n; } },
    CylinderGeometry: class { constructor(...a) { this.args = a; } rotateX() {} },
    MeshStandardMaterial: class { constructor(o) { Object.assign(this, o); } }, MeshBasicMaterial: class { constructor(o) { Object.assign(this, o); } },
    DoubleSide: 2, Vector3: class {} };
  const loads = []; const h = await M.buildModels(T, man, async p => { loads.push(p); return stlBuf(p); }, null);
  const cats = {}; h.items.forEach(it => it.meshes.forEach(m => { cats[m.userData.cat] = (cats[m.userData.cat] || 0) + 1; }));
  ok('buildModels: 7 placements, no errors', h.items.length === 7 && h.errors.length === 0, h.errors);
  ok('buildModels: visual, collision and FOV meshes created (4 FOVs)', cats.visual > 0 && cats.collision > 0 && cats.fov === 4, cats);
  h.setVisible('fov', false); h.setVisible('collision', false);
  const vis = c => h.items.flatMap(i => i.meshes).filter(m => m.userData.cat === c).every(m => m.visible);
  ok('toggle: FOV/collision hide independently of visual', !vis('fov') && !vis('collision') && vis('visual'));
  const mir = h.items.find(i => i.product.product === 'MiR250');
  const before = mir.linkObjs.fl_caster_rotation_link.m.slice();
  h.setPose(h.items.indexOf(mir), {}); const after = mir.linkObjs.fl_caster_rotation_link.m;
  ok('setPose changes caster link matrix', JSON.stringify(before) !== JSON.stringify(after));
  ok('mesh files are loaded once per path (cache)', new Set(loads).size === loads.length, { loads: loads.length });
  const bad = await M.buildModels(T, man, async p => { throw new Error('HTTP 404 ' + p); }, null);
  ok('missing mesh files are reported, not thrown, and the scene still builds', bad.errors.length > 0 && bad.items.length === 7, { errors: bad.errors.length });
}

if (process.argv[2]) fs.writeFileSync(process.argv[2], JSON.stringify(out, null, 1));
console.log(JSON.stringify(out.checks, null, 1));
console.log(Object.values(out.checks).every(Boolean) ? 'ALL OK' : 'FAILURES');
