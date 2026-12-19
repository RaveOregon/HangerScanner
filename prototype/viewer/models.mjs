// Product-model rendering for the viewer. Input: the manifest from prototype/model_assets.py.
// Conventions (no axis flip anywhere): manifest and Three.js are both right-handed; the viewer
// uses Z up (camera.up = +Z) like URDF/REP-103, so URDF matrices are used as-is. Lengths are metres.
// Matrices are row-major 4x4 arrays of 16 numbers (same as the manifest, same as THREE.Matrix4.set).
// The first half is pure math (node-testable, no THREE); buildModels() takes THREE as an argument.

// ---------------------------------------------------------------- pure math
export const I4 = () => [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
export const flat = m => (Array.isArray(m[0]) ? m.flat() : m);

export function mul(a, b) {
  a = flat(a); b = flat(b);
  const o = new Array(16).fill(0);
  for (let r = 0; r < 4; r++) for (let c = 0; c < 4; c++) {
    for (let k = 0; k < 4; k++) o[4 * r + c] += a[4 * r + k] * b[4 * k + c];
  }
  return o;
}

export function axisAngle(axis, q) {
  const n = Math.hypot(...axis) || 1, [x, y, z] = axis.map(v => v / n);
  const c = Math.cos(q), s = Math.sin(q), t = 1 - c;
  return [t * x * x + c, t * x * y - s * z, t * x * z + s * y, 0,
          t * x * y + s * z, t * y * y + c, t * y * z - s * x, 0,
          t * x * z - s * y, t * y * z + s * x, t * z * z + c, 0,
          0, 0, 0, 1];
}

export const scaleM = s => [s[0], 0, 0, 0, 0, s[1], 0, 0, 0, 0, s[2], 0, 0, 0, 0, 1];
export const apply = (m, p) => [0, 1, 2].map(r => m[4 * r] * p[0] + m[4 * r + 1] * p[1] + m[4 * r + 2] * p[2] + m[4 * r + 3]);
export const det3 = m => m[0] * (m[5] * m[10] - m[6] * m[9]) - m[1] * (m[4] * m[10] - m[6] * m[8]) + m[2] * (m[4] * m[9] - m[5] * m[8]);

/** root_from_link for every link at joint values `pose` ({joint_name: radians}). */
export function fkLinks(product, pose = {}) {
  const out = {}, joints = product.joints || [];
  const children = new Set(joints.map(j => j.child));
  for (const l of product.links) if (!children.has(l.name)) out[l.name] = I4();
  for (let pass = 0; pass <= joints.length; pass++) {
    for (const j of joints) {
      if (out[j.parent] && !out[j.child]) {
        const o = j.origin, [r, p, y] = o.rpy;
        // URDF rpy: R = Rz(y) Ry(p) Rx(r)
        let T = mul(mul(axisAngle([0, 0, 1], y), axisAngle([0, 1, 0], p)), axisAngle([1, 0, 0], r));
        T[3] = o.xyz[0]; T[7] = o.xyz[1]; T[11] = o.xyz[2];
        const q = pose[j.name] || 0;
        if (q && j.axis && (j.type === 'continuous' || j.type === 'revolute')) T = mul(T, axisAngle(j.axis, q));
        out[j.child] = mul(out[j.parent], T);
      }
    }
  }
  return out;
}

/** Shape matrix in link frame: visual/collision origin, then the mesh scale (mm -> m for PhoXi). */
export const shapeMatrix = s => mul(s.origin_matrix, s.type === 'mesh' ? scaleM(s.scale) : I4());

export function parseSTL(buf) {
  const dv = new DataView(buf), n = dv.getUint32(80, true);
  if (buf.byteLength === 84 + 50 * n) {
    const pos = new Float32Array(n * 9);
    for (let i = 0; i < n; i++) for (let k = 0; k < 9; k++) pos[9 * i + k] = dv.getFloat32(84 + 50 * i + 12 + 4 * k, true);
    return pos;
  }
  const txt = new TextDecoder().decode(buf), v = [];
  for (const m of txt.matchAll(/vertex\s+(\S+)\s+(\S+)\s+(\S+)/g)) v.push(+m[1], +m[2], +m[3]);
  if (!v.length) throw new Error('not a binary or ascii STL');
  return new Float32Array(v);
}

export function boundsOf(pos, m = I4()) {
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < pos.length; i += 3) {
    const p = apply(m, [pos[i], pos[i + 1], pos[i + 2]]);
    for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], p[k]); hi[k] = Math.max(hi[k], p[k]); }
  }
  return { lo, hi, ext: hi.map((h, k) => h - lo[k]) };
}

