import {
  ClipboardCheck,
  Image as ImageIcon,
  MessagesSquare,
  Monitor,
  Repeat,
  Search,
  ShieldCheck,
} from 'lucide-react';
import type { Metadata } from 'next';
import Link from 'next/link';
import { StatusBadge } from '@/components/status-badge';
import { featureCopy, features, type Feature } from '@/lib/features';
import { t } from '@/lib/messages';
import { absUrl, isLocale, type Locale } from '@/lib/site';

const icons = {
  shield: ShieldCheck,
  messages: MessagesSquare,
  clipboard: ClipboardCheck,
  repeat: Repeat,
  search: Search,
  image: ImageIcon,
  monitor: Monitor,
};

export async function generateMetadata({ params }: { params: Promise<{ lang: string }> }): Promise<Metadata> {
  const { lang } = await params;
  const locale: Locale = isLocale(lang) ? lang : 'zh';
  const copy = t(locale).featuresPage;
  return {
    title: copy.title,
    description: copy.intro,
    alternates: { canonical: absUrl(`/${locale}/features/`) },
  };
}

function Card({ feature, locale }: { feature: Feature; locale: Locale }) {
  const Icon = icons[feature.icon];
  const copy = featureCopy(feature, locale);
  const labels =
    locale === 'zh'
      ? { problem: '解决什么问题', how: '如何实现', visible: '用户可以看到什么', limits: '支持范围与限制' }
      : { problem: 'Problem', how: 'How it works', visible: 'What users see', limits: 'Scope and limits' };
  return (
    <article className="rounded-2xl border border-[var(--mt-border)] bg-[var(--mt-card)] p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <Icon className="size-5 text-[var(--mt-blue)]" aria-hidden="true" />
          <h2 className="min-w-0 text-xl font-semibold [overflow-wrap:anywhere]">{copy.name}</h2>
        </div>
        <StatusBadge status={feature.status} locale={locale} />
      </div>
      <dl className="mt-5 grid gap-4">
        {(['problem', 'how', 'visible', 'limits'] as const).map((key) => (
          <div key={key}>
            <dt className="text-sm font-medium text-[var(--mt-blue)]">{labels[key]}</dt>
            <dd className="mt-1 text-sm leading-7 text-[var(--mt-muted)]">{copy[key]}</dd>
          </div>
        ))}
      </dl>
    </article>
  );
}

export default async function FeaturesPage({ params }: { params: Promise<{ lang: string }> }) {
  const { lang } = await params;
  const locale = isLocale(lang) ? lang : 'zh';
  const copy = t(locale).featuresPage;
  return (
    <div className="mt-container py-16">
      <h1 className="text-4xl font-semibold tracking-tight">{copy.title}</h1>
      <p className="mt-4 max-w-3xl text-lg leading-8 text-[var(--mt-muted)]">{copy.intro}</p>
      <section className="mt-8 border-y border-[var(--mt-border)] py-6">
        <h2 className="text-xl font-semibold">{locale === 'zh' ? 'v1.0.0 源码版 · 高中数学' : 'v1.0.0 source · High school math'}</h2>
        <p className="my-3 leading-7">{locale === 'zh' ? '探索参数变化对极值的影响，或作出空间对角线的投影。在线示例在浏览器里运行，旧版桌面安装包尚未包含这些功能。' : 'Explore turning points or project a space diagonal. These examples run in your browser. The earlier desktop installers do not include these features.'}</p>
        <p className="mb-4 max-w-3xl text-sm leading-6 text-[var(--mt-muted)]">
          {locale === 'zh' ? '源码版还可编辑公式、对照题图核对本机转写，并在解题纸上逐行订正。专题练习可核验指定中间量与最终数值，图中读数和未经核验的证明不会记为掌握。' : 'The source release also lets you edit formulas, check local transcriptions against images and revise individual steps. Topic exercises check specific intermediate values and numeric answers. Graph readings and unverified proofs do not count toward mastery.'}
        </p>
        <div className="flex flex-wrap gap-x-8 gap-y-3 font-medium text-[var(--mt-blue)]">
          <Link href={`/${locale}/demo/#calculus`} className="hover:underline">{locale === 'zh' ? '拖动导数图' : 'Explore derivatives'} →</Link>
          <Link href={`/${locale}/demo/#solid`} className="hover:underline">{locale === 'zh' ? '旋转正方体' : 'Rotate the cube'} →</Link>
        </div>
      </section>
      <div className="mt-10 grid gap-5">
        {features.map((feature) => (
          <Card key={feature.id} feature={feature} locale={locale} />
        ))}
      </div>
    </div>
  );
}
