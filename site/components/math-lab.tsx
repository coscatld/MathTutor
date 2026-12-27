'use client';

import { useEffect, useState } from 'react';
import { Box, ChartSpline, Equal } from 'lucide-react';
import type { Locale } from '@/lib/site';
import { PracticeDesk } from './practice-desk';
import { CubicExplorer } from './cubic-explorer';
import { ProjectionExplorer } from './projection-explorer';

const topics = [
  { id: 'calculus', icon: ChartSpline, zh: '导数与极值', en: 'Calculus' },
  { id: 'solid', icon: Box, zh: '立体几何', en: 'Geometry' },
  { id: 'equation', icon: Equal, zh: '解方程', en: 'Equations' },
];

export function MathLab({ locale }: { locale: Locale }) {
  const [selected, select] = useState(topics[0].id);
  useEffect(() => {
    function sync() {
      const next = topics.find(topic => topic.id === location.hash.slice(1));
      select(next?.id ?? topics[0].id);
    }
    sync();
    window.addEventListener('hashchange', sync);
    return () => window.removeEventListener('hashchange', sync);
  }, []);
  return <>
    <nav aria-label={locale === 'zh' ? '互动例题' : 'Interactive examples'} className="mb-5 flex gap-2 border-b border-[var(--mt-border)] sm:gap-6">
      {topics.map(({ id, icon: Icon, ...name }) => (
        <a key={id} href={'#' + id} aria-current={selected === id ? 'location' : undefined}
          className="inline-flex min-h-12 items-center gap-2 border-b-2 border-transparent px-1 text-sm font-semibold text-[var(--mt-muted)] hover:text-[var(--mt-ink)] aria-[current]:border-[var(--mt-blue)] aria-[current]:text-[var(--mt-blue)] sm:px-2 sm:text-base">
          <Icon size={18} aria-hidden="true" className="hidden sm:block" />{name[locale]}
        </a>
      ))}
    </nav>
    <div hidden={selected !== 'calculus'}><CubicExplorer locale={locale} /></div>
    <div hidden={selected !== 'solid'}><ProjectionExplorer locale={locale} /></div>
    <div hidden={selected !== 'equation'}><PracticeDesk locale={locale} /></div>
  </>;
}
