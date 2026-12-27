import test from "node:test";
import assert from "node:assert/strict";
import React from "react";
import * as THREE from "three";
import { renderToStaticMarkup } from "react-dom/server";
import HighSchoolGraph from "../features/math-tutor/components/HighSchoolGraph";
import { canGraph, schoolGraph } from "../features/math-tutor/lib/high-school-graph";
import { calculusVariant, pointAt, signChart } from "../features/math-tutor/lib/school-calculus";
import { derivative } from "../features/math-tutor/lib/scene-eval";
import {
  distanceText, interiorAngle, linePlane, makeSolid, projector, section, sineText, wedgeAngle,
} from "../features/math-tutor/lib/school-solid";

const cube = "正方体 ABCD-A₁B₁C₁D₁ 的棱长为 2，求直线 AC₁ 与平面 ABCD 所成角。为什么不能直接看图量角？";
const cubic = "讨论 f(x)=x³−3ax 的极值点个数，a 是实数";
const expr = (problem:string) => {
  const graph = schoolGraph(problem);
  assert.ok(graph?.kind === "function", problem);
  return graph.expr;
};
const solid = (problem:string) => {
  const graph = schoolGraph(problem);
  assert.ok(graph?.kind === "solid", problem);
  return graph;
};
const close = (actual:number, expected:number) => assert.ok(Math.abs(actual-expected) < 1e-8, actual + " ≠ " + expected);

test("Scene v2 suppresses a cusp, jump, hole or endpoint instead of inventing a horizontal tangent", () => {
  assert.equal(derivative(Math.abs, 0, 1e-4), null);
  assert.equal(derivative(x => x === 0 ? null : 1 / x, 0, 1e-4), null);
  assert.equal(derivative(x => x === 0 ? null : x, 0, 1e-4), null);
  assert.equal(derivative(x => x < 0 ? null : Math.sqrt(x), 0, 1e-4), null);
  assert.equal(derivative(Math.sign, 0, 1e-4), null);
  assert.equal(derivative(x => x < 0 ? -2*x : 3*x, 0, 1e-4), null);
  close(derivative(x => x*x*x, 0, 1e-5)!, 0);
  close(derivative(x => x*x, -2, 1e-5)!, -4);
});

test("cubic sign changes follow coefficients instead of the demo prompt", () => {
  for (const problem of [cubic, "f(x)=x^3-3*a*x", String.raw`令 \(g(x)=x^{3}-3ax\)，求导`]) {
    const f = expr(problem);
    assert.deepEqual(signChart(f,-2)?.signs,[1]);
    assert.deepEqual(signChart(f,0)?.signs,[1,1]);
    assert.deepEqual(signChart(f,1)?.signs,[1,-1,1]);
    assert.deepEqual(signChart(f,1)?.cuts,[-1,1]);
    close(pointAt(f, -1, 1).y!, 2);
    close(pointAt(f, 1, 1).y!, -2);
    close(pointAt(f, 0, 0).d!, 0);
  }
  const other = expr("y=-2x^3+12ax+5");
  assert.deepEqual(signChart(other, 2)?.cuts,[-2,2]);
  assert.deepEqual(signChart(other, 2)?.signs,[-1,1,-1]);
  close(pointAt(other,-2,2).d!,0);
});

test("chain rule, original domains, removable holes and the log quotient", () => {
  for (const s of ["求 (ln x)/x 在 [1,e²] 上的最大值",String.raw`f(x)=\frac{\ln x}{x}`,"ln(x)/x"]) {
    const f = expr(s);
    assert.deepEqual(signChart(f,1)?.cuts,[Math.E]);
    assert.deepEqual(signChart(f,1)?.signs,[1,-1]);
    close(pointAt(f,Math.E,1).d!,0);
    assert.equal(pointAt(f,0,1).y,null);
    assert.equal(pointAt(f,-1,1).d,null);
  }
  for (const s of ["f(x)=|x|","y=√x","y=1/x"]) assert.equal(pointAt(expr(s),0,1).d,null);
  const f = expr("y=(x²−1)/(x+1)");
  assert.equal(pointAt(f,-1,1).y,null);
  assert.equal(signChart(f,1)?.hole,-1);
  assert.equal(signChart(f,1)?.limit,-2);
  assert.equal(signChart(f,1)?.slopeLimit,1);
  assert.deepEqual(signChart(f,1)?.signs,[1,1]);
  close(pointAt(expr("f(x)=sin(x²)+e^x"),1,1).d!,2*Math.cos(1)+Math.E);
  for (const input of ["2x+3=7","f(x)=x+unknown(x)", "y=x**3", "f(x)=x^3+Math.exp(x)", "f(x)=x^{", "x".repeat(10000),
    "X 服从正态分布，求期望。", "f 是奇函数，x>0时 f(x)=x²，求 x<0 时的解析式。"]) {
    assert.equal(canGraph(input),false,input);
  }
});

