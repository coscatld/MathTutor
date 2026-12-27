/** Student-input recognizer. No executable strings or model scene blocks. */
import type { ExprAst } from "./scene-types";

export type SchoolGraphProps = {
  problem: string;
  mode: "hint" | "solution" | "check" | "explore";
  onInsert?: (text: string) => void;
  onVariant?: (text: string) => void;
};
export type Formula = {
  kind: "function"; expr: ExprAst; label: string; parameter: boolean;
  fixed?: number; sign?: 1 | -1; interval?: [number, number];
};
export type Solid = {
  kind: "solid"; v: 1; shape: "cube" | "box" | "prism" | "tetrahedron" | "pyramid";
  names: string[]; given: boolean;
  lengths: [number, number, number]; target?: [number, number]; face?: string[];
  dihedral?: [number, number, number, number];
  baseRight?: number; apexFoot?: number; trirectangular?: boolean;
};
type Binary = "+" | "-" | "*" | "/" | "^";

function formulaAst(expr: string): ExprAst | null {
  const tokens: string[] = expr.match(/(?:\d+(?:\.\d+)?|\.\d+)|sqrt|abs|sin|cos|tan|exp|ln|[aexπ()+*/^-]/g) ?? [];
  if (tokens.length > 80 || tokens.join("") !== expr || !tokens.includes("x")) return null;
  let pos = 0;
  const peek = () => tokens[pos] ?? "";
  function operand(): ExprAst {
    const t = tokens[pos++];
    if (t === "(") {
      const child = parse(0);
      if (tokens[pos++] !== ")") throw Error();
      return child;
    }
    if (t === "-") return { k: "neg", a: [parse(3)] };
    if (t === "+") return parse(3);
    if (t === "x" || t === "a") return { k: "var", n: t };
    if (t === "e") return { k: "num", v: Math.E };
    if (t === "π") return { k: "num", v: Math.PI };
    if (Number.isFinite(Number(t)) && Number(t) <= 10000) return { k: "num", v: Number(t) };
    if (/^(?:ln|sin|cos|tan|exp|sqrt|abs)$/.test(t)) {
      if (peek() !== "x" && peek() !== "(") throw Error();
      return { k: "fn", f: t, a: [operand()] };
    }
    throw Error();
  }
  function parse(min: number): ExprAst {
    let value = operand();
    while (peek() && peek() !== ")") {
      const t = peek();
      const implicit = !/^[+*/^-]$/.test(t);
      const op: Binary = implicit ? "*" : t as Binary;
      const prec = op === "^" ? 4 : (op === "*" || op === "/") ? 2 : 1;
      if (prec < min) break;
      if (!implicit) pos++;
      else if (/^\d/.test(t)) throw Error();
      const right = parse(prec + Number(op !== "^"));
      value = { k: "op", o: op, a: [value, right] };
    }
    return value;
  }
  try {
    const expr = parse(0);
    return pos === tokens.length ? expr : null;
  } catch { return null; }
}

