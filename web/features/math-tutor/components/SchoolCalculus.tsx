"use client";

import { Fragment, useId, useMemo, useState, type PointerEvent } from "react";
import { ChartSpline, RotateCcw } from "lucide-react";
import styles from "@/styles/high-school.module.css";
import { formatTick, niceStep } from "../lib/function-graph";
import { sampleFunction } from "../lib/scene-eval";
import type { Formula, SchoolGraphProps } from "../lib/high-school-graph";
import { calculusVariant, plotDomain, pointAt, pretty, signChart } from "../lib/school-calculus";
import { useSchoolView } from "./school-view";

function ticks([l, r]: [number, number], count: number) {
  const step = niceStep(r - l, Math.max(2, count));
  const values = [];
  for (let i = Math.ceil(l / step); i <= Math.floor(r / step); i++) values.push(i * step);
  return values;
}

export default function SchoolCalculus({ formula, mode, problem, onVariant }: SchoolGraphProps & { formula: Formula }) {
  const uid = useId();
  const { ref, width, tr } = useSchoolView();
  const detail = mode === "explore" || mode === "solution";
  const initialA = formula.fixed ?? formula.sign ?? 1;
  const [a, setA] = useState(initialA);
  const minA = formula.sign === 1 ? .05 : Math.min(-2, initialA);
  const maxA = formula.sign === -1 ? -.05 : Math.max(2, initialA);
  const chart = useMemo(() => signChart(formula.expr, a), [formula, a]);
  const initialX = formula.interval?.[0] ?? (chart?.left === 0 ? 1 : 0);
  const [t, setT] = useState(initialX);
  const { x: [x0, x1], y: [y0, y1] } = plotDomain(formula, chart, a);
  const height = width < 420 ? 200 : 235;
  const sx = (x: number) => width * (x - x0) / (x1 - x0);
  const sy = (y: number) => height * (y1 - y) / (y1 - y0);
  const sampled = useMemo(() => {
    const cache = new Map<number, ReturnType<typeof pointAt>>();
    const f = (x: number) => {
      if (!cache.has(x)) cache.set(x, pointAt(formula.expr, x, a));
      return cache.get(x)!;
    };
    const path = (key: "y" | "d") => {
      // A rational hole need not coincide with a sampling node.
      const holes = [chart?.hole, key === "d" ? chart?.corner : undefined]
        .filter((v): v is number => v !== undefined && x0 < v && v < x1);
      return [x0, ...holes].flatMap((l, i) => {
        const r = holes[i] ?? x1;
        return sampleFunction(x => holes.includes(x) ? null : f(x)[key], [l, r], [y0, y1], 480);
      });
    };
    return { y: path("y"), d: detail ? path("d") : [] };
  }, [formula, a, x0, x1, y0, y1, chart, detail]);
  const line = (pieces: typeof sampled.y) => pieces.map(points =>
    "M" + points.map(([x, y]) => sx(x).toFixed(1) + " " + sy(y).toFixed(1)).join("L")).join("");
  const x = Math.max(x0, Math.min(x1, t));
  const { y, d } = pointAt(formula.expr, x, a);
  const move = (e: PointerEvent<SVGSVGElement>) => {
    const { left, width } = e.currentTarget.getBoundingClientRect();
    if (width > 0) setT(Math.max(x0, Math.min(x1, Math.round((x0 + (e.clientX - left) / width * (x1 - x0)) * 100) / 100)));
  };
  const interval = chart?.cuts.filter(k => x > k).length ?? 0;
  const bound = [chart?.left ?? -Infinity, ...chart?.cuts ?? [], Infinity];
  const left = Math.max(x0, bound[interval]), right = Math.min(x1, bound[interval + 1]);
  const inside = !!chart && x > bound[interval] && x < bound[interval + 1];
  const descriptor = (i: number) => chart?.hole === chart?.cuts[i] ? tr("无定义", "Excluded") :
    chart!.signs[i] === chart!.signs[i + 1] ? tr("驻点", "Stationary") :
      chart!.signs[i] > 0 ? tr("极大", "Max") : tr("极小", "Min");
  const reset = tr("复位", "Reset");
  const name = tr("导数与切线", "Derivative & tangent");
  const showTable = detail && chart && chart.cuts.every(k => Math.abs(k) <= x1);
  const variant = useMemo(() => calculusVariant(formula,problem),[formula,problem]);
  const expr = formula.label.replaceAll("^3", "³").replaceAll("^2", "²").replaceAll("-", "−");
  return <figure className={styles.graph} aria-label={name}>
    <figcaption className={styles.top}>
      <div className={styles.row}><ChartSpline size={17}/><strong>{name}</strong><span className={styles.formula}>f(x) = {expr}</span></div>
      <div className={styles.tools}>
        <button type="button" aria-label={reset} title={reset} onClick={() => { setA(initialA); setT(initialX); }}><RotateCcw size={15}/></button>
      </div>
    </figcaption>
    <div className={styles.stage} ref={ref}>
      <svg className={styles.canvas} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={tr("拖动图上的点改变横坐标", "Drag along the curve to change x")}
        style={{ cursor: "crosshair" }} onPointerDown={e => { e.currentTarget.setPointerCapture(e.pointerId); move(e); }}
        onPointerMove={e => { if (e.currentTarget.hasPointerCapture(e.pointerId)) move(e); }}>
        {formula.interval && <rect x={sx(formula.interval[0])} width={sx(formula.interval[1])-sx(formula.interval[0])} height={height} fill="var(--aux)" opacity=".08"/>}
        {detail && inside && <rect x={sx(left)} width={sx(right)-sx(left)} height={height} fill="var(--primary)" opacity=".045"/>}
        <g fill="var(--muted-ink)" fontSize="11">
          {ticks([x0,x1], width / 57).map(k => <g key={k}>
            <line x1={sx(k)} x2={sx(k)} y2={height} stroke={k ? "var(--border)" : "currentColor"}/>
            {sx(k)>10 && sx(k)<width-14 && <text x={sx(k) + (k ? 0 : -8)} y={sy(0)+15} textAnchor="middle">{formatTick(k)}</text>}
          </g>)}
          {ticks([y0,y1], 5).map(k => <g key={k}>
            <line y1={sy(k)} y2={sy(k)} x2={width} stroke={k ? "var(--border)" : "currentColor"}/>
            {!!k && sy(k)>9 && sy(k)<height-7 && <text x={sx(0)+6} y={sy(k)-4}>{formatTick(k)}</text>}
          </g>)}
          <text x={width-12} y={sy(0)-6}>x</text>
          <text x={sx(0)+6} y={13}>y</text>
        </g>
        <path d={line(sampled.y)} fill="none" stroke="var(--curve)" strokeWidth="2.5" strokeLinejoin="round"/>
        {detail && <>
          <path d={line(sampled.d)} fill="none" stroke="var(--second)" strokeWidth="2.2" strokeDasharray="7 4"/>
          {chart?.cuts.map(k => {
            const {y: fy} = pointAt(formula.expr,k,a);
            if (fy === null || k === chart.hole) return null;
            return <g key={k}>
              <line x1={sx(k)} x2={sx(k)} y1={sy(fy)} y2={sy(0)} stroke="var(--muted-ink)" strokeDasharray="3 4"/>
              <circle cx={sx(k)} cy={sy(fy)} r="4" fill="var(--curve)" stroke="var(--paper)" strokeWidth="1.5"/>
              {k !== chart.corner && <circle cx={sx(k)} cy={sy(0)} r="3.5" fill="var(--second)"/>}
            </g>;
          })}
          {chart?.corner !== undefined && [-1,1].map(k => <circle key={k} cx={sx(chart.corner!)} cy={sy(k)} r="4" stroke="var(--second)" fill="var(--paper)" strokeWidth="2"/>)}
          {d !== null && y !== null && <>
            <line x1={0} y1={sy(y+d*(x0-x))} x2={width} y2={sy(y+d*(x1-x))} stroke="var(--aux)" strokeWidth="2" strokeDasharray="3 3"/>
            <line x1={sx(x)} x2={sx(x)} y1={sy(y)} y2={sy(d)} stroke="var(--aux)" opacity=".5"/>
            <circle cx={sx(x)} cy={sy(d)} r="4" fill="var(--second)" stroke="var(--paper)" strokeWidth="1.5"/>
          </>}
        </>}
        {chart?.limit !== undefined && chart.hole !== undefined && <circle cx={sx(chart.hole)} cy={sy(chart.limit)} r="4.5" stroke="var(--curve)" strokeWidth="2" fill="var(--paper)"/>}
        {detail && chart?.slopeLimit !== undefined && chart.hole !== undefined && <circle cx={sx(chart.hole)} cy={sy(chart.slopeLimit)} r="4.5" stroke="var(--second)" strokeWidth="2" fill="var(--paper)"/>}
        {formula.interval?.map(k => {
          const value = pointAt(formula.expr,k,a).y;
          return value === null ? null : <circle key={k} cx={sx(k)} cy={sy(value)} r="4" fill="var(--aux)" stroke="var(--paper)" strokeWidth="1.5"/>;
        })}
        {y !== null && <circle cx={sx(x)} cy={sy(y)} r="5" fill="var(--curve)" stroke="var(--paper)" strokeWidth="2"/>}
      </svg>
    </div>
    <div className={styles.body}>
      <div className={styles.key}>
        <span style={{color:"var(--curve)"}}><i/> f(x) {detail && (y === null ? tr("无定义","undefined") : "≈ " + pretty(y))}</span>
        {detail && <>
          <span style={{color:"var(--second)"}}><i className={styles.dash}/> f′(x) {d === null ? tr("不可用","unavailable") : "≈ " + pretty(d)}</span>
          <span style={{color:"var(--aux)"}}><i className={styles.dot}/> {d === null ? tr("不绘制切线","No tangent") : tr("切线","Tangent")}</span>
          {formula.interval && <span>{tr("题设区间","Interval")} [{formula.interval.map(pretty).join(", ")}]</span>}
        </>}
      </div>
      {formula.parameter && <label className={styles.slider}>
        <output htmlFor={uid+"a"}>{formula.fixed !== undefined && a !== initialA && tr("变式 ","Variation ")}a = {a}</output>
        <input id={uid+"a"} aria-label={tr("参数 a","Parameter a")} type="range" min={minA} max={maxA} step=".05" value={a} onChange={e => setA(Number(e.currentTarget.value))}/>
      </label>}
      <label className={styles.slider}>
        <output htmlFor={uid+"x"}>x = {pretty(x)}</output>
        <input id={uid+"x"} aria-label={tr("横坐标 x","Coordinate x")} type="range" min={x0} max={x1} step=".01" value={x} onChange={e => setT(Number(e.currentTarget.value))}/>
      </label>
      {showTable && <div>
        <div className={styles.row} style={{justifyContent:"space-between", marginBottom:4}}>
          <strong>{tr("导数符号表","Derivative sign chart")}</strong>
          {chart.derivative && <span className={styles.formula}>f′(x) = {chart.derivative}</span>}
        </div>
        <div className={styles.chart}>
          {chart.signs.map((s,i) => {
            const l = bound[i], r = bound[i + 1];
            const k = chart.cuts[i];
            const text = "(" + (l === -Infinity ? "−∞" : pretty(l)) + ", " + (r === Infinity ? "+∞" : pretty(r)) + ")";
            return <Fragment key={i}><button type="button" aria-pressed={i === interval && inside}
              onClick={() => setT((Math.max(l,x0)+Math.min(r,x1))/2)}>
              <span>{text}</span><b>{s > 0 ? "+ ↗" : s < 0 ? "− ↘" : "0 →"}</b>
            </button>{k !== undefined && <button type="button" data-critical aria-pressed={x === k} onClick={() => setT(k)}>
              <span>{pretty(k)}</span><b>{k !== chart.hole && k !== chart.corner && "0 · "}{descriptor(i)}</b>
            </button>}</Fragment>;
          })}
        </div>
        {chart.hole === undefined && chart.cuts.length === 1 && chart.signs[0] === chart.signs[1] && <div className={styles.small} style={{marginTop:6}} role="status">
          {tr("驻点两侧的导数同号，函数的增减方向没有改变。","The derivative keeps its sign across this stationary point.")}
        </div>}
      </div>}
      {!detail && <div className={styles.small}>{tr("试着沿曲线移动，观察切线斜率在哪些位置可能变号。","Trace the curve. Where might the slope change sign?")}</div>}
    </div>
    {detail && <div className={styles.bottom}>
      <span>{tr("图中读数为近似值。","Readouts are approximate. ")}{showTable && tr("符号表按自然定义域讨论。","The sign chart uses the natural domain.")}</span>
      {onVariant && variant && <button type="button" className={styles.action} onClick={() => onVariant(variant)}>{tr("同类变式","Try a variation")}</button>}
    </div>}
  </figure>;
}