test("given tetrahedron and prism constraints survive rendering", () => {
  const regular = solid("正四面体棱长2，求二面角。");
  const mesh = makeSolid(regular,regular.lengths[2]);
  close(interiorAngle(mesh,0,1)!,Math.acos(1/3)*180/Math.PI);
  const right = solid("三棱锥 O-ABC 中，OA、OB、OC 两两垂直，长分别为 2、3、7。求体积。");
  assert.deepEqual(right.lengths,[2,3,7]);
  const tri = makeSolid(right,7);
  assert.equal(interiorAngle(tri,1,2),90);
  const tetra = solid("在四面体 S-ABC 中 SA⊥平面ABC，AB⊥AC。证明AB⊥平面SAC。");
  const ortho = makeSolid(tetra,2);
  assert.equal(linePlane(ortho,[3,0],0).relation,"normal");
  assert.equal(linePlane(ortho,[0,1],3).relation,"normal");
  const prism = solid("直三棱柱 ABC-A₁B₁C₁ 中，底面三角形在 B 处为直角，AB=4，BC=3，AA₁=12。求直线 A₁C 与平面 ABB₁A₁ 所成角的正弦。");
  const m = makeSolid(prism,prism.lengths[2]);
  close(linePlane(m,prism.target!,m.face).sin,3/13);
});

test("signed factors retain domain exclusions and do not interpolate proofs from sampled values", () => {
  const cases: [string,number[],number[]][] = [
    ["ln x−ax",[1],[1,-1]], ["x−ln x",[1],[-1,1]], ["x+9/x",[-3,0,3],[1,-1,-1,1]],
    ["(x³−1)/(x−1)",[-.5,1],[-1,1,1]], ["x⁴−8x²+3",[-2,0,2],[-1,1,-1,1]],
    ["(x+3)e^x",[-4],[-1,1]], ["x²e^(−x)",[0,2],[-1,1,-1]],
  ];
  for (const [formula,cuts,signs] of cases) {
    const chart = signChart(expr("f(x)="+formula),1)!;
    assert.deepEqual(chart.cuts.map(x => x || 0),cuts,formula);
    assert.deepEqual(chart.signs,signs,formula);
  }
  assert.equal(signChart(expr("y=sin(x²)"),1),null);
  close(pointAt(expr("y=x^(-1)"),-2,1).d!,-.25);
});

test("box projection, side lengths, rotations, scale, aliases and changed height", () => {
  for (const s of [cube, "正方体 ABCD-A1B1C1D1 的边长是2，求 AC1 与底面的夹角。", "正方体 PQRS-P_{1}Q_{1}R_{1}S_{1} 的棱长为2，直线 PR_1 与平面 PQRS 所成角"]) {
    const info = solid(s);
    assert.equal(info.given,true);
    assert.deepEqual(info.target,[0,6]);
    const mesh = makeSolid(info,2);
    const m = linePlane(mesh,info.target!,0);
    assert.equal(m.relation,"oblique");
    assert.deepEqual(m.b, [2,2,0]);
    assert.equal(distanceText(m.run,true),"=2√2");
    assert.equal(distanceText(m.line,true),"=2√3");
    assert.equal(sineText(m.rise,m.line,true),"=1/√3");
    close(m.sin, 1/Math.sqrt(3));
    close(linePlane(makeSolid(info,3),[0,6],0).sin,3/Math.sqrt(17));
    for (const yaw of [0,1,Math.PI,-2]) for (const pitch of [-.9,0,.52,1.5]) {
      const a = projector(mesh,yaw,pitch), b = projector(mesh,yaw,pitch,THREE);
      mesh.pts.forEach(p => a.project(p).forEach((value,i) => close(value,b.project(p)[i])));
      close(linePlane(mesh,[0,6],0).sin,m.sin);
    }
  }
  const other = solid("长方体 ABCD-A₁B₁C₁D₁ 中，AB=3，AD=4，AA₁=12。求直线 AC₁ 与平面 ABCD 所成角的正弦值。");
  assert.equal(other.given,true);
  assert.deepEqual(other.lengths,[3,4,12]);
  const m = linePlane(makeSolid(other,12),[0,6],0);
  assert.equal(sineText(m.rise,m.line,true),"=12/13");
  const scale = solid("正方体棱长为5。");
  close(linePlane(makeSolid(scale,5),[0,6],0).sin,1/Math.sqrt(3));
});

