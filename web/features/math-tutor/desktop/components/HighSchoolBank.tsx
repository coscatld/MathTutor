"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { ArrowRight, BookOpen, ChartSpline, Lightbulb, RotateCw, Search } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { productClass } from "@/styles/product-classes";
import { canGraph } from "../../lib/high-school-graph";
import { makeSessionId } from "../../lib/protocol";
import type { BankTerm, StudyAction, StudyProgress, StudyQuestion, StudyResult } from "../../lib/question-bank-types";
import { fetchStudyIndex, studyAction } from "../lib/desktop-api";
import { studyHref } from "../lib/question-bank";

const HighSchoolGraph = dynamic(() => import("../../components/HighSchoolGraph"), { ssr: false });
const levels = ["全部难度", "基础", "进阶", "挑战"];
const btn = productClass("mt-btn mt-btn-sm");
const primary = productClass("mt-btn mt-btn-primary mt-btn-sm");
const fine = "text-xs leading-5 text-[var(--muted-foreground)]";
const normalized = (text: string) => text.normalize("NFKC").replace(/\s|\^/g, "").replace(/−/g, "-").toLowerCase();

type Filter = { keyword: string; level: string; topic: string; scope: string; progress: string; graph: boolean };

export function matches(q: StudyQuestion, point: string, f: Filter) {
  const p = q.progress;
  if (f.level && q.difficulty !== Number(f.level)) return false;
  if (f.scope && q.scope !== f.scope) return false;
  if (f.progress && (!p || (f.progress === "new" && (p.attempts || p.helped))
      || (f.progress === "wrong" && p.last !== "refuted") || (f.progress === "due" && !p.due))) return false;
  if (f.topic === "derivative" && !/^(h2b-u2-|h3b-u1-p2$)/.test(q.point)) return false;
  if (f.topic === "solid" && !/^(h1b-u3-|h2a-u1-|h3b-u5-)/.test(q.point)) return false;
  return (!f.graph || canGraph(q.text)) && normalized([q.text, q.id, q.family, point].join(" ")).includes(normalized(f.keyword));
}

function NumericEntry({ label, busy, onCheck }: { label: string; busy: boolean; onCheck: (answer: string) => void }) {
  const { t } = useI18n();
  const [input, setInput] = useState("");
  return <form className="flex flex-wrap items-end gap-2" onSubmit={e => {e.preventDefault(); if (!busy && input.trim()) onCheck(input);}}>
    <label className="flex min-w-0 flex-1 flex-col gap-2 text-sm font-medium">{label}
      <input className={productClass("mt-input w-full")} autoComplete="off" value={input} onChange={e => setInput(e.target.value)}
        disabled={busy} maxLength={96} placeholder={t("整数、小数或分数")} />
    </label>
    <button type="submit" className={primary} disabled={busy || !input.trim()}>{t("核验")}</button>
  </form>;
}

type Props = { terms: BankTerm[]; navigate: (href: string) => void };

