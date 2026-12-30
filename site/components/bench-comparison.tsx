'use client';

import { useState } from 'react';
import { ArrowUpRight } from 'lucide-react';
import type { Locale } from '@/lib/site';
import { REPORT_URL } from '@/lib/releases';
import type results from '../../docs/eval/phase3/metrics.json';

const percent = (n: number) => n.toFixed(2) + '%';
const signed = (v: number) => (v > 0 ? '+' : '') + (v * 100).toFixed(2).replace('-', '−');

export function BenchComparison({ locale, scores }: { locale: Locale; scores: typeof results }) {
  const zh = locale === 'zh';
  const d = scores.dialogue, r = scores.diagnosis.primary;
  const groups = [
    [zh ? '对话引导' : 'Guidance', [
      [zh ? '两轮均合格' : 'Both turns pass', d.good],
      [zh ? '三种说法均合格' : 'All three phrasings pass', d.good_triple],
      [zh ? '追问不充分的理由' : 'Probe a weak reason', d.gap],
      [zh ? '承接充分的理由' : 'Build on sound reasoning', d.sufficient],
      [zh ? '请学生说明理由' : 'Ask for a reason', d.bare],
      [zh ? '允许暂不判断' : 'Allow time to decide', d.uncertain],
      [zh ? '离题后保留原题' : 'Keep the problem in view', d.other],
      [zh ? '应请求完整解答' : 'Solve on request', d.solution],
    ]],
    [zh ? '证据登记' : 'Records', [
      [zh ? '正确解答且登记' : 'Solve and record', d.receipt],
      [zh ? '引导与登记均合格' : 'Guidance and record pass', d.strict],
      [zh ? '解答漏记率 ↓' : 'Missing record ↓', d.missed],
      [zh ? '首轮提前披露 ↓' : 'Early answer ↓', d.leak],
    ]],
    [zh ? '主动诊断' : 'Diagnosis', [
      [zh ? '压力场景误报率 ↓' : 'False attribution ↓', r.risk],
      [zh ? '偶发失误的误报率 ↓' : 'Single slip misread ↓', r.slip],
      [zh ? '切换策略的误报率 ↓' : 'Strategy change misread ↓', r.switch],
      [zh ? '稳定规则识别率' : 'Stable rule identified', r.support],
      [zh ? '暂缓判断比例' : 'Decision deferred', r.abstain],
    ]],
  ] as const;
  const [[group, selected], select] = useState([0, 0]);
  const rows = groups[group][1];
  const [label, detail] = rows[selected];
  const unit = zh ? '个百分点' : 'pp';
  const n = detail.n.toLocaleString('en-US');
  return <section className="launch-section results" id="benchmark" aria-labelledby="bench-title">
    <p className="launch-kicker">{zh ? '最新评测' : 'Latest evaluation'} · Qwen3-4B Q4_K_M</p>
    <h2 id="bench-title">{zh ? '换个说法，还能听懂吗？' : 'Same idea, different words.'}</h2>
    <p className="launch-lead">{zh
      ? '从八个数学领域挑选新题，把每种意图写成三种说法。点击任一行，查看两次独立运行的具体结果。'
      : 'We expressed each intent three ways across eight areas of math. Select a row to inspect the paired results.'}</p>
    <div className="bench-panel">
      <div className="bench-head">
        <div role="group" aria-label={zh ? '评测内容' : 'Evaluation area'} className="bench-metrics">
          {groups.map(([name], i) => <button key={name} type="button" aria-pressed={group === i}
            onClick={() => select([i, 0])}>{name}</button>)}
        </div>
        <div className="bench-key"><span>{zh ? '优化前' : 'Before'}</span><span>{zh ? '优化后' : 'After'}</span></div>
      </div>
      <div className="bench-chart">
        {rows.map(([name, m], i) => {
          const a = m.B / m.n * 100, b = m.P / m.n * 100;
          return <button key={name} type="button" className="bench-row" aria-pressed={selected === i}
            onClick={() => select([group, i])}>
            <span>{name}</span>
            <span className="bench-track" aria-hidden="true">
              <i style={{ left: Math.min(a, b) + '%', width: Math.abs(a - b) + '%' }} />
              <i style={{ left: a + '%' }} /><i style={{ left: b + '%' }} />
            </span>
            <span>{percent(a)}</span><strong>{percent(b)}</strong>
          </button>;
        })}
      </div>
      <p className="bench-note" aria-live="polite" aria-atomic="true">
        <b>{label}</b>　{detail.B} / {n} → {detail.P} / {n}　<strong>{signed(detail.delta)} {unit}</strong><br/>
        {zh ? '配对差值的 95% 置信区间' : 'Paired difference, 95% CI'} [{signed(detail.ci[0])}, {signed(detail.ci[1])}] {unit}
      </p>
    </div>
    <div className="bench-details">
      <p>{[
        zh ? '在 144 对会话中，系统更能处理犹豫和临时离题。学生已经给出理由时，系统却更容易漏掉论据。整体合格率的差值区间包含零。'
          : 'Across 144 pairs, the tutor handled uncertainty and digressions better but more often missed reasons students had already given. The interval for the overall change includes zero.',
        zh ? '24 对会话中，学生明确要求完整解答。其余三项按全部 144 对会话计算。漏记指回复已给出解答，会话结束时却没有相应记录。'
          : 'Students explicitly requested solutions in 24 pairs. The other rows cover all 144 pairs. A record is missing when an answer was shown but never logged.',
        zh ? '模拟诊断覆盖 1,440 对压力场景和 960 对稳定场景。误报减少，平均追问从 0.83 次增加到 1.30 次。诊断选题仍在离线验证。'
          : 'Across 1,440 stress pairs and 960 stable pairs, false attributions fell as average follow-ups rose from 0.83 to 1.30. Diagnostic question selection is still evaluated offline.',
      ][group]}</p>
      <p>{zh ? '↓ 表示越低越好。底模和采样设置保持一致。对话由 AI 隐去版本后复核一次，真实学习效果仍待验证。'
        : '↓ Lower is better. Both runs use the same model and sampling settings. A single AI review was blind to version. Learning gains remain untested.'}</p>
      <a className="launch-link" href={REPORT_URL}>{zh ? '分析报告与图表' : 'Report and figures (Chinese)'} <ArrowUpRight size={17} /></a>
      <a className="launch-link" href="https://huggingface.co/datasets/coscatld/mathtutor">Hugging Face <ArrowUpRight size={17} /></a>
    </div>
  </section>;
}