test("reject degenerate geometry and unsupported dimensions, maintain topology and ordered cross-sections", () => {
  const info = solid(cube), mesh = makeSolid(info,2);
  assert.throws(() => makeSolid(info,0));
  assert.throws(() => makeSolid(info,Infinity));
  assert.throws(() => linePlane(mesh,[3,3],0));
  assert.throws(() => linePlane(mesh,[0,1],99));
  for (const s of ["长方体，AB=2，高为5。","正方体棱长为0。","正方体棱长为2√3。","正方体棱长为2，AB=2，BC=3。"]) assert.equal(solid(s).given,false);
  assert.equal(linePlane(mesh,[1,2],0).relation,"contained");
  assert.equal(linePlane(mesh,[4,5],0).relation,"parallel");
  assert.equal(linePlane(mesh,[0,4],0).relation,"normal");
  assert.equal(interiorAngle(mesh,0,1),null);
  assert.equal(interiorAngle(mesh,0,2),90);
  assert.equal(wedgeAngle([0,2,0],[0,0,0],[0,0,0],[1,0,0]),null);
  assert.equal(wedgeAngle([0,2,0],[0,0,0],[1,0,0],[2,0,0]),null);
  close(wedgeAngle([1,1,0],[0,0,0],[1,0,0],[4,-1,1])!.angle,135);
  const named = "正方体 ABCD-A₁B₁C₁D₁ 的棱长为 4。求二面角 A₁-BC-A 的正切值。";
  assert.match(renderToStaticMarkup(<HighSchoolGraph problem={named} mode="explore"/>),/45°/);
  assert.equal(section(mesh,0,[0,0,0]).length,0);
  assert.equal(section(mesh,0,[1,1,1]).length,0);
  assert.equal(section(mesh,0,[1,-1,0]).length,4);
  const hexagon = section(mesh,3,[1,1,1]);
  assert.equal(hexagon.length,6);
  const perimeter = hexagon.reduce((total,p,i) => {
    const q = hexagon[(i+1)%6];
    return total + Math.hypot(p[0]-q[0],p[1]-q[1],p[2]-q[2]);
  },0);
  close(perimeter ** 2,72);
  for (const s of [cube,"三棱柱 ABC-A₁B₁C₁","四面体 P-ABC","四棱锥 S-ABCD"]) {
    const info = solid(s), m = makeSolid(info,2);
    assert.equal(m.pts.length - m.edges.length + m.faces.length,2);
    assert.ok(m.sides.every(s => s.length === 2));
    const sec = section(m,1);
    assert.equal(sec.length,m.faces[0].length);
    sec.forEach((p,i) => {
      const q = sec[(i+1)%sec.length],r = sec[(i+2)%sec.length];
      assert.equal(p[2],1);
      assert.ok((q[0]-p[0])*(r[1]-q[1]) > (q[1]-p[1])*(r[0]-q[0]));
    });
  }
});

test("solution and hint views never share answer overlays", () => {
  for (const mode of ["hint","check","solution","explore"] as const) {
    const geo = renderToStaticMarkup(<HighSchoolGraph problem={cube} mode={mode}/>);
    const calc = renderToStaticMarkup(<HighSchoolGraph problem={cubic} mode={mode}/>);
    assert.match(geo,/直线AC₁/);
    assert.equal(geo.includes("1/√3"),mode === "solution");
    assert.equal(calc.includes("导数符号表"),mode === "solution" || mode === "explore");
    assert.equal(calc.includes("极大"),mode === "solution" || mode === "explore");
    assert.doesNotMatch(geo + calc,/NaN|Infinity/);
  }
});

test("respect the requested side, parameter and interval in bank-style exercises", () => {
  const side = "长方体 ABCD-A₁B₁C₁D₁ 中，AB=3，AD=4，AA₁=12。求直线 AC₁ 与侧面 ABB₁A₁ 所成角的正弦值。";
  const diagram = renderToStaticMarkup(<HighSchoolGraph mode="solution" problem={side}/>);
  assert.match(diagram,/4\/13/);
  assert.doesNotMatch(diagram,/12\/13/);
  const restricted = "设 f(x)=x³−3ax，a=0，求 f 的极值点个数。";
  const calc = renderToStaticMarkup(<HighSchoolGraph mode="explore" problem={restricted}/>);
  assert.match(calc,/驻点/);
  assert.doesNotMatch(calc,/极大/);
  const log = schoolGraph("求 (ln x)/x 在 [1,e²] 上的最大值");
  assert.ok(log?.kind === "function");
  assert.deepEqual(log.interval,[1,Math.E**2]);
  const family = schoolGraph("讨论 f(x)=x³−5ax 的极值点个数，a 是实数。");
  assert.ok(family?.kind === "function");
  assert.match(calculusVariant(family,"")!, /10ax/);
});
