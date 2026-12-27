import type { Formula } from "./high-school-graph";
import type { ExprAst } from "./scene-types";
import { evaluate } from "./scene-eval";

function constantInX(e: ExprAst): boolean {
  if (e.k === "num") return true;
  if (e.k === "var") return e.n !== "x";
  return "a" in e && e.a.every(constantInX);
}

/** The original AST always supplies the value (including holes). The derivative
 * is a chain-rule readout, never evidence for grading or global monotonicity. */
export function pointAt(expr: ExprAst, x: number, a: number) {
  const env = { points: {}, vars: { x, a } };
  const val = (e: ExprAst) => evaluate(e, env) ?? NaN;
  const slope = (e: ExprAst): number => {
    if (e.k === "num") return 0;
    if (e.k === "var") return Number(e.n === "x");
    if (e.k === "neg") return -slope(e.a[0]);
    if (e.k === "fn") {
      const u = val(e.a[0]), d = slope(e.a[0]);
      switch (e.f) {
        case "ln": return d / u;
        case "sin": return d * Math.cos(u);
        case "cos": return -d * Math.sin(u);
        case "tan": return d / Math.cos(u) ** 2;
        case "sqrt": return d / (2 * Math.sqrt(u));
        case "exp": return d * Math.exp(u);
        case "abs": return u === 0 ? NaN : Math.sign(u) * d;
      }
    }
    if (e.k === "op") {
      const [p, q] = e.a;
      const u = val(p), v = val(q), du = slope(p), dv = slope(q);
      switch (e.o) {
        case "+": return du + dv;
        case "-": return du - dv;
        case "*": return du * v + u * dv;
        case "/": return (du * v - u * dv) / (v * v);
        case "^": {
          if (constantInX(q)) {
            if (Number.isInteger(v)) return v === 0 ? 0 : v * u ** (v - 1) * du;
            if (u !== 0) return v * val(e) * du / u;
          }
          return u > 0 ? u ** v * (dv * Math.log(u) + v * du / u) : NaN;
        }
      }
    }
    return NaN;
  };
  const y = evaluate(expr, env);
  const d = y === null ? NaN : slope(expr);
  return { y, d: Number.isFinite(d) ? d : null };
}

// Coefficients in ascending order. Refuse divisions by variable expressions,
// except in the rational branch where the original denominator is retained.
function poly(e: ExprAst, a: number): number[] | null {
  if (e.k === "num") return [e.v];
  if (e.k === "var") return e.n === "x" ? [0, 1] : [a];
  if (e.k === "neg") return poly(e.a[0], a)?.map(c => -c) ?? null;
  if (e.k !== "op") return null;
  const p = poly(e.a[0], a), q = poly(e.a[1], a);
  if (!p || !q) return null;
  if (e.o === "+" || e.o === "-") {
    return Array.from({ length: Math.max(p.length, q.length) }, (_, i) => (p[i] ?? 0) + (e.o === "+" ? 1 : -1) * (q[i] ?? 0));
  }
  if (e.o === "/") return q.length === 1 && q[0] !== 0 ? p.map(v => v / q[0]) : null;
  const multiply = (u: number[], v: number[]) => {
    const cs = Array<number>(u.length + v.length - 1).fill(0);
    u.forEach((c, i) => v.forEach((d, j) => { cs[i + j] += c * d; }));
    return cs;
  };
  if (e.o === "*") return p.length + q.length <= 6 ? multiply(p, q) : null;
  if (q.length !== 1 || !Number.isInteger(q[0]) || q[0] < 1 || q[0] > 4 || (p.length - 1) * q[0] > 4) return null;
  let result = p;
  for (let i = 1; i < q[0]; i++) result = multiply(result, p);
  return result;
}

export const pretty = (v: number) => {
  if (v === Math.E) return "e";
  if (Math.abs(v) >= 10000 || (v !== 0 && Math.abs(v) < 0.0005)) return v.toExponential(2);
  return String(Number(v.toFixed(3)));
};