export const shapeCategory = (product, link, kind) =>
  kind === 'collision' ? 'collision' : link.name === product.fov_link ? 'fov' : 'visual';

// ---------------------------------------------------------------- THREE layer
/**
 * Build all placements of a manifest.
 * loadBuf(path) -> Promise<ArrayBuffer> for a mesh path relative to assets/models.
 * Returns a handle: {group, labels:[{el,obj}], setVisible(cat,on), setLabels(on), setPose(index,pose), items}.
 */
export async function buildModels(THREE, manifest, loadBuf, labelHost) {
  const group = new THREE.Group(); group.name = 'product-models';
  const byName = Object.fromEntries(manifest.products.map(p => [p.product, p]));
  const placements = (manifest.scene && manifest.scene.placements) ||
    manifest.products.map((p, i) => ({ product: p.product, label: p.label || p.product, world_from_root: translate(0, 2 * i, 0), pose: {} }));
  const geoCache = new Map(), items = [], errors = [];
  const mats = {
    visual: new THREE.MeshStandardMaterial({ color: 0xb8bcc4, metalness: 0.2, roughness: 0.6, side: THREE.DoubleSide }),
    collision: new THREE.MeshBasicMaterial({ color: 0xff5533, wireframe: true }),
    fov: new THREE.MeshBasicMaterial({ color: 0x33ccff, transparent: true, opacity: 0.18, depthWrite: false, side: THREE.DoubleSide }),
  };
  async function geometry(path) {
    if (!geoCache.has(path)) geoCache.set(path, loadBuf(path).then(b => {
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(parseSTL(b), 3));
      g.computeVertexNormals();
      return g;
    }));
    return geoCache.get(path);
  }
  const setM = (obj, m) => { obj.matrixAutoUpdate = false; obj.matrix.set(...flat(m)); obj.matrixWorldNeedsUpdate = true; };

  for (const pl of placements) {
    const product = byName[pl.product];
    if (!product) { errors.push('placement for unknown product ' + pl.product); continue; }
    const root = new THREE.Group(); root.name = product.product; setM(root, pl.world_from_root);
    const linkObjs = {}, cats = [];
    for (const link of product.links) {
      const lo = new THREE.Group(); lo.name = link.name; root.add(lo); linkObjs[link.name] = lo;
      for (const kind of ['visual', 'collision']) for (const s of link[kind]) {
        const cat = shapeCategory(product, link, kind);
        try {
          let geo;
          if (s.type === 'mesh') geo = await geometry(s.mesh);
          else { geo = new THREE.CylinderGeometry(s.radius_m, s.radius_m, s.length_m, 24); geo.rotateX(Math.PI / 2); } // URDF cylinder axis is z
          const mesh = new THREE.Mesh(geo, mats[cat]); setM(mesh, shapeMatrix(s));
          mesh.userData = { cat, product: product.product, link: link.name };
          lo.add(mesh); cats.push(mesh);
        } catch (e) { errors.push(product.product + '/' + link.name + ': ' + e.message); }
      }
    }
    const item = { product, placement: pl, root, linkObjs, meshes: cats, pose: pl.pose || {} };
    const apply_ = () => { const f = fkLinks(product, item.pose); for (const [n, o] of Object.entries(linkObjs)) setM(o, f[n] || I4()); };
    item.apply = apply_; apply_();
    if (labelHost) {
      const el = document.createElement('div');
      el.className = 'mlabel'; el.textContent = pl.label || product.product;
      labelHost.appendChild(el);
      const anchor = new THREE.Object3D(); anchor.position.set(0, 0, 0.35); root.add(anchor);
      item.label = { el, anchor };
    }
    group.add(root); items.push(item);
  }
  const v = new THREE.Vector3();
  return {
    group, items, errors,
    setVisible(cat, on) { for (const it of items) for (const m of it.meshes) if (m.userData.cat === cat) m.visible = on; },
    setLabels(on) { for (const it of items) if (it.label) it.label.el.style.display = on ? '' : 'none'; },
    setPose(i, pose) { items[i].pose = pose; items[i].apply(); },
    updateLabels(camera, w, h) {
      for (const it of items) if (it.label && it.label.el.style.display !== 'none') {
        it.label.anchor.getWorldPosition(v); v.project(camera);
        const vis = v.z < 1 && group.visible;
        it.label.el.style.visibility = vis ? 'visible' : 'hidden';
        it.label.el.style.transform = `translate(${(v.x * 0.5 + 0.5) * w}px, ${(-v.y * 0.5 + 0.5) * h}px) translate(-50%,-100%)`;
      }
    },
  };
}

export const translate = (x, y, z) => [1, 0, 0, x, 0, 1, 0, y, 0, 0, 1, z, 0, 0, 0, 1];
