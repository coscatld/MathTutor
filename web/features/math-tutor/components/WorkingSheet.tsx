"use client";

import {useState} from "react";
import {CheckCircle2, CircleAlert, CircleHelp, RotateCw} from "lucide-react";
import {useI18n} from "@/lib/i18n";
import {useUnsavedNavigation} from "../hooks/useUnsavedNavigation";
import type {ProblemContext} from "../types";

export default function WorkingSheet({feedback, disabled, onCheck, onAsk}: {
  feedback: NonNullable<ProblemContext["working_feedback"]>; disabled:boolean;
  onCheck:(text:string)=>Promise<boolean>; onAsk:(text:string)=>void;
}) {
  const {t} = useI18n();
  const [draft,write] = useState(feedback.text);
  const original = feedback.text.split("\n"), rows=draft.split("\n");
  const [failed, fail] = useState(false);
  const [focus, setFocus] = useState(1);
  const changed = draft!==feedback.text;
  useUnsavedNavigation(changed ? t("有未提交的订正。"):"",()=>write(feedback.text),draft);
  const first = rows.findIndex((line,i)=>line!==original[i]);
  const check = async () => {
    if (disabled || !changed || !draft.trim()) return;
    fail(!await onCheck(draft));
  };
  return <section className="rounded-2xl border border-[var(--border)] bg-[var(--card)] p-4" aria-label={t("解题纸")}>
    <div className="mb-2 flex items-center justify-between gap-2 text-sm"><b>{t("解题纸")} · v{feedback.revision}</b>
      <span className="text-xs text-[var(--muted-foreground)]">{t("修改后整份重验")}</span></div>
    <textarea value={draft} rows={Math.min(6,Math.max(2,rows.length))} aria-label={t("订正步骤")} onSelect={e=>setFocus(draft.slice(0,e.currentTarget.selectionStart).split("\n").length)}
      disabled={disabled} onChange={e=>write(e.target.value)} className="w-full rounded-lg bg-[var(--muted)] px-3 py-2 font-mono leading-7"
      onKeyDown={e=>{if (!e.nativeEvent.isComposing && (e.metaKey || e.ctrlKey) && e.key==="Enter"){e.preventDefault();void check();}}}/>
    <ul className="my-2 space-y-1 text-sm" aria-live="polite">
      {rows.map((line,i)=>{
        if (!line.trim()) return null;
        const meta = first>=0 && i>=first ? null : feedback.lines.find(r=>r.line===i+1);
        const ok = meta?.status==="verified"||meta?.status==="verified_final";
        const wrong = meta?.status==="refuted";
        const Icon = ok ? CheckCircle2 : wrong ? CircleAlert : CircleHelp;
        return <li key={i} className="flex items-start gap-2">
          <Icon size={16} className={`mt-0.5 shrink-0 ${ok?"text-[var(--success)]":wrong?"text-[var(--danger)]":"text-[var(--muted-foreground)]"}`}/>
          <span className="font-mono">{i+1}</span><span>{t(meta?.hint || "待重验")}</span>
        </li>;
      })}
    </ul>
    <div className="flex flex-wrap items-center gap-2 text-xs">
      <button type="button" disabled={disabled||changed||!rows[focus-1]?.trim()} onClick={()=>onAsk(`第 ${focus} 行「${rows[focus-1]}」为什么？`)} className="rounded-lg border border-[var(--border)] p-2 disabled:opacity-40">{t("追问第")} {focus} {t("行")}</button>
      {changed && <button type="button" onClick={()=>write(feedback.text)}>{t("还原")}</button>}
      <button type="button" disabled={disabled||!changed||!draft.trim()} onClick={check} className="ml-auto rounded-lg bg-[var(--primary)] p-2 text-[var(--primary-foreground)] disabled:opacity-40"><RotateCw size={14} className="mr-1 inline"/>{t("重新核验")}</button>
    </div>
    {failed && <p role="alert">{t("提交未完成，订正已保留。")}</p>}
  </section>;
}
