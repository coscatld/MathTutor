import type { Solid } from "./high-school-graph";

export type Vec3 = [number, number, number];
export type Edge = [number, number];
export const add = (p: Vec3, q: Vec3): Vec3 => [p[0] + q[0], p[1] + q[1], p[2] + q[2]];
export const sub = (p: Vec3, q: Vec3): Vec3 => [p[0] - q[0], p[1] - q[1], p[2] - q[2]];
export const scale = (p: Vec3, k: number): Vec3 => [p[0] * k, p[1] * k, p[2] * k];
export const dot = (p: Vec3, q: Vec3) => p[0] * q[0] + p[1] * q[1] + p[2] * q[2];
export const len = (p: Vec3) => Math.hypot(...p);
export const avg = (ps: Vec3[]) => scale(ps.reduce(add), 1 / ps.length);
const unit = (v: Vec3) => scale(v, 1 / len(v));
const cross = (p: Vec3, q: Vec3): Vec3 => [p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]];
export const sameEdge = (p: Edge, q: Edge) => p.includes(q[0]) && p.includes(q[1]);

/** Convex solids with a horizontal base. Dimensions of non-box solids are for
 * illustration only. Outward normals determine visibility and interior angles. */
export function makeSolid(info: Solid, height: number) {
  const [u, v] = info.lengths;
  if (info.v !== 1 || ![u, v, height].every(n => Number.isFinite(n) && n > 0 && n <= 10000)) {
    throw new RangeError("Invalid solid dimensions");
  }
  const triangle = info.shape === "prism" || info.shape === "tetrahedron";
  const apex = info.shape === "pyramid" || info.shape === "tetrahedron";
  const base: Vec3[] = triangle ? [[0, 0, 0], [u, 0, 0], [u / 2, u * Math.sqrt(3) / 2, 0]] :
    [[0, 0, 0], [u, 0, 0], [u, v, 0], [0, v, 0]];
  if (triangle && info.baseRight !== undefined) {
    const k = info.baseRight;
    base[k] = [u,0,0];
    base[(k+1)%3] = [u,v,0];
    base[(k+2)%3] = [0,0,0];
  }
  const n = base.length;
  const tip = info.apexFoot !== undefined ? base[info.apexFoot] : avg(base);
  const pts: Vec3[] = info.trirectangular ? [[u,0,0],[0,v,0],[0,0,height],[0,0,0]] :
    [...base, ...(apex ? [tip] : base).map(p => add(p, [0, 0, height]))];
  const faces: number[][] = [base.map((_, i) => i)];
  if (!apex) faces.push(base.map((_, i) => i + n));
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n;
    faces.push(apex ? [i, j, n] : [i, j, n + j, n + i]);
  }
  const center = avg(pts);
  const normals = faces.map(f => {
    const [p, q, r] = f.map(i => pts[i]);
    const normal = unit(cross(sub(q, p), sub(r, p)));
    return dot(normal, sub(center, p)) < 0 ? normal : scale(normal, -1);
  });
  const edges: Edge[] = [], sides: number[][] = [];
  faces.forEach((f, id) => f.forEach((p, i) => {
    const edge: Edge = [p, f[(i + 1) % f.length]];
    const index = edges.findIndex(e => sameEdge(e, edge));
    if (index < 0) { edges.push(edge); sides.push([id]); }
    else sides[index].push(id);
  }));
  const radius = Math.max(...pts.map(p => len(sub(p, center))));
  const face = info.face ? faces.findIndex(f => info.face!.every(name => f.includes(info.names.indexOf(name)))) : 0;
  return { pts, edges, faces, sides, normals, center, radius, face };
}

export type Mesh = ReturnType<typeof makeSolid>;

export function linePlane(mesh: Mesh, [i, j]: Edge, face: number) {
  if (i === j || !mesh.pts[i] || !mesh.pts[j] || !mesh.faces[face]) throw new RangeError("Invalid line or plane");
  const n = mesh.normals[face], origin = mesh.pts[mesh.faces[face][0]];
  const p = mesh.pts[i], q = mesh.pts[j], direction = sub(q, p);
  const drop = (p: Vec3) => sub(p, scale(n, dot(n, sub(p, origin))));
  const a = drop(p), b = drop(q);
  const line = len(direction), rise = Math.abs(dot(n, direction)), run = len(sub(a, b));
  const eps = 1e-9 * mesh.radius;
  const relation = rise < eps ? (len(sub(a, p)) < eps ? "contained" : "parallel") : run < eps ? "normal" : "oblique";
  const right = len(sub(a, p)) < eps && relation === "oblique" ? [p, b, q] :
    len(sub(b, q)) < eps && relation === "oblique" ? [q, a, p] : null;
  return { a, b, run, rise, line, sin: rise / line, relation, right };
}