function Sheet({ q, onProgress, navigate, onVariant }: Pick<Props, "navigate"> & {
  q: StudyQuestion; onProgress: (p: StudyProgress) => void; onVariant?: () => void;
}) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [feedback, setFeedback] = useState<{ action: StudyAction; result: StudyResult; input: string } | null>(null);
  const [solution, setSolution] = useState<StudyResult>();
  const [checkpoint, setCheckpoint] = useState("");
  const [hints, setHints] = useState<string[]>([]);
  const [lastHint, setLastHint] = useState(false);
  const [graph, setGraph] = useState(false);
  const [started, setStarted] = useState(false);
  const numeric = q.scope === "numeric";
  const p = q.progress;
  const perform = async (action: StudyAction, answer = "") => {
    if (busy) return;
    setBusy(true);
    setError(false);
    try {
      const result = await studyAction(q, action, answer);
      if (result.progress) onProgress(result.progress);
      if (result.verdict) setFeedback({action, result, input: answer});
      if (result.checkpoint) setCheckpoint(result.checkpoint);
      if (result.hint) {
        setHints(old => [...new Set([...old, result.hint!])]);
        setLastHint((result.progress?.level ?? 1) >= q.hint_count);
      }
      if (action === "solution") setSolution(result);
      if (action === "graph") setGraph(true);
      if (action === "practice") setStarted(true);
    } catch { setError(true); }
    finally { setBusy(false); }
  };
  return <section className={productClass("mt-card min-w-0 space-y-4 p-5")} aria-busy={busy}>
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-sm font-semibold text-[var(--primary-text)]">{q.source === "curriculum" ? t("课程参考题") : q.family}</span>
      <span className={fine}>{t(levels[q.difficulty])} · {q.id}</span>
    </div>
    <p className="whitespace-pre-wrap break-words text-base leading-8">{q.text}</p>
    {numeric && !started && <button type="button" disabled={busy} className={primary} onClick={() => void perform("practice")}>{t("开始练习")}</button>}
    {started && <NumericEntry label={t("我的答案")} busy={busy} onCheck={value => void perform("answer", value)} />}
    {numeric && <p className={fine}>{t("只核验数值。查看提示、分步题、解析或图形后再答，记录为受助练习。")}</p>}
    <div className="flex flex-wrap gap-2">
      {q.hint_count > 0 && <button type="button" className={btn} disabled={busy || lastHint} onClick={() => void perform("hint")}>
        <Lightbulb className="size-4" aria-hidden />{t(hints.length ? "再提示一步" : "给我提示")}
      </button>}
      {numeric && !checkpoint && <button type="button" className={btn} disabled={busy} onClick={() => void perform("checkpoint")}>{t("分步练习")}</button>}
      {canGraph(q.text) && <button type="button" className={btn} disabled={busy} onClick={() => graph ? setGraph(false) : void perform("graph")}>
        <ChartSpline className="size-4" aria-hidden />{t(graph ? "收起图形" : "画图探索")}
      </button>}
      <button type="button" disabled={busy} className={btn} onClick={() => solution ? setSolution(undefined) : void perform("solution")}>
        <BookOpen className="size-4" aria-hidden />{t(solution ? "收起解析" : "查看解析")}
      </button>
    </div>
    {error && <p role="alert" className={fine}>{t("操作未完成。请重新打开题库，确认题目版本。")}</p>}
    {hints.length > 0 && <ol className="list-inside list-decimal space-y-2 border-l-2 border-[var(--primary)] pl-3 text-sm leading-6">
      {hints.map(hint => <li key={hint}>{hint}</li>)}
    </ol>}
    {checkpoint && <NumericEntry label={checkpoint} busy={busy} onCheck={value => void perform("step", value)} />}
    {feedback && <div role="status" className="break-words rounded-lg bg-[var(--muted)] p-3 text-sm leading-6">
      <p className="font-medium">{t(feedback.action === "step" ? "中间步骤" : "我的答案")} · {feedback.input}</p>
      <p>{t(feedback.result.verdict === "verified" ? "这个数值正确。" : feedback.result.verdict === "refuted" ? "这个数值与题设不符。" : "暂时无法核验，请输入一个数。")}</p>
      {feedback.result.mistake && <p>{feedback.result.mistake}</p>}
    </div>}
    {graph && <HighSchoolGraph mode="explore" problem={q.text} />}
    {solution && <div className="space-y-2 rounded-lg bg-[var(--paper)] p-4 text-sm leading-7">
      <h3 className="font-semibold">{t("参考解析")}</h3><p className="whitespace-pre-wrap">{solution.explanation}</p>
      <p className="font-medium">{t("参考答案")}　{solution.answer}</p>
    </div>}
    {numeric && <div className={fine}>
      {p?.first && <p>{t(p.independent ? "独立首答" : "受助首答")} · {t(p.first === "verified" ? "数值正确" : "数值有误")}</p>}
      {p?.due_at && <p>{t("同题族复测")} · {new Date(p.due_at).toLocaleDateString()} · {p.review_round}/3</p>}
      {p?.review_round === 3 && <p>{t("同题族复测已完成")}</p>}
    </div>}
    <div className="flex flex-wrap gap-2 border-t border-[var(--border)] pt-4">
      {onVariant && <button type="button" className={primary} disabled={busy} onClick={onVariant}>
        <RotateCw className="size-4" aria-hidden />{t("同类变式")}
      </button>}
      <button type="button" className={btn} disabled={busy} onClick={() => navigate(studyHref(q, makeSessionId()))}>
        {t("带到对话中")}<ArrowRight className="size-4" aria-hidden />
      </button>
    </div>
  </section>;
}

const initial: Filter = {keyword: "", topic: "", level: "", scope: "", progress: "", graph: false};

