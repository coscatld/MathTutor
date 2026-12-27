import type { Metadata } from 'next';
import { MathLab } from '@/components/math-lab';
import { absUrl, isLocale, type Locale } from '@/lib/site';

const titles = { zh: '数学实验室', en: 'Math lab' };
const descriptions = {
  zh: '拖动切线、旋转正方体，或写下方程的解题步骤。这里提供固定例题，全部在浏览器里运行，草稿只保留在当前页面。',
  en: 'Move a tangent, rotate a cube or check an equation. These guided examples run locally in your browser. Drafts stay on this page.',
};

export async function generateMetadata({ params }: { params: Promise<{ lang: string }> }): Promise<Metadata> {
  const { lang } = await params;
  const locale: Locale = isLocale(lang) ? lang : 'zh';
  return { title: titles[locale], description: descriptions[locale], alternates: { canonical: absUrl('/' + locale + '/demo/') } };
}

export default async function DemoPage({ params }: { params: Promise<{ lang: string }> }) {
  const { lang } = await params;
  const locale = isLocale(lang) ? lang : 'zh';
  return <div className="mt-container py-7 sm:py-10">
    <h1 className="mt-home-title text-4xl font-semibold tracking-tight sm:text-5xl">{titles[locale]}</h1>
    <p className="mt-3 mb-5 max-w-3xl leading-relaxed text-[var(--mt-muted)]">{descriptions[locale]}</p>
    <MathLab locale={locale} />
  </div>;
}