export function interiorAngle(mesh: Mesh, f: number, g: number) {
  if (mesh.faces[f].filter(i => mesh.faces[g].includes(i)).length !== 2) return null;
  return Math.acos(Math.max(-1, Math.min(1, -dot(mesh.normals[f], mesh.normals[g])))) * 180 / Math.PI;
}

/** Wedge P-AB-Q specifies two half-planes. Retain the signs of the rays
 * pointing from the common axis into each one, including obtuse angles. */
export function wedgeAngle(p: Vec3, a: Vec3, b: Vec3, q: Vec3) {
  const axis = sub(b,a);
  if (len(axis) < 1e-10) return null;
  const dir = unit(axis);
  const ray = (x: Vec3) => sub(sub(x,a),scale(dir,dot(sub(x,a),dir)));
  const u = ray(p), v = ray(q);
  if (len(u) < 1e-10 || len(v) < 1e-10) return null;
  const cosine = Math.min(1, Math.max(-1,dot(unit(u),unit(v))));
  return { center: avg([a,b]), rays: [unit(u),unit(v)], angle: Math.acos(cosine)*180/Math.PI };
}

/** Sort plane intersections about their centroid, not in edge storage order. */
export function section(mesh: Mesh, level: number, normal: Vec3 = [0,0,1]) {
  const norm = len(normal);
  if (norm < 1e-12 || !Number.isFinite(norm) || !Number.isFinite(level)) return [];
  const eps = 1e-9 * mesh.radius;
  const points: Vec3[] = [];
  const insert = (p: Vec3) => {
    if (!points.some(q => len(sub(p,q)) <= eps)) points.push(p);
  };
  for (const [i, j] of mesh.edges) {
    const a = mesh.pts[i], b = mesh.pts[j];
    const da = (dot(normal,a) - level) / norm, db = (dot(normal,b) - level) / norm;
    if (Math.abs(da) < eps) insert(a);
    if (Math.abs(db) < eps) insert(b);
    if (da * db < 0) insert(add(a,scale(sub(b,a),da/(da-db))));
  }
  if (points.length < 3) return [];
  const c = avg(points);
  const e1 = unit(sub(points[0],c)), e2 = cross(unit(normal),e1);
  const angle = (p: Vec3) => Math.atan2(dot(sub(p,c),e2), dot(sub(p,c),e1));
  return points.sort((a, b) => angle(a) - angle(b));
}

// Integer dimensions have exact radical readouts. Other measurements show a
// rounded approximation instead of inferring an exact value from floats.
function radical(square: number) {
  let n = Math.round(square), outside = 1;
  if (n <= 0 || n > 3000000 || Math.abs(square - n) > 1e-8) return null;
  for (let d = 2; d * d <= n; d++) {
    while (n % (d * d) === 0) { n /= d * d; outside *= d; }
  }
  return { outside, inside: n };
}
const rootText = (k: number, n: number) => n === 1 ? String(k) : (k === 1 ? "" : String(k)) + "√" + n;
const gcd = (x: number, y: number): number => y === 0 ? x : gcd(y, x % y);

export function distanceText(d: number, exact: boolean) {
  const r = exact && radical(d * d);
  return r ? "=" + rootText(r.outside, r.inside) : "≈" + Number(d.toFixed(4));
}
export function sineText(rise: number, line: number, exact: boolean) {
  const r = exact && radical(line * line);
  if (r && Number.isInteger(rise) && rise > 0) {
    const k = gcd(rise, r.outside), denominator = rootText(r.outside / k, r.inside);
    if (denominator === "1") return "=" + rise / k;
    return "=" + rise / k + "/" + (denominator.includes("√") && !denominator.startsWith("√") ? "("+denominator+")" : denominator);
  }
  return "≈" + Number((rise / line).toFixed(4));
}

/** Orthographic projection with a common world-up convention for Three and the
 * no-chunk fallback. Normalized output is in [-1,1] at the default zoom. */
export function projector(mesh: Mesh, yaw: number, pitch: number, three?: typeof import("./school-camera")) {
  const direction: Vec3 = [Math.sin(yaw) * Math.cos(pitch), -Math.cos(yaw) * Math.cos(pitch), Math.sin(pitch)];
  const r = mesh.radius;
  if (three) {
    const camera = new three.OrthographicCamera(-r, r, r, -r, .01 * r, 8 * r);
    camera.up.set(0, 0, 1);
    camera.position.set(...add(mesh.center, scale(direction, 4 * r)));
    camera.lookAt(...mesh.center);
    camera.updateMatrixWorld();
    return { direction, project(p: Vec3) {
      const v = new three.Vector3(...p).project(camera);
      return [v.x, -v.y];
    } };
  }
  const right: Vec3 = [Math.cos(yaw), Math.sin(yaw), 0];
  const up = cross(direction, right);
  return { direction, project(p: Vec3) {
    const rel = sub(p, mesh.center);
    return [dot(rel, right) / r, -dot(rel, up) / r];
  } };
}