export type Chart = {
  cuts: number[]; signs: number[]; // one more open interval than interior cuts
  left?: number; hole?: number; limit?: number; slopeLimit?: number; corner?: number;
  derivative?: string;
};
function quadraticSigns(c: number, b: number, a: number): Chart {
  if (a === 0) {
    if (b === 0) return { cuts: [], signs: [Math.sign(c)] };
    return { cuts: [-c / b], signs: [-Math.sign(b), Math.sign(b)] };
  }
  const d = b * b - 4 * a * c, sign = Math.sign(a);
  if (d < 0) return { cuts: [], signs: [sign] };
  if (d === 0) return { cuts: [-b / (2 * a)], signs: [sign, sign] };
  const q = -(b + (b < 0 ? -1 : 1) * Math.sqrt(d)) / 2;
  return { cuts: [q / a, c / q].sort((x, y) => x - y), signs: [sign, -sign, sign] };
}

function splitAt(chart: Chart, x: number) {
  if (!chart.cuts.includes(x)) {
    const index = chart.cuts.filter(k => k < x).length;
    chart.cuts.splice(index, 0, x);
    chart.signs.splice(index, 0, chart.signs[index]);
  }
  return chart;
}

const isX = (e: ExprAst) => e.k === "var" && e.n === "x";
function polynomialText(cs: number[]) {
  let text = "";
  for (let i = cs.length - 1; i >= 0; i--) {
    const v = cs[i];
    if (!v) continue;
    text += v < 0 ? "−" : text ? "+" : "";
    if (!i || Math.abs(v) !== 1) text += pretty(Math.abs(v));
    text += ["", "x", "x²"][i];
  }
  return text || "0";
}

/** Only advertise a sign chart with algebraically known boundaries. */
export function signChart(e: ExprAst, a: number): Chart | null {
  const p = poly(e, a);
  if (p && p.every(c => Number.isFinite(c) && Math.abs(c) < 1e8)) {
    const c = p[1] ?? 0, b = 2 * (p[2] ?? 0), k = 3 * (p[3] ?? 0);
    if (p[4]) {
      // The cubic derivative factors as x times a quadratic.
      if (c !== 0) return null;
      const chart = splitAt(quadraticSigns(b,k,4*p[4]),0);
      const zero = chart.cuts.indexOf(0);
      chart.signs = chart.signs.map((s,i) => i <= zero ? -s : s);
      return chart;
    }
    const coeffs = [c, b, k];
    const exactDisplay = coeffs.every(x => !x || Math.abs(Number(x.toFixed(3)) / x - 1) < 1e-12);
    return { ...quadraticSigns(c, b, k), derivative: exactDisplay ? polynomialText(coeffs) : undefined };
  }
  if (e.k === "fn" && isX(e.a[0])) {
    if (e.f === "abs") return { cuts: [0], signs: [-1, 1], corner: 0 };
    if (e.f === "ln") return { cuts: [], signs: [1], left: 0, derivative: "1/x" };
    if (e.f === "sqrt") return { cuts: [], signs: [1], left: 0, derivative: "1/(2√x)" };
    if (e.f === "exp") return { cuts: [], signs: [1], derivative: "exp(x)" };
  }
  if (e.k === "op" && (e.o === "+" || e.o === "-")) {
    const right = e.o === "-" ? -1 : 1;
    for (const index of [0,1]) {
      const other = e.a[index], affine = poly(e.a[1-index],a);
      if (!affine || affine.length > 2 || !affine.every(Number.isFinite)) continue;
      const slope = (affine[1] ?? 0) * (index ? 1 : right);
      const factor = index ? right : 1;
      if (other.k === "fn" && other.f === "ln" && isX(other.a[0])) {
        return slope*factor < 0 ? { left:0, cuts:[-factor/slope], signs:[factor,-factor] } :
          { left:0, cuts:[], signs:[factor] };
      }
      if (other.k === "op" && other.o === "/" && other.a[0].k === "num" && isX(other.a[1])) {
        const c = factor*other.a[0].v;
        const chart = splitAt(quadraticSigns(-c,0,slope),0);
        return { ...chart, hole:0, limit:c === 0 ? affine[0]*(index ? 1 : right) : undefined };
      }
    }
  }
  if (e.k === "op" && e.o === "*") {
    // (b + cx + kx²) exp(mx) has the sign of its polynomial derivative factor.
    for (const index of [0,1]) {
      const exp = e.a[index], p = poly(e.a[1-index],a);
      if (!p || p.length > 3 || !p.every(Number.isFinite)) continue;
      const exponent = exp.k === "fn" && exp.f === "exp" ? exp.a[0] :
        exp.k === "op" && exp.o === "^" && exp.a[0].k === "num" && exp.a[0].v === Math.E ? exp.a[1] : null;
      const q = exponent && poly(exponent,a);
      if (!q || q.length !== 2 || !q.every(Number.isFinite)) continue;
      const [b,c=0,k=0] = p, m = q[1];
      return quadraticSigns(c + m*b,2*k + m*c,m*k);
    }
  }
  if (e.k !== "op" || e.o !== "/") return null;
  const [u, v] = e.a;
  if (isX(v) && u.k === "fn" && u.f === "ln" && isX(u.a[0])) {
    return { cuts: [Math.E], signs: [1, -1], left: 0, derivative: "(1−ln x)/x²" };
  }
  const up = poly(u, a), down = poly(v, a);
  if (!up || up.length > 4 || down?.length !== 2 || !down[1] || ![...up, ...down].every(x => Number.isFinite(x) && Math.abs(x) < 1e8)) return null;
  const [c, b = 0, k = 0, t = 0] = up, [m, n] = down;
  const hole = -m / n;
  const removable = c + hole * (b + hole * (k + hole * t)) === 0;
  if (t && !removable) return null;
  const chart = t ? quadraticSigns((k+hole*t)/n, 2*t/n, 0) : quadraticSigns(b * m - c * n, 2 * k * m, k * n);
  chart.hole = hole;
  if (removable) {
    chart.limit = (b + 2 * k * hole + 3 * t * hole ** 2) / n;
    chart.slopeLimit = (k + 3*t*hole) / n;
  }
  return splitAt(chart,hole);
}

