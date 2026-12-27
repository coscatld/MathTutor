"use client";

import { productClass } from "@/styles/product-classes";

import {useI18n} from "@/lib/i18n";
import katex from "katex";
import { ArrowRight, CircleCheck } from "lucide-react";
import BrandMark from "@/components/common/BrandMark";

export const STARTER_PROBLEMS = [
  { label: "先练移项", text: "2x+3=7", kind: "一元一次方程", tex: "2x+3=7" },
  { label: "探索极值点", text: "讨论 f(x)=x³−3ax 的极值点个数，a 是实数", kind: "导数与参数", tex: "x^3-3ax" },
  { label: "作出正投影", text: "正方体 ABCD-A₁B₁C₁D₁ 的棱长为 2，求直线 AC₁ 与平面 ABCD 所成角。为什么不能直接看图量角？", kind: "立体几何", tex: "\\angle(AC_1,ABCD)" },
] as const;

// Static, trusted TeX: rendered once at module load.
const TYPESET = STARTER_PROBLEMS.map(problem => katex.renderToString(problem.tex, { throwOnError: false, output: "html" }));

export default function TutorWelcome({ disabled, onChoose }: { disabled: boolean; onChoose: (text: string) => void }) {
  const {t} = useI18n();
  return <section className={productClass("mt-tutor-welcome")} aria-label={t("开始数学辅导")}>
    <div className={productClass("mt-welcome-field mt-paper")} aria-hidden="true" />
    <div className={productClass("mt-empty-mark")}><BrandMark className="h-6 w-6" /></div>
    <p className={productClass("mt-welcome-eyebrow")}><CircleCheck className="h-3.5 w-3.5" aria-hidden="true" />{t("写步骤 · 探索图形")}</p>
    <h2 className={productClass("mt-welcome-title")}>{t("今天，我们从哪道题")}<em>{t("开始？")}</em></h2>
    <p className="mt-3 max-w-xl text-[15px] leading-7 text-[var(--muted-foreground)]">{t("发来题目或写下你的第一步，我会陪你逐步检查。也可以先选一道题试试。")}</p>
    <div className={productClass("mt-starter-problems")}>
      {STARTER_PROBLEMS.map((problem, index) => <button key={problem.text} type="button" disabled={disabled} aria-label={`${t(problem.label)}：${t(problem.kind)} ${problem.text}`} className={productClass("mt-starter-problem mt-rise")} onClick={() => { if (!disabled) onChoose(problem.text); }}>
        <span className={productClass("flex items-center justify-between gap-2")}><span className={productClass("mt-starter-index")}>0{index + 1}</span><span className={productClass("mt-starter-arrow")}><ArrowRight className="h-3.5 w-3.5" aria-hidden="true" /></span></span>
        <span className={productClass("mt-starter-equation")} aria-hidden="true" dangerouslySetInnerHTML={{ __html: TYPESET[index] }} />
        <span className={productClass("mt-starter-label")}>{t(problem.label)}</span>
        <span className={productClass("mt-starter-kind")}>{t(problem.kind)}</span>
      </button>)}
    </div>
    <p className={productClass("mt-welcome-scope")}>{t("支持文字、公式和题图。可随时请求提示或完整解答。")}</p>
  </section>;
}
