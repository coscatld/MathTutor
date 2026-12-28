'use client';

import { useState } from 'react';
import { ArrowUpRight } from 'lucide-react';
import type { Locale } from '@/lib/site';
import { REPORT_URL } from '@/lib/releases';
import type results from '../../docs/eval/v4/test_scores.json';

const domains = [
  ['all', '全部', 'All'],
  ['high_school', '高中数学', 'High school'],
  ['calculus', '微积分', 'Calculus'],
  ['linear_algebra', '线性代数', 'Linear algebra'],
  ['statistics', '统计学', 'Statistics'],
] as const;
const metrics = [
  ['accuracy', '正确率', 'Accuracy'],
  ['mean_output_tokens', '平均输出', 'Output tokens'],
  ['mean_latency_ms', '平均延迟', 'Mean latency'],
] as const;
const arms = [
  ['fast', '原生快答', 'Thinking off'],
  ['think', '原生全量思考', 'Thinking on'],
  ['adaptive', 'MathTutor 自适应', 'MathTutor adaptive'],
] as const;

export function BenchComparison({ locale, scores }: { locale: Locale; scores: typeof results }) {
  const zh = locale === 'zh';
  const [domain, choose] = useState<typeof domains[number][0]>('all');
  const [metric, measure] = useState<typeof metrics[number][0]>('accuracy');
  const data = domain === 'all' ? scores.arms : scores.by_domain[domain];
  const max = metric === 'accuracy' ? 1 : Math.max(...arms.map(([arm]) => data[arm][metric]));
  const format = (v: number) => metric === 'accuracy' ? (v * 100).toFixed(2) + '%'
    : metric === 'mean_latency_ms' ? (v / 1000).toFixed(2) + (zh ? ' 秒' : ' s')
    : v.toFixed(2);
  const count = data.adaptive.n.toLocaleString('en-US');
  const diff = data.adaptive.correct - data.think.correct;
  const delta = diff > 0 ? '+' + diff : String(diff).replace('-', '−');
  const domainName = domains.find(row => row[0] === domain)![zh ? 1 : 2];
  return <section className="launch-section results" id="benchmark" aria-labelledby="bench-title">
    <p className="launch-kicker">MathTutor Bench V4</p>
    <h2 id="bench-title">{zh ? '哪些题值得多想一会儿？' : 'When does it pay to think longer?'}</h2>
    <p className="launch-lead">{zh
      ? '对四选一问题，数学工具能唯一确定答案时直接作答。其余题目由模型快答，或在预计正确率增益达到 0.21 时开启思考。'
      : 'For a four-choice problem, an exact tool gets the first try. If it cannot isolate one answer, the model thinks longer only when the predicted gain in accuracy reaches 0.21.'}</p>
    <div className="bench-panel">
      <div className="bench-head">
        <div role="group" aria-label={zh ? '比较指标' : 'Compare metrics'} className="bench-metrics">
          {metrics.map(([id, cn, en]) => <button key={id} type="button"
            aria-pressed={metric === id} onClick={() => measure(id)}>{zh ? cn : en}</button>)}
        </div>
        <select aria-label={zh ? '选择学科' : 'Choose subject'} value={domain}
          onChange={e => choose(e.target.value as typeof domain)}>
          {domains.map(([id, cn, en]) => <option key={id} value={id}>{zh ? cn : en}</option>)}
        </select>
      </div>
      <div className="bench-chart" aria-live="polite" aria-atomic="true">
        <p className="bench-caption">{domainName} · {count} {zh ? '题' : 'questions'} · {metric === 'accuracy' ?
          (zh ? '答对题数 / 总题数' : 'Correct / total') : metric === 'mean_output_tokens' ?
            (zh ? '每题输出 token' : 'Output tokens per question') : (zh ? '每题用时（秒）' : 'Seconds per question')}</p>
        {arms.map(([arm, cn, en]) => {
          const row = data[arm];
          return <div key={arm} className={'bench-row ' + arm}>
            <span>{zh ? cn : en}</span>
            <div className="bench-track" aria-hidden="true">
              <div style={{ width: (100 * row[metric] / max) + '%' }} />
            </div>
            <strong>{format(row[metric])}</strong>
            {metric === 'accuracy' && <small>{row.correct} / {count}</small>}
          </div>;
        })}
        <p className="bench-note">{zh ? '自适应相对全量思考，答对题数变化 ' : 'Change in correct answers vs. full thinking '}
          <b>{delta}</b>{zh ? ' 题。' : '.'}
          {domain === 'linear_algebra' && (zh
            ? '其中线性方程组 96 题全部走快答，答对数从 93 降至 35。'
            : 'All 96 linear systems took the fast route. Correct answers fell from 93 to 35.')}</p>
      </div>
    </div>
    <div className="bench-details">
      <p>{zh
        ? '在全部 1,152 道自建留出题上，自适应比全量思考平均少输出 44.41% 的 token，平均延迟从 25.61 秒降到 15.60 秒。正确率从 80.38% 降到 76.91%，差值的配对 95% 置信区间为 −14.50 至 +3.30 个百分点。'
        : 'Across all 1,152 held-out MathTutor questions, adaptive routing used 44.41% fewer output tokens than full thinking. Mean latency fell from 25.61 s to 15.60 s. Accuracy went from 80.38% to 76.91% (paired 95% interval for the difference, −14.50 to +3.30 percentage points).'}</p>
      <p>{zh
        ? '三组独立作答，使用同一 Qwen3-4B Q4_K_M 和 RTX 4060 Laptop GPU。结果只反映这批选择题的作答表现，学生能否学会还需单独验证。'
        : 'Three independent runs used the same Qwen3-4B Q4_K_M on an RTX 4060 Laptop GPU. These results measure multiple-choice performance. Student learning requires a separate study.'}</p>
      <a className="launch-link" href={REPORT_URL}>{zh ? '阅读完整实验报告' : 'Full report in Chinese'} <ArrowUpRight size={17} /></a>
    </div>
  </section>;
}