export function plotDomain(formula: Formula, chart: Chart | null, a: number) {
  const endpoints = formula.interval ?? [];
  if (chart?.left === 0) return { x: [-0.5, Math.max(8, ...endpoints.map(x => x + .5))] as [number, number], y: (chart.cuts[0] === Math.E ? [-0.65, 1.1] : [-1, 4]) as [number, number] };
  const r = Math.min(16, Math.max(3, ...endpoints.map(x => Math.abs(x)+1), ...((chart?.cuts ?? []).map(t => Math.ceil(1.65 * Math.abs(t))))));
  const values = [...(chart?.cuts ?? []), ...endpoints].filter(x => x !== chart?.hole && Math.abs(x) <= r)
    .map(x => Math.abs(pointAt(formula.expr, x, a).y ?? 0));
  const extent = Math.max((formula.parameter || /(?:\^3|\^\(3\))/.test(formula.label)) ? 6 : 4,
    Math.min(2000,Math.ceil(1.2 * Math.max(0,...values))));
  return { x: [-r, r] as [number, number], y: [-extent, extent] as [number, number] };
}

export function calculusVariant(formula: Formula, problem: string) {
  const match = /^(\d*)x\^(?:3|\(3\))-(\d*)\*?a\*?x$/.exec(formula.label);
  if (match && Number(match[2] || 1) > 0 && Number(match[2] || 1) < 5000) {
    return "讨论 f(x)=" + match[1] + "x³−" + (2 * Number(match[2] || 1)) + "ax 的极值点个数，a 是实数。";
  }
  const chart = signChart(formula.expr,1);
  if (chart?.left === 0 && chart.cuts[0] === Math.E) {
    return problem.includes("[") ? "讨论 f(x)=ln(x)/x 的单调区间和极值。" : "求 f(x)=ln(x)/x 在 [1,e²] 上的最大值。";
  }
  return null;
}
