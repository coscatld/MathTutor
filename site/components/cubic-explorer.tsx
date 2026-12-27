'use client';

import { useState } from 'react';
import { cubic } from '@/lib/interactive-math';
import type { Locale } from '@/lib/site';

const xCoord = (x: number) => 270 + x * 88;
const yCoord = (y: number) => 205 - y * 15;
const fmt = (value: number) => Number(value.toFixed(2)).toString().replace('-', '−');
const teal = 'var(--lab-teal)';

function curve(fn: (x: number) => number) {
  return Array.from({ length: 301 }, (_, i) => {
    const x = i / 50 - 3;
    return (i ? 'L' : 'M') + xCoord(x).toFixed(2) + ' ' + yCoord(fn(x)).toFixed(2);
  }).join(' ');
}

export function CubicExplorer({ locale }: { locale: Locale }) {
  const zh = locale === 'zh';
  const [a, setA] = useState(1);
  const [x, setX] = useState(0);
  const f = cubic(a);
  const slope = f.slope(x);
  const y = f.value(x);
  const bounds = ['−∞', ...(a === 0 ? ['0'] : a > 0 ? ['−√a', '√a'] : []), '+∞'];
  function moveTangent(svg: SVGSVGElement, pageX: number, pageY: number) {
    const matrix = svg.getScreenCTM();
    if (!matrix) return;
    const point = new DOMPoint(pageX, pageY).matrixTransform(matrix.inverse());
    setX(Math.max(-1.5, Math.min(1.5, Math.round((point.x - 270) / 8.8) / 10)));
  }
  const legend = zh ? ['原函数', '导函数', '切线'] : ['Function', 'Derivative', 'Tangent'];
  const observations = zh
    ? ['导数恒正，函数严格递增，没有驻点。', '原点是驻点。导数在两侧都为正，函数仍严格递增，原点不是极值点。', '在 −√a 处，导数由正变负，函数取得极大值。在 √a 处，导数由负变正，函数取得极小值。']
    : ['The derivative stays positive. The function increases with no stationary points.', 'The origin is stationary. The derivative stays positive on both sides, so the curve keeps rising through the origin.', 'At −√a the derivative changes from positive to negative, giving a local maximum. At √a it changes back, giving a local minimum.'];
  return <section className="mt-lab">
    <div className="mt-lab-plot">
      <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
        {legend.map((name, i) => <span key={name} className="inline-flex items-center gap-1.5">
          <span className={i === 2 ? 'w-5 border-t-2 border-dashed' : 'w-5 border-t-[3px]'} style={{ borderColor: ['var(--mt-blue)', teal, 'var(--mt-muted)'][i] }} />{name}
        </span>)}
      </div>
      <svg viewBox="0 0 540 410" role="img" aria-label={zh ? '原函数、导函数和切线' : 'Function, derivative and tangent'}
        className="cursor-ew-resize touch-pan-y select-none"
        onPointerDown={e=>{
          e.currentTarget.setPointerCapture(e.pointerId);
          moveTangent(e.currentTarget, e.clientX, e.clientY);
        }}
        onPointerMove={e=>{
          if (e.currentTarget.hasPointerCapture(e.pointerId)) moveTangent(e.currentTarget, e.clientX, e.clientY);
        }}>
        <g stroke="var(--mt-border)">
          {[-2,-1,1,2].map(i => <path key={i} d={`M${xCoord(i)} 0v410 M0 ${yCoord(4*i)}h540`} />)}
        </g>
        <path d="M0 205H540 M270 0V410" stroke="var(--mt-muted)" />
        <g fill="none" strokeWidth="3.5">
          <path d={curve(f.value)} stroke="var(--mt-blue)" />
          <path d={curve(f.slope)} stroke={teal} />
          <path d={`M6 ${yCoord(y + slope * (-3-x))}L534 ${yCoord(y + slope * (3-x))}`} stroke="var(--mt-muted)" strokeWidth="2" strokeDasharray="7 6" />
        </g>
        {f.stationary.map(t => <g key={t}>
          <line x1={xCoord(t)} x2={xCoord(t)} y1="205" y2={yCoord(f.value(t))} stroke={teal} strokeWidth="2" strokeDasharray="3 3" />
          <circle cx={xCoord(t)} cy={205} r={5} fill={teal} />
          <circle cx={xCoord(t)} cy={yCoord(f.value(t))} r={6} fill="var(--mt-card)" stroke="var(--mt-blue)" strokeWidth={3} />
        </g>)}
        <circle cx={xCoord(x)} cy={yCoord(y)} r={7} fill="var(--mt-blue)" stroke="var(--mt-card)" strokeWidth={2} />
        <g fill="var(--mt-muted)" fontSize={18} paintOrder="stroke" stroke="var(--mt-card)" strokeWidth={4}>
          {[-2,-1,1,2].map(i => <g key={i}>
            <text x={xCoord(i)+(i < 0 ? -14 : 14)} y={227} textAnchor="middle">{fmt(i)}</text>
            <text x={260} y={yCoord(4*i)+6} textAnchor="end">{fmt(4*i)}</text>
          </g>)}
          <text x="520" y="194">x</text><text x="281" y="16">y</text>
        </g>
      </svg>
      <p className="font-mono text-sm tabular-nums">f({fmt(x)}) = {fmt(y)}　 f′({fmt(x)}) = {fmt(slope)}</p>
    </div>
    <div className="mt-lab-lesson">
      <h2>{zh ? '驻点一定是极值点吗？' : 'Does a flat tangent mean a turn?'}</h2>
      <p className="mt-lab-formula">f(x) = x³ − 3ax</p>
      <p>{zh ? '把参数拖到零，观察导数在原点两侧的符号。' : 'Set a to zero. Compare the derivative signs on either side of the origin.'}</p>
      <label>{zh ? '参数' : 'Parameter'} a = {fmt(a)}
        <input type="range" min={-2} max={2} step={0.25} value={a} onChange={e=>setA(e.target.valueAsNumber)} aria-label={zh ? '参数 a' : 'Parameter a'} />
      </label>
      <label>{zh ? '切点' : 'Tangent at'} x = {fmt(x)}
        <input type="range" min={-1.5} max={1.5} step={0.1} value={x} onChange={e=>setX(e.target.valueAsNumber)} aria-label={zh ? '切点 x' : 'Tangent at x'} />
      </label>
      <div className="mt-lab-result" aria-live="polite">
        <p>f′(x) = 3(x² − a)</p>
        <div className="mt-lab-signs">
          {f.signs.map((sign, i) => <div key={i}>
            <span>({bounds[i]}, {bounds[i+1]})</span>
            <strong>{sign} {sign === '+' ? '↗' : '↘'}</strong>
          </div>)}
        </div>
        {observations[f.stationary.length]}
      </div>
    </div>
  </section>;
}
