'use client';

import { useState, useRef } from 'react';
import { RotateCcw } from 'lucide-react';
import { boxView, diagonal } from '@/lib/interactive-math';
import type { Locale } from '@/lib/site';

const indices = [0, 1, 2, 3];
const labels = ['A','B','C','D','A₁','B₁','C₁','D₁'];
const edges = indices.flatMap(i => [[i, (i+1)%4], [i+4, (i+1)%4+4], [i, i+4]]);

export function ProjectionExplorer({ locale }: { locale: Locale }) {
  const zh = locale === 'zh';
  const [height, setHeight] = useState(2);
  const [angle, rotate] = useState(12);
  const [line, chooseLine] = useState(false);
  const [base, chooseBase] = useState(false);
  const drag = useRef<{ x:number; start:number; moved:boolean } | null>(null);
  const points = boxView(height, angle);
  const list = (...ids: number[]) => ids.map(id => points[id].x + ',' + points[id].y).join(' ');
  const foot = points[2], top = points[6], origin = points[0];
  const far = points.slice(0,4).reduce((id, p, i) => p.depth < points[id].depth ? i : id, 0);
  const measurement = diagonal(height);
  const both = line && base;
  const next = line
    ? zh ? '再选底面 ABCD，看看垂足在哪里。' : 'Now select base ABCD. Where is the foot of the perpendicular?'
    : base
      ? zh ? '再选直线 AC₁，找出它在底面上的投影。' : 'Now select line AC₁ to project it onto the base.'
      : zh ? '在图中点选直线 AC₁ 和底面 ABCD，或使用下方按钮。' : 'Select AC₁ and the base ABCD in the diagram or with the buttons below.';
  const xy = (from: number, toward: number) => {
    const a = points[from], b = points[toward];
    return [a.x + (b.x - a.x) * .08, a.y + (b.y - a.y) * .08];
  };
  const [px,py] = xy(2,0);
  const [qx,qy] = xy(2,6);
  return <section className="mt-lab">
    <div className="mt-lab-plot">
      <div className="flex items-center justify-between text-sm">
        <span>{zh ? '左右拖动图形旋转' : 'Drag sideways to rotate'}</span>
        <button className="inline-flex min-h-10 items-center gap-1 px-2 text-[var(--mt-blue)]" type="button" onClick={()=>{rotate(12);setHeight(2);chooseLine(false);chooseBase(false);}}>
          <RotateCcw size={15} />{zh ? '重置' : 'Reset'}
        </button>
      </div>
      <svg viewBox="0 0 540 410" className="cursor-grab touch-pan-y select-none active:cursor-grabbing" role="img"
        aria-label={zh ? '可旋转长方体和投影' : 'Rotatable box and projection'}
        onPointerDown={e => {
          drag.current = { x:e.clientX, start:angle, moved:false };
          (e.target as Element).setPointerCapture(e.pointerId);
        }}
        onPointerMove={e => {
          const d = drag.current;
          if (!d || !(e.target as Element).hasPointerCapture(e.pointerId)) return;
          const dx = e.clientX - d.x;
          if (Math.abs(dx) > 3) d.moved = true;
          if (d.moved) rotate(((d.start + Math.round(dx)) % 360 + 360) % 360);
        }}>
        <polygon points={list(0,1,2,3)} fill="var(--lab-teal)" fillOpacity={base ? .2 : .06}
          stroke={base ? 'var(--lab-teal)' : 'none'} strokeWidth="4" className="cursor-pointer"
          onClick={()=>{if (!drag.current?.moved) chooseBase(!base);}} />
        <g pointerEvents="none" stroke="var(--mt-muted)" strokeWidth="2">
          {edges.map(([a,b]) => <line key={a+'-'+b} x1={points[a].x} y1={points[a].y} x2={points[b].x} y2={points[b].y} strokeDasharray={a===far||b===far ? '6 5' : undefined} />)}
        </g>
        {both && <g pointerEvents="none">
          <polygon points={list(0,2,6)} fill="var(--mt-blue)" fillOpacity=".13" />
          <line x1={foot.x} y1={foot.y} x2={top.x} y2={top.y} stroke="var(--lab-teal)" strokeWidth="4" strokeDasharray="6 4"/>
          <line x1={origin.x} y1={origin.y} x2={foot.x} y2={foot.y} stroke="var(--lab-teal)" strokeWidth="5" />
          <path d={`M${px} ${py}l${qx-foot.x} ${qy-foot.y}L${qx} ${qy}`} fill="none" stroke="var(--mt-ink)" strokeWidth="2" />
        </g>}
        <line x1={origin.x} y1={origin.y} x2={top.x} y2={top.y} stroke="var(--mt-blue)" strokeWidth={line ? 6 : 3} />
        <line x1={origin.x} y1={origin.y} x2={top.x} y2={top.y} stroke="transparent" strokeWidth={26} className="cursor-pointer"
          onClick={()=>{if (!drag.current?.moved) chooseLine(!line);}} />
        {points.map(({ x, y },i) => <g key={i} pointerEvents="none">
          <circle cx={x} cy={y} r={4} fill="var(--mt-ink)" />
          <text x={x+(x < 270 ? -18 : 18)} y={y+(i < 4 ? 20 : -8)} fontSize="20" fontWeight="600" textAnchor="middle" fill="var(--mt-ink)" stroke="var(--mt-card)" strokeWidth="5" paintOrder="stroke">{labels[i]}</text>
        </g>)}
      </svg>
      <label>{zh ? '旋转视角' : 'View angle'} {angle}°
        <input type="range" min={0} max={359} value={angle} aria-label={zh ? '旋转视角' : 'View angle'} onChange={e=>rotate(e.target.valueAsNumber)} />
      </label>
    </div>
    <div className="mt-lab-lesson">
      <h2>{zh ? '为什么不能直接量角？' : 'Why can’t we measure the drawing?'}</h2>
      <p className="mt-lab-formula">∠(AC₁, ABCD)</p>
      <p>{zh ? '底面边长为 2。转动图形时，屏幕上的夹角会变，空间里的线面角保持不变。' : 'The square base has side 2. Rotating the view changes the apparent angle on screen. The angle in space stays fixed.'}</p>
      <div className="mt-4 flex flex-wrap gap-2">
        <button type="button" aria-pressed={line} onClick={()=>chooseLine(!line)}>{zh ? '直线' : 'Line'} AC₁</button>
        <button type="button" aria-pressed={base} onClick={()=>chooseBase(!base)}>{zh ? '底面' : 'Base'} ABCD</button>
      </div>
      <label>{zh ? '高度' : 'Height'} CC₁ = {height}
        <input type="range" min={1} max={4} value={height} aria-label={zh ? '高度 CC₁' : 'Height CC₁'} onChange={e=>setHeight(e.target.valueAsNumber)} />
      </label>
      <div className="mt-lab-result" aria-live="polite">
        {both ? <>
          <p>{zh ? 'C₁ 的垂足是 C，所以 AC 是 AC₁ 在底面上的正投影。所求角为 ∠C₁AC。' : 'C₁ projects to C, so AC is the projection of AC₁ on the base. The angle we need is ∠C₁AC.'}</p>
          <p className="my-2 font-medium">AC = 2√2　 AC₁ = {measurement.exactLength}</p>
          <p>sin θ = CC₁ / AC₁ = {measurement.ratio}</p>
          <p className="mt-2 text-xl font-semibold text-[var(--mt-blue)]">θ ≈ {measurement.angle.toFixed(2)}°</p>
        </> : next}
      </div>
    </div>
  </section>;
}
