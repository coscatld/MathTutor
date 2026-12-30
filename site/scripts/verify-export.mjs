import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { CURRENT_ASSETS, RELEASE_TAG, RELEASE_URL, SOURCE_URL, REPORT_URL } from '../lib/releases.ts';

const outDir = join(process.cwd(), 'out');
const errors = [];

function fail(message) {
  errors.push(message);
}

function walk(dir, acc = []) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    const st = statSync(path);
    if (st.isDirectory()) walk(path, acc);
    else acc.push(path);
  }
  return acc;
}

if (!existsSync(outDir)) fail('out/ does not exist');
if (!existsSync(join(outDir, '.nojekyll'))) fail('missing out/.nojekyll');
if (!existsSync(join(outDir, 'index.html'))) fail('missing out/index.html');
if (!existsSync(join(outDir, '404.html'))) fail('missing out/404.html');

const required = [
  'zh/index.html',
  'en/index.html',
  'zh/features/index.html',
  'en/features/index.html',
  'zh/demo/index.html',
  'en/demo/index.html',
  'zh/download/index.html',
  'en/download/index.html',
  'zh/architecture/index.html',
  'en/architecture/index.html',
  'zh/roadmap/index.html',
  'en/roadmap/index.html',
  'zh/docs/index.html',
  'en/docs/index.html',
  'zh/docs/user/introduction/index.html',
  'en/docs/user/introduction/index.html',
  'zh/docs/user/knowledge-exploration/index.html',
  'en/docs/user/knowledge-exploration/index.html',
  'zh/docs/developer/architecture/index.html',
  'en/docs/developer/architecture/index.html',
  'zh/docs/developer/testing-evaluation/index.html',
  'en/docs/developer/testing-evaluation/index.html',
  'sitemap.xml',
  'robots.txt',
  'favicon.svg',
  'apple-touch-icon.png',
  'og.png',
  'screenshots/teaching-desktop.png',
];

for (const rel of required) {
  if (!existsSync(join(outDir, rel))) fail(`missing ${rel}`);
}

for (const locale of ['zh', 'en']) {
  const home = readFileSync(join(outDir, locale, 'index.html'), 'utf8');
  const { dialogue } = JSON.parse(readFileSync('../docs/eval/phase3/metrics.json', 'utf8'));
  for (const metric of ['good','good_triple','gap','sufficient','bare','uncertain','other','solution']) {
    const row = dialogue[metric];
    for (const arm of ['B', 'P']) {
      const rate = (100 * row[arm] / row.n).toFixed(2) + '%';
      if (!home.includes(rate)) fail(`${locale} missing ${metric} ${rate}`);
    }
  }
  for (const fragment of [RELEASE_URL, REPORT_URL, 'id="benchmark"', 'class="wave-canvas"', 'id="step-feedback"']) {
    if (!home.includes(fragment)) fail(`${locale} missing ${fragment}`);
  }
  const demo = join(outDir, locale, 'demo/index.html');
  if (existsSync(demo)) {
    const source = readFileSync(demo, 'utf8');
    for (const topic of ['calculus', 'solid', 'equation']) {
      if (!source.includes(`href="#${topic}"`)) fail(`${locale} demo missing ${topic}`);
    }
  }
  const page = join(outDir, locale, 'download/index.html');
  if (!existsSync(page)) continue;
  const html = readFileSync(page, 'utf8');
  if (!html.includes(SOURCE_URL) || !html.includes(RELEASE_URL) || !html.includes(RELEASE_TAG))
    fail(`${locale} download page must link to the current release and source`);
  for (const asset of CURRENT_ASSETS) {
    if (!asset.url.endsWith('/' + RELEASE_TAG + '/' + asset.filename) || asset.sizeBytes <= 0)
      fail("Invalid installer metadata for " + asset.filename);
    const size = `${(asset.sizeBytes / 1_000_000).toFixed(1)} MB`;
    const label = html.split(`href="${asset.url}"`)[1]?.split('</a>')[0].replace(/^[^>]*>/, '');
    if (!/^[0-9a-f]{64}$/.test(asset.sha256) || !html.includes(asset.sha256))
      fail(`${locale} SHA-256 missing for ${asset.filename}`);
    if (!html.includes(asset.sizeBytes.toLocaleString('en-US'))) fail(`${locale} byte count missing for ${asset.filename}`);
    if (!label?.includes(size)) fail(`${locale} download link or size missing for ${asset.filename}`);
  }
}

const htmlFiles = existsSync(outDir)
  ? walk(outDir).filter((p) => p.endsWith('.html') || p.endsWith('.xml') || p.endsWith('.txt'))
  : [];

for (const file of htmlFiles) {
  const text = readFileSync(file, 'utf8');
  if (text.includes('http://localhost') || text.includes('https://localhost')) {
    fail(`localhost URL in ${file.slice(outDir.length + 1)}`);
  }
}

for (const dir of ['.', '../web', '../desktop']) {
  for (const name of ['package.json', 'package-lock.json']) {
    const manifest = JSON.parse(readFileSync(join(dir, name), 'utf8'));
    if ('v' + manifest.version !== RELEASE_TAG || (manifest.packages && manifest.packages[''].version !== manifest.version))
      fail(`${dir}/${name} differs from ${RELEASE_TAG}`);
  }
}

const sample = existsSync(join(outDir, 'zh/index.html'))
  ? readFileSync(join(outDir, 'zh/index.html'), 'utf8')
  : '';
if (sample && !sample.includes('/MathTutor/')) {
  fail('zh/index.html does not reference /MathTutor/ assets or links');
}
if (sample.includes('href="/_next/') || sample.includes('src="/_next/')) {
  fail('zh/index.html has root-relative _next URLs without /MathTutor');
}
if (sample.includes('src="/screenshots/') || sample.includes("src='/screenshots/")) {
  fail('zh/index.html screenshot src is missing the /MathTutor basePath');
}
if (!sample.includes('src="/MathTutor/screenshots/')) {
  fail('zh/index.html does not reference /MathTutor/screenshots/');
}

if (existsSync(join(outDir, 'sitemap.xml'))) {
  const sitemap = readFileSync(join(outDir, 'sitemap.xml'), 'utf8');
  if (!sitemap.includes('https://coscatld.github.io/MathTutor/')) {
    fail('sitemap.xml missing GitHub Pages origin');
  }
  if (sitemap.includes('localhost')) fail('sitemap.xml contains localhost');
}

if (existsSync(join(outDir, 'robots.txt'))) {
  const robots = readFileSync(join(outDir, 'robots.txt'), 'utf8');
  if (!robots.includes('https://coscatld.github.io/MathTutor/sitemap.xml')) {
    fail('robots.txt sitemap URL is not the GitHub Pages URL');
  }
}

if (errors.length) {
  console.error('verify-export failed:');
  for (const error of errors) console.error(' -', error);
  process.exit(1);
}

console.log(`verify-export ok (${htmlFiles.length} text files scanned)`);
