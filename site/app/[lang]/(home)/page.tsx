import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import Link from 'next/link';
import { ArrowDown, ArrowRight, ArrowUpRight } from 'lucide-react';
import { JsonLd } from '@/components/json-ld';
import { WaveField } from '@/components/wave-field';
import { BenchComparison } from '@/components/bench-comparison';
import { StepExample } from '@/components/step-example';
import { ScreenshotFrame } from '@/components/screenshot-frame';
import { isLocale, localePath, REPO_URL } from '@/lib/site';
import { RELEASE_TAG, RELEASE_URL } from '@/lib/releases';
import './launch.css';

export default async function HomePage({ params }: { params: Promise<{ lang: string }> }) {
  const { lang } = await params;
  // Read the published summary at export time, outside the site's bundler root.
  const scores = JSON.parse(readFileSync(resolve('..', 'docs/eval/phase3/metrics.json'), 'utf8'));
  const locale = isLocale(lang) ? lang : 'zh';
  const zh = locale === 'zh';
  const path = (suffix: string) => localePath(locale, suffix);
  return <div className="launch">
    <JsonLd />
    <section className="launch-hero" aria-labelledby="launch-title">
      <WaveField locale={locale} />
      <div className="launch-intro">
        <a className="launch-release" href={RELEASE_URL}>
          {zh ? '数迹' : 'Release'} {RELEASE_TAG} {zh && '现已发布'} <ArrowUpRight size={15} />
        </a>
        <h1 id="launch-title">MathTutor</h1>
        <p>{zh ? '从看懂一道题，到独立解出下一题。' : 'Understand each step. Solve the next one on your own.'}</p>
        <div className="launch-actions">
          <Link className="launch-button" href={path('/download/')}>
            {zh ? '下载桌面版' : 'Download'} <ArrowDown size={17} />
          </Link>
          <Link className="launch-link" href={path('/demo/')}>
            {zh ? '在线体验' : 'Try online'} <ArrowRight size={17} />
          </Link>
          <a className="launch-link" href="#benchmark">
            {zh ? '评测' : 'Results'}
          </a>
        </div>
      </div>
    </section>

    <section className="launch-section step-section" aria-labelledby="step-title">
      <div>
        <p className="launch-kicker">{zh ? '逐行核验' : 'Step verification'}</p>
        <h2 id="step-title">{zh ? <>答案对了，<br />过程也对吗？</> : <>Right answer.<br />Right reasoning?</>}</h2>
        <p className="launch-lead">{zh
          ? '把 2 代回原方程，等式成立。可中间那一步出了错。改一改高亮的数字，让每一步都说得通。'
          : 'Substitute 2 into the original equation and it works. But something went wrong in the middle. Edit the highlighted number to fix the reasoning.'}</p>
        <p className="launch-aside">{zh
          ? '这道例题在浏览器里核验，输入只留在本页。'
          : 'Checked in your browser. Your input stays on this page.'}</p>
        <Link className="launch-link" href={path('/demo/#equation')}>{zh ? '再试一道方程' : 'Practice equations'} <ArrowUpRight size={18} /></Link>
      </div>
      <StepExample locale={locale} />
    </section>

    <section className="launch-section lab-section" aria-labelledby="lab-title">
      <p className="launch-kicker">{zh ? '互动实验室' : 'Interactive lab'}</p>
      <h2 id="lab-title">{zh ? '把猜想拖到眼前。' : 'Put a conjecture in motion.'}</h2>
      <div className="lab-pair">
        <Link href={path('/demo/#calculus')}>
          <div className="lab-figure">
            <svg viewBox="0 0 480 300" aria-hidden="true">
              <path d="M0 150H480M240 0V300" opacity=".3" />
              <path className="lab-curve" d="M40 246 C 173.333 -106 306.667 406 440 54" />
              <g className="lab-tangent">
                <path d="M64 44.4L416 255.6" />
                <circle cx="240" cy="150" r="6" />
              </g>
            </svg>
          </div>
          <h3>{zh ? '拖动切线，找出极值点' : 'Move a tangent to find extrema'} <ArrowUpRight /></h3>
          <p>{zh ? '导数为零的地方，函数一定会转向吗？' : 'Does a zero derivative always mean a turning point?'}</p>
        </Link>
        <Link href={path('/demo/#solid')}>
          <div className="lab-figure">
            <svg viewBox="0 0 480 300" aria-hidden="true">
              <g className="lab-box">
                <path d="M119 95L221 40L361 81L259 136Z M119 220L259 261L361 206V81 M119 95V220M259 136V261" />
                <path strokeDasharray="5 5" d="M221 40V165L119 220M221 165L361 206" opacity=".55" />
                <path d="M119 220L361 206V81Z" className="lab-plane" />
                <path d="M119 220L361 81" className="lab-curve" />
                <circle cx="361" cy="81" r="5" /><circle cx="119" cy="220" r="5" />
              </g>
            </svg>
          </div>
          <h3>{zh ? '转动长方体，观察投影' : 'Rotate a solid to see its projection'} <ArrowUpRight /></h3>
          <p>{zh ? '换一个观察角度，线面角会改变吗？' : 'Does the angle with the base depend on your viewpoint?'}</p>
        </Link>
      </div>
    </section>

    <BenchComparison locale={locale} scores={scores} />

    <section className="launch-section sources-section" aria-labelledby="source-title">
      <div>
        <p className="launch-kicker">{zh ? '知识探索' : 'Knowledge exploration'}</p>
        <h2 id="source-title">{zh ? '带着问题，回到原文。' : 'Follow a question to its source.'}</h2>
        <p className="launch-lead">{zh
          ? '在桌面端查找一个概念，对照百科、教材和自己的讲义，点开出处核对公式成立的条件。'
          : 'Use the desktop app to compare definitions from reference works, textbooks and your own notes. Open a source to check the assumptions behind a formula.'}</p>
        <Link className="launch-link" href={path('/docs/user/knowledge-exploration/')}>{zh ? '查看使用指南' : 'Read the guide'} <ArrowUpRight size={17}/></Link>
      </div>
      <ScreenshotFrame src="/screenshots/knowledge-desktop.png" alt={zh ? '桌面端的资料工作台' : 'Desktop reference workspace'} />
    </section>

    <section className="launch-section launch-end">
      <h2>{zh ? '开始你的第一道题。' : 'Try your first problem.'}</h2>
      <div className="launch-actions">
        <Link className="launch-button" href={path('/download/')}>{zh ? '获取 MathTutor' : 'Get MathTutor'} <ArrowRight size={17}/></Link>
        <a className="launch-link" href={REPO_URL}>GitHub <ArrowUpRight size={16} /></a>
      </div>
      <div className="launch-foot">
        <Link href={path('/docs/user/quick-start/')}>{zh ? '快速入门' : 'Quick start'}</Link>
        <Link href={path('/docs/user/learning-evidence/')}>{zh ? '学习记录' : 'Learning records'}</Link>
        <Link href={path('/docs/user/privacy/')}>{zh ? '隐私说明' : 'Privacy'}</Link>
        <Link href={path('/architecture/')}>{zh ? '系统架构' : 'Architecture'}</Link>
      </div>
    </section>
  </div>;
}
