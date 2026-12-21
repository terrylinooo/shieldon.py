// Renders public/og-card.png from scripts/og-card.html, with the version pill
// read from pyproject.toml ("1.0.0" -> "v1.0"). Needs Chromium on the PATH
// (or CHROMIUM=/path/to/chrome).
//
//   node scripts/og-card.mjs

import { execFileSync } from 'node:child_process';
import { readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const SCRIPTS = dirname(fileURLToPath(import.meta.url));
const DOCS = dirname(SCRIPTS);
const match = readFileSync(join(DOCS, '..', 'pyproject.toml'), 'utf8').match(/^version\s*=\s*"(\d+)\.(\d+)[^"]*"/m);
if (!match) throw new Error('pyproject.toml: no version = "X.Y.Z"');
const version = `v${match[1]}.${match[2]}`;

// Next to the template, so its relative image path (../images/logo.svg) still resolves.
const page = join(SCRIPTS, '.og-card.rendered.html');
writeFileSync(page, readFileSync(join(SCRIPTS, 'og-card.html'), 'utf8').replaceAll('{version}', version));
try {
  execFileSync(
    process.env.CHROMIUM ?? 'chromium',
    [
      '--headless',
      '--hide-scrollbars',
      '--window-size=1200,630',
      `--screenshot=${join(DOCS, 'public', 'og-card.png')}`,
      `file://${page}`,
    ],
    { stdio: 'inherit' },
  );
} finally {
  rmSync(page, { force: true });
}
console.log(`public/og-card.png rendered (${version})`);