export default function HighSchoolBank({ terms, navigate }: Props) {
  const { t } = useI18n();
  const [rows, setRows] = useState<StudyQuestion[]>([]);
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const [active, setActive] = useState("");
  const [filters, setFilters] = useState(initial);
  const [limit, setLimit] = useState(12);
  const pane = useRef<HTMLElement>(null);
  useEffect(() => {
    let live = true;
    void fetchStudyIndex().then(result => {
      if (live) setRows(result.items.sort((a,b) => Number(a.scope !== "numeric") - Number(b.scope !== "numeric")));
    }).catch(() => {if (live) setError(true);});
    return () => { live = false; };
  }, [retry]);
  const titles = useMemo(() => new Map(terms.flatMap(term => term.units.flatMap(u => u.points.map(p => [p.code, p.title] as const)))), [terms]);
  if (error) return <p role="alert">{t("题库暂时无法加载，请重试。")} <button type="button" className={btn} onClick={() => { setError(false); setRetry(n => n+1); }}>{t("重试")}</button></p>;
  if (!rows.length) return <p role="status">{t("正在加载题库…")}</p>;
  const filtered = rows.filter(q => matches(q, titles.get(q.point) ?? "", filters));
  const chosen = rows.find(q => q.id === active) ?? filtered[0];
  const update = (changes: Partial<Filter>) => {setActive(""); setFilters({...filters, ...changes}); setLimit(12);};
  const go = (id: string) => {
    setActive(id);
    if (window.innerWidth < 1024) pane.current?.scrollIntoView({block:"start"});
  };
  const refresh = (p: StudyProgress) => {
    setActive(old => old || chosen.id);
    setRows(old => old.map(row => {
      if (row.id === chosen.id) return {...row, progress: p};
      if (!chosen.variants?.includes(row.id)) return row;
      return {...row, progress: {...row.progress, due_at: p.due_at, review_round: p.review_round,
        due: Boolean(row.progress?.due && p.due_at === row.progress.due_at)}};
    }));
  };
  const variant = chosen?.variants?.find(id => {
    const p = rows.find(r => r.id === id)?.progress;
    return !p?.helped && !p?.attempts;
  }) ?? chosen?.variants?.[0];
  return <>
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <label className="relative min-w-0 flex-[1_1_16rem]">
        <Search aria-hidden className="absolute left-3 top-3 size-4 text-[var(--muted-foreground)]" />
        <input type="search" placeholder={t("搜索题干、知识点或题型")} aria-label={t("搜索题干、知识点或题型")}
          className={productClass("mt-input w-full pl-9")} value={filters.keyword} onChange={e => update({keyword:e.target.value})} />
      </label>
      <select aria-label={t("专题")} value={filters.topic} className={productClass("mt-input w-auto")} onChange={e => update({topic:e.target.value})}>
        <option value="">{t("全部专题")}</option><option value="derivative">{t("导数")}</option><option value="solid">{t("立体几何")}</option>
      </select>
      <select aria-label={t("难度")} value={filters.level} className={productClass("mt-input w-auto")} onChange={e => update({level:e.target.value})}>
        {levels.map((level,i) => <option key={level} value={i || ""}>{t(level)}</option>)}
      </select>
      <select aria-label={t("核验范围")} value={filters.scope} className={productClass("mt-input w-auto")} onChange={e => update({scope:e.target.value})}>
        <option value="">{t("全部类型")}</option><option value="numeric">{t("分步与答案")}</option><option value="reference">{t("参考题")}</option>
      </select>
      <select aria-label={t("练习记录")} value={filters.progress} className={productClass("mt-input w-auto")} onChange={e => update({progress:e.target.value})}>
        <option value="">{t("全部记录")}</option><option value="new">{t("未做")}</option><option value="wrong">{t("待订正")}</option><option value="due">{t("到期复测")}</option>
      </select>
      <label className="flex items-center gap-2 px-1"><input type="checkbox" checked={filters.graph} onChange={e => update({graph:e.target.checked})} />{t("可画图")}</label>
    </div>
    <div className="grid gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] lg:items-start">
      <div className="min-w-0">
        <p className={fine} role="status">{t("共 {count} 道", {count: filtered.length})}</p>
        <ol className="mt-2 max-h-[32vh] space-y-1 overflow-y-auto lg:max-h-[60vh]">
          {filtered.slice(0,limit).map(q => <li key={q.id}>
            <button type="button" aria-pressed={chosen?.id === q.id} onClick={() => go(q.id)}
              className="w-full rounded-lg px-3 py-3 text-left hover:bg-[var(--accent)] aria-pressed:bg-[var(--primary-soft)]">
              <span className={fine}>{titles.get(q.point)} · {t(levels[q.difficulty])}
                {q.progress?.last === "refuted" && " · "+t("待订正")}
                {q.progress?.due && " · "+t("到期复测")}
              </span>
              <span className="mt-1 line-clamp-2 break-words text-sm leading-6">{q.text}</span>
            </button>
          </li>)}
        </ol>
        {limit < filtered.length && <button type="button" className={btn} onClick={() => setLimit(limit+12)}>{t("显示更多")}</button>}
      </div>
      <aside ref={pane} className="min-w-0 scroll-mt-4">
        {chosen && <Sheet key={chosen.id+chosen.revision} q={chosen} onProgress={refresh} navigate={navigate}
          onVariant={variant ? () => { update({...initial, keyword: chosen.family}); go(variant); } : undefined} />}
      </aside>
    </div>
  </>;
}
