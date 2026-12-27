"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Box, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import styles from "@/styles/high-school.module.css";
import type { SchoolGraphProps, Solid } from "../lib/high-school-graph";
import {
  add, avg, distanceText, dot, interiorAngle, len, linePlane, makeSolid, projector, sameEdge,
  scale, section, sineText, sub, wedgeAngle, type Edge, type Vec3,
} from "../lib/school-solid";
import { useSchoolView } from "./school-view";

const initial = { yaw: -.31, pitch: .42, zoom: 1 };
type Focus = "leg" | "triangle" | "angle" | null;

export default function SchoolSolid({ info, mode, onInsert, onVariant }: SchoolGraphProps & { info: Solid }) {
  const { ref, width, tr } = useSchoolView();
  const detail = mode === "solution" || mode === "explore";
  const [engine, setEngine] = useState<typeof import("../lib/school-camera")>();
  const [fallback, setFallback] = useState(false);
  useEffect(() => {
    let live = true;
    import("../lib/school-camera").then(lib => { if (live) setEngine(lib); }, () => { if (live) setFallback(true); });
    return () => { live = false; };
  }, []);
  const [view, setView] = useState(initial);
  const press = useRef<{id: number; x: number; y: number; pick?: string; view: typeof initial; moved: boolean} | null>(null);
  const [u, v, h] = info.lengths;
  const [height, setHeight] = useState(h);
  const integerHeight = Number.isInteger(h);
  const [showSection, setShowSection] = useState(false);
  const [orientation, setOrientation] = useState(0);
  const [midpoint, setMidpoint] = useState(false);
  const [cut, setCut] = useState(.5);
  const [normal, setNormal] = useState(false);
  const [pair, setPair] = useState<Edge | null>(null);
  const [plane, setPlane] = useState<number | null>(null);
  const [dual, setDual] = useState(!!info.dihedral && detail);
  const [other, setOther] = useState<number | null>(null);
  const [focus, setFocus] = useState<Focus>(null);
  const [picked, setPicked] = useState("");
  const mesh = useMemo(() => makeSolid(info, height), [info, height]);
  const { pts, edges, faces, normals, radius } = mesh;
  const name = (ids: number[]) => ids.map(i => info.names[i]).join("");
  const faceName = (id: number) => name(faces[id]);
  const planes = faces.map((_, i) => i);
  const box = info.shape === "box" || info.shape === "cube";
  const target: Edge = info.target ?? (info.dihedral ? [info.dihedral[1],info.dihedral[2]] : [0, box ? 6 : pts.length - 1]);
  const selected = pair ?? (mode === "solution" && info.target ? target : null);
  const face = plane ?? (mode === "solution" && info.face && mesh.face >= 0 ? mesh.face : null);
  const measuring = detail && selected && face !== null && !dual;
  const measure = measuring ? linePlane(mesh, selected!, face!) : null;
  const [start, foot, end] = measure?.right ?? [];
  const pointName = (p: Vec3) => info.names[pts.findIndex(q => len(sub(p,q)) < 1e-8 * radius)] ?? "H";
  const footName = foot ? pointName(foot) : "";
  const suffix = foot ? pointName(start) + footName : "";
  const exact = info.given && [u, v, height].every(Number.isInteger);
  const both = detail && dual && face !== null && other !== null;
  const angle = both ? interiorAngle(mesh, face!, other!) : null;
  const wedge = detail && dual && face === null && info.dihedral ? info.dihedral.map(i => pts[i]) : null;
  const named = wedge && wedgeAngle(wedge[0],wedge[1],wedge[2],wedge[3]);
  const axis: Vec3 = orientation === 1 ? (info.trirectangular ? [u,-v,0] : [v,-u,0]) :
    orientation === 2 ? [1,1,1] : scale(normals[0],-1);
  const levels = pts.map(p => dot(p,axis));
  const level = Math.min(...levels) * (1-cut) + Math.max(...levels) * cut;
  const sectionPts = detail && showSection ? section(mesh, level, axis) : [];
  const middle = midpoint && selected && detail ? avg(selected.map(i => pts[i])) : null;
  const choices = [...edges];
  if (!edges.some(e => sameEdge(e, target))) choices.push(target);
  const camera = projector(mesh, view.yaw, view.pitch, engine);
  const H = width < 370 ? 224 : 260;
  const px = Math.min(H - 34, width - 48) * .5 * view.zoom;
  function project(p: Vec3) {
    const [x, y] = camera.project(p);
    return [width / 2 + x * px, H / 2 + y * px];
  }
  const points = (arr: Vec3[]) => arr.map(p => project(p).join(",")).join(" ");
  const visible = normals.map(n => dot(n, camera.direction) > 1e-7);
  const direction = (f: number) => avg(faces[f].map(i => pts[i]));
  const drag = tr("拖动旋转，方向键微调", "Drag or use arrow keys to rotate");
  const a = tr("直线", "Line "), b = tr("平面", "Plane ");
  const base = tr("底面", "Base ");
  const zoom = (delta: number) => setView(view => ({ ...view, zoom: Math.min(2.3,Math.max(.55,view.zoom + delta)) }));
  const turn = (view: typeof initial, dx: number, dy: number) =>
    setView({ ...view, yaw: view.yaw - dx, pitch: Math.max(-1.56,Math.min(1.56,view.pitch + dy)) });
  const chooseFace = (i: number) => {
    setFocus(null);
    if (dual && face !== null && face !== i && other === null) setOther(i);
    else { setPlane(i); setOther(null); }
    setPicked(b + faceName(i));
  };
  const chooseLine = (e: Edge) => {
    setPair(e); setPicked(a + name(e)); setFocus(null); setDual(false);
  };
  const pick = (value: string | undefined) => {
    if (!value) return;
    const i = Number(value.slice(1));
    if (value[0] === "f") chooseFace(i);
    if (value[0] === "e") chooseLine(choices[i]);
    if (value[0] === "p") setPicked(info.names[i]);
  };
  const reset = () => {
    setView(initial); setPair(null); setPlane(null); setDual(!!info.dihedral && detail); setOther(null); setFocus(null);
    setHeight(h); setNormal(false); setPicked(""); setShowSection(false); setOrientation(0); setMidpoint(false); setCut(.5);
  };
  const variant = height !== h;
  const lineName = selected ? name(selected) : name(target);
  const title = variant ? tr("长方体变式", "Cuboid variation") : {
    cube:tr("正方体","Cube"), box:tr("长方体","Cuboid"), tetrahedron:tr("四面体","Tetrahedron"),
    pyramid:tr("四棱锥","Pyramid"), prism:tr("三棱柱","Triangular prism"),
  }[info.shape];
  const variantStem = (z: number) => {
    const ids = info.names;
    return `长方体 ${faceName(0)}-${faceName(1)} 中，${ids[0]}${ids[1]}=${u}，${ids[0]}${ids[3]}=${v}，${ids[0]}${ids[4]}=${z}，求直线 ${lineName} 与平面 ${faceName(face ?? 0)} 所成角。`;
  };
  return <figure className={styles.graph} aria-label={tr("空间几何","Spatial geometry")}>
    <figcaption className={styles.top}>
      <div className={styles.row}><Box size={17}/><strong>{title}</strong>
        <span className={styles.small}>{box && info.given ? [u,v,height].join(" × ") : info.given ? tr("按题设绘制","Given dimensions") : tr("示意尺寸","Illustrative dimensions")}</span>
      </div>
      <div className={styles.tools}>
        <button type="button" title={tr("正交俯视","Top view")} onClick={() => setView({ ...initial, yaw:0,pitch:Math.PI / 2 })}>{tr("俯视","Top")}</button>
        <button type="button" aria-label={tr("缩小","Zoom out")} onClick={() => zoom(-.15)}><ZoomOut size={16}/></button>
        <button type="button" aria-label={tr("放大","Zoom in")} onClick={() => zoom(.15)}><ZoomIn size={16}/></button>
        <button type="button" aria-label={tr("复位","Reset")} onClick={reset}><RotateCcw size={15}/></button>
      </div>
    </figcaption>
    <div className={styles.stage} ref={ref}>
      <svg className={styles.canvas + " " + styles.solid} viewBox={`0 0 ${width} ${H}`} tabIndex={0} aria-label={drag}
        data-engine={engine ? "three" : "svg"}
        onKeyDown={e => {
          if (!["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(e.key)) return;
          e.preventDefault();
          turn(view, e.key === "ArrowLeft" ? -.1 : e.key === "ArrowRight" ? .1 : 0, e.key === "ArrowUp" ? .1 : e.key === "ArrowDown" ? -.1 : 0);
        }}
        onPointerDown={e => {
          if (press.current) return;
          press.current = { id:e.pointerId, x:e.clientX, y:e.clientY, pick:(e.target as SVGElement).closest("[data-pick]")?.getAttribute("data-pick") ?? undefined, view, moved:false };
          e.currentTarget.setPointerCapture(e.pointerId);
        }}
        onPointerMove={e => {
          const p = press.current;
          if (!p || p.id !== e.pointerId) return;
          const dx = (e.clientX - p.x), dy = (e.clientY - p.y);
          if (p.moved || Math.hypot(dx, dy) > 4) { p.moved = true; turn(p.view,dx*.012,dy*.012); }
        }}
        onPointerUp={e => {
          const p = press.current;
          if (!p || p.id !== e.pointerId) return;
          if (!p.moved) pick(p.pick);
          press.current = null;
        }} onLostPointerCapture={() => { press.current = null; }}>
        {planes.sort((i,j) => dot(camera.direction,sub(direction(i),direction(j)))).map(i => {
          const active = i === face || (dual && i === other);
          const base = mesh.face === i;
          return <polygon key={i} data-pick={"f"+i} points={points(faces[i].map(k => pts[k]))}
            fill={active || base ? "var(--curve)" : "var(--muted-ink)"}
            fillOpacity={active ? .22 : base ? .095 : visible[i] ? .045 : .01}>
            <title>{b + faceName(i)}</title>
          </polygon>;
        })}
        {mesh.face >= 0 && !dual && !visible[mesh.face] && <polygon points={points(faces[mesh.face].map(i => pts[i]))}
          fill="transparent" data-pick={"f"+mesh.face}><title>{b+faceName(mesh.face)}</title></polygon>}
        {sectionPts.length > 0 && <g pointerEvents="none">
          <polygon points={points(sectionPts)} fill="var(--aux)" fillOpacity=".21" stroke="var(--aux)" strokeWidth="2"/>
          {sectionPts.map((p,i) => <circle key={i} cx={project(p)[0]} cy={project(p)[1]} r="3" fill="var(--aux)"/>)}
        </g>}
        {measure?.right && <polygon points={points(measure.right)} fill="var(--second)" fillOpacity={focus === "triangle" ? ".24" : ".10"} pointerEvents="none"/>}
        {wedge && named && <g pointerEvents="none">
          {[wedge[0],wedge[3]].map((p,i) => <g key={i} stroke={i ? "var(--aux)" : "var(--second)"}>
            <polygon points={points([wedge[1],wedge[2],p])} fill={i ? "var(--aux)" : "var(--second)"} fillOpacity=".2"/>
            <polyline points={points([named.center,add(named.center,scale(named.rays[i],radius*.58))])} strokeWidth="3"/>
          </g>)}
        </g>}
        {choices.map((edge,i) => {
          const active = selected && sameEdge(edge, selected);
          const diagonal = sameEdge(edge, target);
          const hidden = i < edges.length && !mesh.sides[i].some(f => visible[f]);
          const isSide = face !== null && edge.every(p => faces[face].includes(p));
          const coords = points(edge.map(k => pts[k]));
          return <g key={i} data-pick={"e"+i}>
            <title>{a + name(edge)}</title>
            <polyline points={coords} stroke="transparent" strokeWidth="13"/>
            <polyline points={coords} stroke={active ? "var(--second)" : diagonal || isSide ? "var(--curve)" : "var(--ink)"}
              strokeWidth={active ? 3.3 : diagonal ? 2.4 : isSide ? 1.9 : 1.45} opacity={active || diagonal ? 1 : hidden ? .52 : .8}
              strokeDasharray={hidden && !active ? "5 4" : undefined} strokeLinecap="round"/>
          </g>;
        })}
        {measure && selected && <g pointerEvents="none" fill="none" stroke="var(--aux)" strokeWidth={focus === "leg" ? 3.5 : 2.3}>
          <polyline points={points([measure.a,measure.b])}/>
          <polyline points={points([pts[selected[0]],measure.a,measure.b,pts[selected[1]]])} strokeDasharray="5 4"/>
          {measure.right && (() => {
            const along = scale(sub(start,foot), 1 / measure.run), up = scale(sub(end,foot), 1 / measure.rise);
            const d = Math.min(.08*radius, .24*measure.run, .24*measure.rise);
            const l = add(foot,scale(along,d)), h = add(foot,scale(up,d));
            const ray = scale(sub(end,start), Math.min(.25, radius*.21 / measure.line));
            const baseRay = scale(along,-len(ray));
            const marker = Array.from({length:13}, (_,i) => {
              const v = add(scale(baseRay,12-i),scale(ray,i));
              return add(start,scale(v,len(ray)/len(v)));
            });
            const label = project(add(start,scale(sub(marker[6],start),1.55)));
            return <>
              <polyline points={points([l,add(l,scale(up,d)),h])} strokeWidth="1.5"/>
              <polyline points={points([foot,end])} strokeWidth={focus === "leg" ? 3.5 : 2.3}/>
              <polyline points={points(marker)} stroke="var(--second)" strokeWidth={focus === "angle" ? 4 : 2}/>
              <text x={label[0]} y={label[1]} textAnchor="middle" dominantBaseline="central" className={styles.label}>θ</text>
              {footName === "H" && <text x={project(foot)[0]} y={project(foot)[1]+14} className={styles.label}>H</text>}
            </>;
          })()}
        </g>}
        {detail && normal && [face ?? 0,dual ? other : null].map(i => {
          if (i === null) return null;
          const p = direction(i), q = add(p,scale(normals[i],radius*.37));
          return <g key={i} pointerEvents="none">
            <polyline points={points([p,q])} stroke="var(--aux)" strokeDasharray="4 3" strokeWidth="2.5"/>
            <text x={project(q)[0]} y={project(q)[1]} className={styles.label}>n</text>
          </g>;
        })}
        {middle && <g pointerEvents="none">
          <circle cx={project(middle)[0]} cy={project(middle)[1]} r="4" fill="var(--second)" stroke="var(--paper)" strokeWidth="1.5"/>
          <text x={project(middle)[0]+7} y={project(middle)[1]-6} className={styles.label}>{info.names.includes("M") ? "M′" : "M"}</text>
        </g>}
        {pts.map((p,i) => {
          const [x,y] = project(p), bearing = Math.atan2(y-H/2,x-width/2);
          const active = info.names[i] === picked;
          const overlap = view.pitch > 1.45 && (box || info.shape === "prism");
          const dx = overlap ? (p[2] ? 11 : -11) : 14 * Math.cos(bearing);
          return <g key={i} data-pick={"p"+i}>
            <circle cx={x} cy={y} r="9" fill="transparent"/>
            <circle cx={x} cy={y} r={active ? 4.8 : 3.1} stroke="var(--paper)" strokeWidth="1" fill={active ? "var(--second)" : "var(--ink)"}/>
            <text x={x+dx} y={y+14*Math.sin(bearing)} className={styles.label} textAnchor="middle" dominantBaseline="central">{info.names[i]}</text>
          </g>;
        })}
      </svg>
    </div>
    <div className={styles.body}>
      <div className={styles.row}>
        <button type="button" aria-pressed={!!selected && sameEdge(selected,target) && !dual} onClick={() => chooseLine(target)}>{a}{name(target)}</button>
        <button type="button" aria-pressed={face === 0} onClick={() => chooseFace(0)}>{base}{faceName(0)}</button>
        {mesh.face > 0 && <button type="button" aria-pressed={face === mesh.face} onClick={() => chooseFace(mesh.face)}>{b}{faceName(mesh.face)}</button>}
        {detail && <>
          <button type="button" aria-pressed={showSection} onClick={() => setShowSection(!showSection)}>{tr("截面","Slice")}</button>
          <button type="button" aria-pressed={midpoint} onClick={() => { if (!selected) chooseLine(target); setMidpoint(!midpoint); }}>{tr("中点","Midpoint")}</button>
          <button type="button" aria-pressed={normal} onClick={() => setNormal(!normal)}>{tr("法向量","Normals")}</button>
          <button type="button" aria-pressed={dual} onClick={() => { setDual(!dual); setOther(null); }}>{tr("二面角","Dihedral")}</button>
        </>}
      </div>
      {detail && showSection && <>
        <div className={styles.row}>
          <select aria-label={tr("截面方向","Slice orientation")} value={orientation} onChange={e => setOrientation(Number(e.currentTarget.value))}>
            <option value={0}>{tr("平行底面","Horizontal")}</option>
            <option value={1}>{tr("垂直底面","Vertical")}</option>
            <option value={2}>{tr("斜截面","Oblique")}</option>
          </select>
          <span className={styles.small}>{tr("截面顶点数","Vertices")} {sectionPts.length}</span>
        </div>
        <label className={styles.slider}>
          <output>{tr("截面位置","Slice level")} {Math.round(100*cut)}%</output>
          <input aria-label={tr("截面位置","Slice level")} type="range" min=".05" max=".95" step=".05" value={cut} onChange={e => setCut(Number(e.currentTarget.value))}/>
        </label>
      </>}
      {box && detail && <label className={styles.slider}>
        <output>{tr("变式高度","Vary height")} {height}</output>
        <input aria-label={tr("变式高度","Vary height")} type="range" min={integerHeight ? 1 : h/4} max={integerHeight ? Math.ceil(h*2.5) : h*2.5} step={integerHeight ? 1 : h/20} value={height}
          onChange={e => { setHeight(Number(e.currentTarget.value)); if (face === null) setPlane(Math.max(mesh.face,0)); if (!selected) setPair(target); }}/>
      </label>}
      {detail && <div aria-live="polite">
        {dual ? <span>{named && info.dihedral ?
          <>{tr("指定二面角 ","Dihedral ")}{info.names[info.dihedral[0]]}−{name(info.dihedral.slice(1,3))}−{info.names[info.dihedral[3]]} ≈ {Number(named.angle.toFixed(2))}°</> :
          both ? (angle === null ? tr("请选择有公共棱的两个面。","Select two adjacent faces.") :
          `${faceName(face!)} ∩ ${faceName(other!)} · ${tr("内二面角","Interior angle")} ≈ ${Number(angle.toFixed(2))}°`) :
          tr("依次选择两个相邻面，观察它们的内二面角。", "Pick adjacent faces to see their interior angle.")}</span> :
          measure && face !== null ? <div className={styles.proof}>
            {measure.right ? <>
              <button type="button" onClick={() => setFocus("leg")} aria-pressed={focus==="leg"}>
                <span>1</span>{pointName(end)}{footName} ⟂ {faceName(face)} · {tr("投影","Projection")} {suffix}{distanceText(measure.run, exact)}
              </button>
              <button type="button" onClick={() => setFocus("triangle")} aria-pressed={focus==="triangle"}>
                <span>2</span>{tr("直角三角形","Right triangle")} {suffix}{pointName(end)} · {lineName}{distanceText(measure.line, exact)}
              </button>
              <button type="button" onClick={() => setFocus("angle")} aria-pressed={focus==="angle"}>
                <span>3</span>sin θ = {footName}{pointName(end)} / {lineName} {sineText(measure.rise, measure.line, exact)}
              </button>
            </> : <div>{lineName} {measure.relation === "contained" ? "⊂" : measure.relation === "normal" ? "⊥" : measure.relation === "parallel" ? "∥" : tr("与","and")} {faceName(face)}
              {" · "}sin θ {sineText(measure.rise,measure.line,exact)}</div>}
          </div> : <span>{selected ? tr("再点选一个面，观察正投影。","Now select a face to see the projection.") :
            tr("点选一条线和一个面，观察正投影。","Pick a line and a face to see the projection.")}</span>}
        {mesh.face < 0 && <div className={styles.small}>{tr("未匹配题设平面。可选择实体的表面进行探索。","The specified plane was not matched. Pick a boundary face to explore.")}</div>}
        {!info.given && <div className={styles.small}>{tr("尺寸未确定或有冲突。以上读数只描述此示意模型。","Dimensions are incomplete or inconsistent. Readings apply only to this illustration.")}</div>}
      </div>}
      <div className={styles.pickers}>
        <select aria-label={tr("选取点","Pick a point")} value={info.names.includes(picked) ? picked : ""} onChange={e => setPicked(e.currentTarget.value)}>
          <option value="">{tr("点","Point")}</option>
          {info.names.map(n => <option key={n}>{n}</option>)}
        </select>
        {!dual && <select aria-label={tr("选取直线","Pick a line")} value={selected ? choices.findIndex(e => sameEdge(e,selected)) : ""} onChange={e => chooseLine(choices[Number(e.currentTarget.value)])}>
          <option disabled value="">{tr("线","Line")}</option>
          {choices.map((e,i) => <option key={i} value={i}>{name(e)}</option>)}
        </select>}
        <select aria-label={tr("选取平面","Pick a face")} value={(dual && other !== null ? other : face) ?? ""} onChange={e => chooseFace(Number(e.currentTarget.value))}>
          <option disabled value="">{tr("面","Face")}</option>
          {faces.map((f,i) => <option key={i} value={i}>{name(f)}</option>)}
        </select>
        {onInsert && picked && <button type="button" onClick={() => onInsert(picked)}>{tr("插入","Insert")} {picked}</button>}
      </div>
    </div>
    <div className={styles.bottom}>
      <span>{drag}{fallback && tr(" · 简化投影"," · Lightweight projection")}</span>
      {box && detail && onVariant && (face ?? mesh.face) === 0 && <button type="button" className={styles.action} onClick={() => onVariant(variantStem(variant ? height : Math.ceil(h * 1.5)))}>{variant ? tr("练习这个高度","Practice this height") : tr("长方体变式","Cuboid variation")}</button>}
    </div>
  </figure>;
}
