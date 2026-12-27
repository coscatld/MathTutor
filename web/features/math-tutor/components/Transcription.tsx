"use client";

import {useEffect, useRef, useState} from "react";
import {RotateCw, Undo2, X} from "lucide-react";
import {apiFetch, apiUrl} from "@/lib/api";
import {useI18n} from "@/lib/i18n";
import {applyTranscription} from "../lib/transcription";
import type {ChatAttachment} from "../lib/attachments";

type Point = {x: number; y: number};
type Row = {text:string; confidence:number|null};

export default function Transcription({image, onApply, onClose}: {
  image: ChatAttachment; onApply:(text:string)=>void; onClose:()=>void;
}) {
  const {t} = useI18n();
  const dialog = useRef<HTMLDialogElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const source = useRef<HTMLImageElement|null>(null);
  const [rotation, rotate] = useState(0);
  const [crop, setCrop] = useState<[Point,Point] | null>(null);
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const [status, setStatus] = useState("");
  const [draft, setDraft] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const editor = useRef<HTMLTextAreaElement>(null);
  const recrop = (region:[Point,Point]|null) => {
    setStatus(""); setConfirmed(false); setCrop(region);
  };
  const abort = useRef<AbortController|null>(null);
  const draw = (img: HTMLImageElement, turns:number) => {
    const c = canvas.current;
    if (!c) return;
    const scale = Math.min(1,3000/Math.max(img.naturalWidth,img.naturalHeight));
    const w = Math.max(1,Math.round(img.naturalWidth*scale)), h = Math.max(1,Math.round(img.naturalHeight*scale));
    c.width = turns%2 ? h : w;
    c.height = turns%2 ? w : h;
    const ctx = c.getContext("2d")!;
    ctx.translate(c.width/2,c.height/2);
    ctx.rotate(turns*Math.PI/2);
    ctx.drawImage(img,-w/2,-h/2,w,h);
    setReady(true);
  };
  useEffect(()=>{
    dialog.current?.showModal();
    const img = new Image();
    img.onload = () => { source.current = img; draw(img,0); };
    img.onerror = () => setStatus(t("无法读取图片，请换一张。"));
    img.src = image.previewUrl;
    return () => { img.onload = img.onerror = null; abort.current?.abort(); };
  },[image.previewUrl]);
  const pos = (e:React.PointerEvent<HTMLCanvasElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const clamp = (n:number)=>Math.max(0,Math.min(n,1));
    return {x:clamp((e.clientX-box.left)/box.width),y:clamp((e.clientY-box.top)/box.height)};
  };
  const [a,b] = crop ?? [{x:0,y:0},{x:1,y:1}];
  const x = Math.min(a.x,b.x), y = Math.min(a.y,b.y), w = Math.abs(a.x-b.x), h = Math.abs(a.y-b.y);
  const recognize = async () => {
    const c = canvas.current;
    if (!c || busy || !ready) return;
    const start = editor.current?.selectionStart ?? 0, end = editor.current?.selectionEnd ?? 0;
    setBusy(true); setStatus(t("正在本机识别…")); setConfirmed(false);
    try {
      abort.current = new AbortController();
      const clipped = document.createElement("canvas");
      clipped.width = Math.round(w*c.width); clipped.height = Math.round(h*c.height);
      const sx = Math.round(x*c.width), sy = Math.round(y*c.height);
      clipped.getContext("2d")!.drawImage(c,sx,sy,clipped.width,clipped.height,0,0,clipped.width,clipped.height);
      const file = await new Promise<Blob>((resolve,reject)=>clipped.toBlob(blob=>blob ? resolve(blob) : reject()));
      const form = new FormData();
      form.append("file",file,"selection.png");
      const response = await apiFetch(apiUrl("/api/v2/math-tutor/image-transcription"),{method:"POST",body:form,signal:abort.current.signal});
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : t("本机识别不可用，请手动录入。"));
      const rows:Row[] = data.lines;
      if (!rows.length) throw new Error(t("没有读到文字，请调整选区或手动录入。"));
      const {text, uncertain} = applyTranscription(draft,start,end,rows);
      setConfirmed(false);
      setDraft(text);
      setStatus(data.engine+" · "+(uncertain.length ? t("请重点核对行号")+" "+uncertain.join("、") : t("请对照原图核对")));
    } catch(e) {setStatus(e instanceof Error ? e.message : t("本机识别不可用，请手动录入。"));}
    finally {setBusy(false);}
  };
  return <dialog ref={dialog} onCancel={onClose} aria-label={t("对照转写")} className="fixed inset-0 m-auto max-h-[92dvh] w-[min(850px,94vw)] overflow-auto rounded-2xl bg-[var(--card)] p-5 text-[var(--foreground)] shadow-xl backdrop:bg-black/50">
    <header className="flex items-center justify-between"><strong>{t("对照转写")}</strong><button type="button" aria-label={t("关闭")} onClick={onClose}><X size={20}/></button></header>
    <p className="my-2 text-sm text-[var(--muted-foreground)]">{t("在图上拖选识别区域。仅将选区交给本机服务，不保存或发送给模型。")}</p>
    <div className="flex max-h-[38dvh] justify-center overflow-hidden rounded-xl bg-[var(--muted)] p-2">
      <div className="relative flex min-w-0">
        <canvas ref={canvas} className="max-h-[35dvh] max-w-full cursor-crosshair touch-none self-center"
          onPointerDown={e=>{if (busy) return; e.currentTarget.setPointerCapture(e.pointerId); recrop([pos(e),pos(e)]);}}
          onPointerMove={e=>{if (crop && e.currentTarget.hasPointerCapture(e.pointerId)) setCrop([crop[0],pos(e)]);}}
          />
        {crop && <div className="pointer-events-none absolute border-2 border-[var(--primary)] bg-[var(--primary)]/10" style={{left:x*100+"%",top:y*100+"%",width:w*100+"%",height:h*100+"%"}}/>}
      </div>
    </div>
    <div className="my-2 flex flex-wrap gap-4 text-sm">
      <button type="button" disabled={!ready||busy} onClick={()=>{recrop(null); rotate(rotation+1); draw(source.current!, rotation+1);}}><RotateCw size={15} className="mr-1 inline"/>{t("旋转")}</button>
      <button type="button" disabled={busy} onClick={()=>recrop(null)}><Undo2 size={15} className="mr-1 inline"/>{t("整图")}</button>
      <button type="button" disabled={!ready || busy || w<.015 || h<.015} className="rounded-lg bg-[var(--primary-soft)] px-3 py-2 font-semibold text-[var(--primary-text)]" onClick={recognize}>{t("本机识别")}</button>
      <span role="status" className="self-center text-xs">{w<.015 || h<.015 ? t("选区太小，请重新框选或点整图。") : status}</span>
    </div>
    <p className="mb-1 text-xs text-[var(--muted-foreground)]">{t("选中文字后重新识别，只替换选中部分。未选中文字会替换全文。")}</p>
    <textarea ref={editor} className="w-full rounded-xl border border-[var(--border)] bg-transparent p-3" aria-label={t("可编辑转写")} rows={4} disabled={busy} value={draft} placeholder={t("也可以直接对照图片输入文字")} onChange={e=>{setDraft(e.target.value);setConfirmed(false);}}/>
    <footer className="mt-2 flex flex-wrap items-center justify-between gap-3 text-sm">
      <label><input type="checkbox" disabled={busy || !draft.trim()} checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/> {t("已核对符号、指数、点标和题设")}</label>
      <button type="button" disabled={busy || !confirmed || !draft.trim()} className="rounded-xl bg-[var(--primary)] px-4 py-2 text-[var(--primary-foreground)] disabled:opacity-40" onClick={()=>onApply(draft.trim())}>{t("仅插入文字")}</button>
    </footer>
  </dialog>;
}
