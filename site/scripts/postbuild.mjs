import { writeFileSync, copyFileSync, existsSync, readdirSync } from 'node:fs';
import { join, sep } from 'node:path';

const outDir = join(process.cwd(), 'out');
if (!existsSync(outDir)) {
  console.error('postbuild: missing out/');
  process.exit(1);
}

writeFileSync(join(outDir, '.nojekyll'), '');

// Next's Windows export can leave backslashes in segment names, creating
// directories. The browser requests the same dot-separated names as on Linux.
for (const name of readdirSync(outDir, { recursive: true })) {
  const parts = name.split(sep);
  const index = parts.findIndex(part => part.startsWith('__next.'));
  if (index < 0 || index === parts.length - 1 || !name.endsWith('.txt')) continue;
  const target = join(outDir, ...parts.slice(0, index), parts.slice(index).join('.'));
  if (!existsSync(target)) copyFileSync(join(outDir, name), target);
}

const notFound = join(outDir, '404.html');
if (existsSync(notFound)) {
  // GitHub Pages serves /404.html for unknown paths on project sites.
  copyFileSync(notFound, join(outDir, '404.html'));
}

const cnameSkip = join(outDir, 'CNAME');
if (existsSync(cnameSkip)) {
  // Project site uses coscatld.github.io/MathTutor, not a custom domain.
}

console.log('postbuild: wrote out/.nojekyll');
