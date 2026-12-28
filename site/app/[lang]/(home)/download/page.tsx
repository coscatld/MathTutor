import type { Metadata } from 'next';
import Link from 'next/link';
import { Apple, Monitor } from 'lucide-react';
import { CURRENT_ASSETS, RELEASE_TAG, RELEASE_URL, DESKTOP_TAG, DESKTOP_URL, SOURCE_URL, REPORT_URL } from '@/lib/releases';
import { t } from '@/lib/messages';
import { absUrl, isLocale, localePath, type Locale } from '@/lib/site';

export async function generateMetadata({ params }: { params: Promise<{ lang: string }> }): Promise<Metadata> {
  const { lang } = await params;
  const locale: Locale = isLocale(lang) ? lang : 'zh';
  const copy = t(locale).downloadPage;
  return {
    title: copy.title,
    description: copy.intro,
    alternates: { canonical: absUrl(`/${locale}/download/`) },
  };
}

export default async function DownloadPage({ params }: { params: Promise<{ lang: string }> }) {
  const { lang } = await params;
  const locale = isLocale(lang) ? lang : 'zh';
  const copy = t(locale).downloadPage;

  return (
    <div className="mt-container py-16">
      <h1 className="mt-2 text-4xl font-semibold tracking-tight">{copy.title}</h1>
      <p className="mt-4 max-w-3xl text-lg leading-8 text-[var(--mt-muted)]">{copy.intro}</p>

      <section className="my-10 rounded-3xl bg-[var(--mt-ink)] p-7 text-[var(--mt-card)] sm:p-10">
        <h2 className="text-3xl font-semibold">MathTutor {RELEASE_TAG}</h2>
        <p className="mt-4 max-w-2xl leading-7">{locale === 'zh'
          ? '源码版包含高中数学工作台、四选一自适应推理与复现实验。本版未发布 EXE 或 DMG。'
          : 'The source release includes the high school workspace, adaptive multiple-choice reasoning and the reproducible experiment. No EXE or DMG was built for this version.'}</p>
        <div className="mt-6 flex flex-wrap items-center gap-x-7 gap-y-4">
          <a className="rounded-full bg-[var(--mt-card)] px-5 py-3 font-medium text-[var(--mt-ink)]" href={SOURCE_URL}>{locale === 'zh' ? '下载源码 ZIP' : 'Source ZIP'}</a>
          <a className="underline underline-offset-4" href={RELEASE_URL}>{locale === 'zh' ? '发布说明与附件' : 'Release notes and files'}</a>
          <a className="underline underline-offset-4" href={REPORT_URL}>{locale === 'zh' ? '评测报告' : 'Evaluation report'}</a>
          <Link className="underline underline-offset-4" href={localePath(locale, '/docs/developer/development-setup')}>{locale === 'zh' ? '从源码启动' : 'Run from source'}</Link>
        </div>
      </section>
      <h2 className="text-2xl font-semibold">{locale === 'zh' ? '历史桌面安装包' : 'Earlier desktop installers'}</h2>
      <a className="mt-2 inline-block text-[var(--mt-blue)] hover:underline" href={DESKTOP_URL}>{DESKTOP_TAG}</a>
      <div className="mt-5 grid gap-5 md:grid-cols-2">
        {CURRENT_ASSETS.map((asset) => {
          const Icon = asset.id === 'macos-arm64' ? Apple : Monitor;
          const download = locale === 'zh' ? '下载' : 'Download';
          const size = `${(asset.sizeBytes / 1_000_000).toFixed(1)} MB`;
          return (
            <article key={asset.id} className="min-w-0 rounded-2xl border border-[var(--mt-border)] bg-[var(--mt-card)] p-6">
              <Icon className="size-5 text-[var(--mt-blue)]" aria-hidden="true" />
              <h2 className="mt-3 text-xl font-semibold">
                {asset.os} · {asset.arch}
              </h2>
              <p className="mt-2 break-words text-sm text-[var(--mt-muted)]">{asset.filename}</p>
              <a
                href={asset.url}
                aria-label={`${download} ${asset.os} ${asset.arch} · ${size}`}
                className="mt-5 inline-flex min-h-11 items-center rounded-full bg-[var(--mt-blue)] px-5 text-[var(--mt-on-blue)]"
              >
                {`${download} · ${size}`}
              </a>
              <p className="mt-4 text-sm leading-7">{locale === 'zh' ? asset.notes : asset.notesEn}</p>
              <details className="mt-4 text-sm">
                <summary className="cursor-pointer text-[var(--mt-blue)]">
                  {locale === 'zh' ? '核对 SHA-256 与文件大小' : 'Check SHA-256 and file size'}
                </summary>
                <p className="mt-2">{asset.sizeBytes.toLocaleString('en-US')} {locale === 'zh' ? '字节' : 'bytes'}</p>
                <code className="mt-1 block select-all break-all text-xs leading-5">{asset.sha256}</code>
              </details>
            </article>
          );
        })}
      </div>

      <p className="mt-6 text-sm leading-6 text-[var(--mt-muted)]">
        {locale === 'zh' ? '历史安装包不含 v1.0.0 的高中工作台和自适应推理。' : 'These installers predate the high school workspace and adaptive routing. '}
        <Link href={localePath(locale, '/demo')} className="text-[var(--mt-blue)] underline">
          {locale === 'zh' ? '在线体验导数与立体几何' : 'Try calculus and geometry online'}
        </Link>
      </p>
      <section className="mt-8 grid gap-4 md:grid-cols-2">
        <article className="rounded-2xl border border-[var(--mt-border)] p-6">
          <h2 className="font-semibold">{copy.unsignedTitle}</h2>
          <p className="mt-2 text-sm leading-7 text-[var(--mt-muted)]">{copy.unsignedBody}</p>
        </article>
        <article className="rounded-2xl border border-[var(--mt-border)] p-6">
          <h2 className="font-semibold">{copy.notes}</h2>
          <ul className="mt-2 list-disc space-y-2 pl-5 text-sm leading-7">
            <li>
              <a href={DESKTOP_URL} className="underline">
                {copy.releases}
              </a>
            </li>
            <li>
              <Link href={localePath(locale, '/docs/user/installation')} className="underline">
                {locale === 'zh' ? '安装与升级指南' : 'Installation and upgrade guide'}
              </Link>
            </li>
          </ul>
        </article>
      </section>
    </div>
  );
}
