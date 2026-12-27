import type { Metadata } from 'next';
import Link from 'next/link';
import { Apple, Monitor } from 'lucide-react';
import { CURRENT_ASSETS, RELEASE_TAG, RELEASE_URL } from '@/lib/releases';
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
      <a className="text-sm font-medium text-[var(--mt-blue)] hover:underline" href={RELEASE_URL}>
        {locale === 'zh' ? '桌面版' : 'Desktop release'} · {RELEASE_TAG}
      </a>
      <h1 className="mt-2 text-4xl font-semibold tracking-tight">{copy.title}</h1>
      <p className="mt-4 max-w-3xl text-lg leading-8 text-[var(--mt-muted)]">{copy.intro}</p>

      <div className="mt-10 grid gap-5 md:grid-cols-2">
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
        {locale === 'zh' ? '当前安装包不含开发版的高中交互工作台。' : 'The high school workspace is in development and is not included in this release. '}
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
              <a href={RELEASE_URL} className="underline">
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