function formula(raw: string): Formula | null {
  if (/(?:概率|服从|期望|方差|系数|二项式)/.test(raw) && !/(?:函数|导数|单调|极值|图像)/.test(raw)) return null;
  if (/x\s*[<>≤≥].{0,12}时\s*[fgh]\s*\(/i.test(raw)) return null;
  const normalized = raw.toLowerCase().replace(/[−–]/g, "-").replace(/²/g, "^2").replace(/³/g, "^3")
    .replace(/⁴/g, "^4").replace(/√/g, "sqrt").replace(/（/g, "(").replace(/）/g, ")")
    .replace(/\\(?:left|right|[,!; ]|quad)/g, "").replace(/\\(?:cdot|times)|[·×]/g, "*").replace(/\\pi/g, "π")
    .replace(/\\(ln|exp|sin|cos|tan|sqrt)/g, "$1").replace(/\\[dt]?frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}/g, "(($1)/($2))")
    .replace(/\\[()[\]]|\$/g, "").replace(/\{/g, "(").replace(/\}/g, ")")
    .replace(/\|([^|]+)\|/g, "abs($1)").replace(/\s+/g, "");
  const explicit = normalized.match(/(?<![a-z0-9+\-*/])(?:[fgh]\(x\)|y)[=＝]/);
  const input = explicit ? normalized.slice(explicit.index! + explicit[0].length) :
    normalized.replace(/^(?:求|已知|函数|讨论|请|画出|画|绘制|计算|分析)+/, "");
  const label = input.split(/[，,。？?;；、\u4e00-\u9fff\[]/)[0].replace(/\.$/, "");
  if (!explicit && label === "x") return null;
  if (!label || label.length > 140) return null;
  const expr = formulaAst(label);
  if (!expr) return null;
  const formula: Formula = { kind: "function", expr, label, parameter: /a/.test(label.replace(/abs|tan/g, "")) };
  const fixed = normalized.match(/(?:^|[。；;，,]|当|若|设)a[=＝](-?\d{1,3})(?=$|[，。;；,时])/);
  if (fixed && formula.parameter) formula.fixed = Number(fixed[1]);
  const sign = normalized.match(/(?:^|[。；;，,]|当|若|设)a([<>])0(?=$|[，。;；,时])/);
  if (sign && formula.parameter) formula.sign = sign[1] === ">" ? 1 : -1;
  const bounds = normalized.match(/\[(-?\d{1,2})[,，](-?\d{1,2}|e(?:\^2)?)\]/);
  if (bounds) {
    const l = Number(bounds[1]), r = bounds[2] === "e" ? Math.E : bounds[2] === "e^2" ? Math.E ** 2 : Number(bounds[2]);
    if (l < r && l >= -15 && r <= 15) formula.interval = [l,r];
  }
  return formula;
}

const shapeMap = {
  正方体: "cube", 长方体: "box", 四面体: "tetrahedron", 三棱锥: "tetrahedron",
  三棱柱: "prism", 四棱锥: "pyramid", 棱锥: "pyramid",
} as const;
const pointNames = (s: string): string[] => s.match(/[A-Z]₁?/g) ?? [];
function solid(raw: string): Solid | null {
  if (/无盖|缺[少失]?一个面|空间直角坐标系/.test(raw)) return null;
  const input = raw.replace(/\s+|\\(?:left|right)|[{}$]/g, "").replace(/([A-Z])_?1(?!\d)/g, "$1₁")
    .replace(/['′]/g, "₁").replace(/[—−–]/g, "-");
  const match = /(正方体|长方体|四面体|三棱锥|三棱柱|四棱锥|棱锥)([A-Z₁-]*)/.exec(input);
  if (!match) return null;
  const shape = shapeMap[match[1] as keyof typeof shapeMap];
  const expected = { cube: 8, box: 8, tetrahedron: 4, pyramid: 5, prism: 6 }[shape];
  const names = pointNames(match[2]);
  if (shape === "tetrahedron" || shape === "pyramid") {
    if (names.length === expected) names.push(names.shift()!);
    else if (!names.length) names.push(...(shape === "tetrahedron" ? "ABCP" : "ABCDP"));
  } else {
    const half = expected / 2;
    if (!names.length) names.push(..."ABCD".slice(0, half));
    if (names.length === half) names.push(...names.map(n => n + "₁"));
  }
  if (names.length !== expected || new Set(names).size !== expected) return null;
  const n = "([0-9]+(?:\\.[0-9]+)?)";
  const value = (prefix: string) => {
    const digits = input.match(new RegExp(prefix + "(?:为|是|=|＝|长为|长)?" + n + "(?=$|[，。、,；;：]|厘米|米|单位|的|被|cm)"))?.[1];
    return digits && Number(digits) >= .01 && Number(digits) <= 1000 ? Number(digits) : undefined;
  };
  const edge = (i: number, j: number) => value("(?:" + names[i] + names[j] + "|" + names[j] + names[i] + ")(?:=|＝|长|为)");
  const common = value("(?:棱长|边长)") ?? value("0≤x[,，]y[,，]z≤");
  const u = edge(0, 1) ?? common;
  const v = shape === "cube" ? u : edge(0, 3) ?? edge(1, 2) ?? (/正方形/.test(input) ? common : undefined);
  const h = shape === "cube" ? u : edge(0, 4) ?? edge(1, 5) ?? edge(2, 6) ?? edge(3, 7) ?? value("高");
  const box = shape === "cube" || shape === "box";
  const line = /直线([A-Z]₁?[A-Z]₁?)/.exec(input) ??
    /(?:线段|对角线)([A-Z]₁?[A-Z]₁?)|([A-Z]₁?[A-Z]₁?)(?:与|和|到)(?:底面|平面|侧面)/.exec(input);
  const pair = pointNames(line?.[1] ?? line?.[2] ?? "").map(name => names.indexOf(name));
  const face = pointNames(input.match(/(?:平面|底面|侧面)([A-Z₁]{3,8})/)?.[1] ?? "");
  const wedge = pointNames(input.match(/二面角([A-Z]₁?-[A-Z]₁?[A-Z]₁?-[A-Z]₁?)/)?.[1] ?? "").map(p => names.indexOf(p));
  const result: Solid = {
    kind: "solid", v: 1, shape, names, lengths: box ? [u ?? 2, v ?? u ?? 2, h ?? u ?? 2] : [2, 2, 2],
    given: box && !!u && !!v && !!h && (shape !== "cube" || [edge(0, 3), edge(0, 4), common].every(k => !k || k === u)),
    target: pair.length === 2 && pair.every(i => i >= 0) && pair[0] !== pair[1] ? [pair[0], pair[1]] : undefined,
    dihedral: new Set(wedge).size === 4 && !wedge.includes(-1) ? [wedge[0], wedge[1], wedge[2], wedge[3]] : undefined,
    face: face.length >= 3 && new Set(face).size === face.length ? face :
      /(?:与|和|到)底面/.test(input) ? names.slice(0,box || shape === "pyramid" ? 4 : 3) : undefined,
  };
  if (result.given && box) {
    const edgeLengths = new Map<string,number>();
    const dimensions = [[0,1,0],[3,2,0],[0,3,1],[1,2,1]];
    for (let i = 0; i < 4; i++) dimensions.push([i,i+4,2]);
    for (const [i,j,k] of dimensions) {
      for (const offset of k === 2 ? [0] : [0,4]) {
        edgeLengths.set(names[i+offset]+names[j+offset], result.lengths[k]);
        edgeLengths.set(names[j+offset]+names[i+offset], result.lengths[k]);
      }
    }
    for (const m of input.matchAll(/([A-Z]₁?[A-Z]₁?)(?:=|＝|长为)(-?\d+(?:\.\d+)?)(?=[，。；,;]|$)/g)) {
      const known = edgeLengths.get(m[1]);
      if (known !== undefined && known !== Number(m[2])) result.given = false;
    }
  }
  if (shape === "tetrahedron" && /正四面体/.test(input)) {
    const side = common ?? 2;
    result.lengths = [side, side, side * Math.sqrt(2/3)];
    result.given = !!common;
  } else if (shape === "tetrahedron" && /两两垂直/.test(input)) {
    const rays = input.match(/([A-Z])([A-Z])、\1([A-Z])、\1([A-Z])两两垂直/);
    if (!rays || !rays.slice(1).every(k => names.includes(k))) return null;
    const order = rays.slice(2).concat(rays[1]);
    if (new Set(order).size !== 4) return null;
    result.names = order;
    result.trirectangular = true;
    const ds = input.match(/长(?:度)?分别为(\d+)、(\d+)、(\d+)(?=[，。])/);
    const equal = value("长度均为");
    const sides = order.slice(0,3).map((to,i) => ds ? Number(ds[i+1]) : equal ?? value(order[3]+to+"="));
    if (sides.every(x => x && x > 0 && x < 1000)) {
      result.lengths = sides as [number,number,number];
      result.given = true;
    }
    // Indices above referred to the original order.
    result.target = result.dihedral = undefined;
  } else if (shape === "prism" || shape === "tetrahedron") {
    const direct = /在([A-Z])处为直角/.exec(input);
    const legs = input.match(/([A-Z]{2})⊥([A-Z]{2})/);
    const corner = direct?.[1] ?? (legs ? [...legs[1]].find(k => legs[2].includes(k)) : undefined);
    const at = corner ? names.indexOf(corner) : -1;
    if (at >= 0 && at < 3) result.baseRight = at;
    const altitude = input.match(/([A-Z]{2})(?:⊥|垂直于)(?:平面|底面)([A-Z]{3})/);
    if (altitude && altitude[1].includes(names[3]) && altitude[2] === names.slice(0,3).join("")) {
      const foot = names.indexOf(altitude[1].replace(names[3],""));
      if (foot >= 0 && foot < 3) result.apexFoot = foot;
    }
    if (shape === "prism" && result.baseRight !== undefined) {
      const width = edge(at,(at+2)%3), depth = edge(at,(at+1)%3), rise = edge(0,3) ?? value("高");
      result.lengths = [width ?? 2, depth ?? 2, rise ?? 2];
      result.given = !!(width && depth && rise && /直三棱柱/.test(input));
    }
  } else if (shape === "pyramid" && /正方形/.test(input) && common && h) {
    result.lengths = [common,common,h];
  }
  return result;
}

export function schoolGraph(problem: string): Formula | Solid | null {
  if (!problem || problem.length > 8000 || /```/.test(problem)) return null;
  return solid(problem) ?? formula(problem);
}
export const canGraph = (problem: string) => !!schoolGraph(problem);
