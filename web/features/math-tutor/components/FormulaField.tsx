"use client";

import { useEffect, useRef, useState } from "react";
import { useUnsavedNavigation } from "../hooks/useUnsavedNavigation";
import { useI18n } from "@/lib/i18n";
import "mathlive/fonts.css";

export default function FormulaField({ initial, onApply, onCancel }: {
  initial: string; onApply: (latex: string) => void; onCancel: () => void;
}) {
  const {t} = useI18n();
  const host = useRef<HTMLDivElement>(null);
  const [latex, setLatex] = useState(initial);
  useUnsavedNavigation(latex!==initial ? t("有未插入的公式。"):"",onCancel,latex);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    const root = host.current;
    import("mathlive").then(({MathfieldElement}) => {
      if (!alive || !root) return;
      MathfieldElement.fontsDirectory = null; // bundled CSS includes all fonts
      MathfieldElement.soundsDirectory = null;
      const field = new MathfieldElement();
      field.mathVirtualKeyboardPolicy = "manual";
      field.setAttribute("aria-label", t("公式编辑"));
      field.style.cssText = "width:100%;font-size:22px;color:inherit;background:transparent;border:none";
      field.value = initial;
      field.addEventListener("input", () => setLatex(field.value));
      root.replaceChildren(field);
      field.focus();
    }).catch(() => { if (alive) setFailed(true); });
    return () => { alive = false; root?.replaceChildren(); };
  }, [initial]);
  return <div className="rounded-xl border border-[var(--border)] p-2" onKeyDown={e => { if (e.key === "Escape") onCancel(); }}>
    <div ref={host} className="min-h-10 overflow-x-auto" />
    {failed ? <input aria-label="LaTeX" className="w-full p-2" value={latex} onChange={e=>setLatex(e.target.value)} /> : null}
    <div className="flex items-center gap-2 text-xs">
      <code className="flex-1 truncate text-[var(--muted-foreground)]">{latex || t("输入公式，或打开右侧数学键盘")}</code>
      <button type="button" className="p-2" onClick={onCancel}>{t("取消")}</button>
      <button type="button" disabled={!latex.trim()} className="rounded-lg bg-[var(--primary-soft)] p-2 font-medium text-[var(--primary-text)]" onClick={()=>onApply(latex)}>{t("插入公式")}</button>
    </div>
  </div>;
}
