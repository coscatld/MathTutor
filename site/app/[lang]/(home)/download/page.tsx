import type { Metadata } from 'next';
import Link from 'next/link';
import { Apple, ArrowDownToLine, ArrowUpRight, Monitor } from 'lucide-react';
import { CURRENT_ASSETS, RELEASE_TAG, RELEASE_URL, SOURCE_URL, REPORT_URL } from '@/lib/releases';
import { t } from '@/lib/messages';
import { absUrl, isLocale, localePath } from '@/lib/site';

export async function generateMetadata({ params }: { params: Promise<{ lang: string }> }): Promise<Metadata> {
  const { lang } = await params;
  const locale = isLocale(lang) ? lang : 'zh';
  const copy = t(locale).downloadPage;
  return { title: copy.title, description: copy.intro, alternates: { canonical: absUrl(`/${locale}/download/`) } };
}

export default async function DownloadPage({ params }: { params: Promise<{ lang: string }> }) {
  const { lang } = await params;
  const locale = isLocale(lang) ? lang : 'zh';
  const zh = locale === 'zh';
  const copy = t(locale).downloadPage;
  return (
    <div className="mt-container py-12 sm:py-20">
      <header className="relative isolate overflow-hidden pb-10 pt-1">
        <svg className="pointer-events-none absolute top-0 right-0 -z-10 hidden h-full w-[45%] text-[var(--mt-blue)] lg:block"
          viewBox="0 0 480 200" aria-hidden="true">
          {Array.from({length: 19}, (_, i) => <path key={i} fill="none" stroke="currentColor" opacity={0.16 + i / 27}
            d={`M 0 100 C 80 ${96 - i * 7}, 160 ${96 - i * 7}, 240 100 S 400 ${100 + i * 7}, 480 100`} />)}
        </svg>
        <a href={RELEASE_URL} className="inline-flex items-center gap-1 font-medium text-[var(--mt-blue)] hover:underline">
          MathTutor {RELEASE_TAG} <ArrowUpRight size={16} />
        </a>
        <h1 className="mt-4 text-4xl font-semibold tracking-tight sm:text-6xl">{copy.title}</h1>
        <p className="mt-5 text-base leading-7 text-pretty lg:max-w-[52%]">{copy.intro}</p>
      </header>
      <div className="grid gap-5 md:grid-cols-2">
        {CURRENT_ASSETS.map(asset => {
          const mac = asset.id === 'macos-arm64';
          const Icon = mac ? Apple : Monitor;
          const download = zh ? '下载' : 'Download';
          const size = `${(asset.sizeBytes / 1_000_000).toFixed(1)} MB`;
          return <article key={asset.id} className="min-w-0 rounded-3xl bg-[var(--mt-card)] p-5 ring-1 ring-[var(--mt-border)] sm:p-9">
            <Icon size={32} strokeWidth={1.6} aria-hidden="true" />
            <h2 className="mt-5 text-lg font-semibold sm:text-2xl">{asset.os} · {asset.arch}</h2>
            <p className="mt-2 text-sm">{zh ? asset.notes : asset.notesEn}</p>
            <a href={asset.url} aria-label={`${download} ${asset.os} ${asset.arch} · ${size}`}
              className="mt-6 inline-flex min-h-12 items-center gap-1 rounded-full bg-[var(--mt-blue)] px-3 text-[13px] font-medium whitespace-nowrap text-[var(--mt-on-blue)] hover:opacity-90 sm:gap-2 sm:px-5 sm:text-base">
              <ArrowDownToLine size={18} />{`${download} ${mac ? 'DMG' : 'EXE'} · ${size}`}
            </a>
            <details className="mt-6 border-t border-[var(--mt-border)] pt-4 text-sm">
              <summary className="cursor-pointer text-[var(--mt-blue)]">{zh ? '核对文件与 SHA-256' : 'Verify file and SHA-256'}</summary>
              <p className="mt-3 break-all">{asset.filename} · {asset.sizeBytes.toLocaleString('en-US')} {zh ? '字节' : 'bytes'}</p>
              <code className="mt-2 block select-all break-all text-xs leading-5">{asset.sha256}</code>
            </details>
          </article>;
        })}
      </div>
      <section className="mt-10 max-w-3xl">
        <h2 className="font-semibold">{copy.unsignedTitle}</h2>
        <p className="mt-3 leading-7">{copy.unsignedBody}</p>
        <div className="mt-6 flex flex-wrap gap-x-7 gap-y-3 text-[var(--mt-blue)] underline underline-offset-4">
          <Link href={localePath(locale, '/docs/user/installation/')}>{zh ? '安装与升级' : 'Install and update'}</Link>
          <a href={RELEASE_URL}>{zh ? '发布说明' : 'Release notes'}</a>
          <a href={SOURCE_URL}>{zh ? '源码 ZIP' : 'Source ZIP'}</a>
          <a href={REPORT_URL}>{zh ? '评测报告' : 'Evaluation'}</a>
          <Link href={localePath(locale, '/demo/')}>{zh ? '在线体验' : 'Try online'}</Link>
        </div>
      </section>
    </div>
  );
}
