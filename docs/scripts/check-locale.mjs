// Checks a translation of the docs against English.
//
//   npm run docs:check -- root     English: links, anchors and markdown
//   npm run docs:check -- zh-tw    one translation
//   npm run docs:check -- --all    English and every translation; a missing one fails
//
// For a translation it checks that:
// - docs/<code>/guide/ holds the same pages as docs/guide/, and docs/<code>/index.md exists;
// - readmes/README.<code>.md exists;
// - every page (and the README) has as many headings of each level as English,
//   and the same code blocks, character for character;
// - every relative link resolves, inside the same locale, and every #anchor exists;
// - no "**" is left over in the rendered text (bold that did not render);
// - docs/.vitepress/locales/<code>.ts satisfies the LocaleFile type (tsc).
// A translation not started yet is reported as "not translated yet"; it fails only with --all.

import { execFileSync } from 'node:child_process';
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import MarkdownIt from 'markdown-it';

const DOCS = dirname(dirname(fileURLToPath(import.meta.url)));
const REPO = dirname(DOCS);
const LOCALES = ['zh-tw', 'zh-cn', 'ja', 'ko', 'fr', 'de', 'es', 'pt', 'it', 'ru', 'tr', 'vi', 'id', 'ar'];
const md = new MarkdownIt({ html: true });

// VitePress's own slugify (vitepress/dist/node), so anchors are checked as the site builds them.
const rControl = /[\u0000-\u001f]/g;
const rSpecial = /[\s~`!@#$%^&*()\-_+=[\]{}|\\;:"'“”‘’<>,.?/]+/g;
const rCombining = /[̀-ͯ]/g;
const slugify = (str) =>
  str
    .normalize('NFKD')
    .replace(rCombining, '')
    .replace(rControl, '')
    .replace(rSpecial, '-')
    .replace(/-{2,}/g, '-')
    .replace(/^-+|-+$/g, '')
    .replace(/^(\d)/, '_$1')
    .toLowerCase();

const read = (path) => readFileSync(path, 'utf8');
const rel = (path) => relative(REPO, path);
const guidePages = (dir) => (existsSync(dir) ? readdirSync(dir).filter((name) => name.endsWith('.md')).sort() : []);

/** Headings per level, code blocks and anchors of a markdown file, as markdown-it parses it. */
function parse(path) {
  const tokens = md.parse(read(path), {});
  const headings = {};
  const fences = [];
  const anchors = new Set();
  const seen = {};
  for (let i = 0; i < tokens.length; i++) {
    const token = tokens[i];
    if (token.type === 'heading_open') {
      headings[token.tag] = (headings[token.tag] ?? 0) + 1;
      const inline = tokens[i + 1];
      const custom = inline.content.match(/\{#([^}\s]+)\}\s*$/);
      let slug;
      if (custom) {
        slug = custom[1];
      } else {
        const text = (inline.children ?? [])
          .filter((child) => child.type === 'text' || child.type === 'code_inline')
          .map((child) => child.content)
          .join('');
        slug = slugify(text);
        if (seen[slug] !== undefined) {
          seen[slug] += 1;
          slug = `${slug}-${seen[slug]}`;
        } else {
          seen[slug] = 0;
        }
      }
      anchors.add(slug);
    } else if (token.type === 'fence') {
      fences.push(`${token.info.trim()}\n${token.content}`);
    }
  }
  return { headings, fences, anchors, tokens };
}

const anchorCache = new Map();
function anchorsOf(path) {
  if (!anchorCache.has(path)) anchorCache.set(path, parse(path).anchors);
  return anchorCache.get(path);
}

/** Every link target in the rendered page: markdown links, images and HTML attributes. */
function links(tokens) {
  const found = [];
  const walk = (list) => {
    for (const token of list) {
      if (token.type === 'link_open') found.push(token.attrGet('href'));
      if (token.type === 'image') found.push(token.attrGet('src'));
      if (token.type === 'html_block' || token.type === 'html_inline') {
        for (const m of token.content.matchAll(/\b(?:href|src)="([^"]+)"/g)) found.push(m[1]);
      }
      if (token.children) walk(token.children);
    }
  };
  walk(tokens);
  return found.filter(Boolean);
}

/**
 * Checks a file's links. `root` is the folder links must stay in (the locale's folder),
 * apart from the repository's own files (PORTING.md, CHANGELOG.md, README.md, LICENSE).
 */
function checkLinks(path, tokens, root, problems) {
  for (const href of links(tokens)) {
    if (/^[a-z][a-z0-9+.-]*:/i.test(href) || href.startsWith('//')) continue;
    const [target, anchor] = href.split('#');
    if (href.startsWith('/')) {
      problems.push(`${rel(path)}: absolute link ${href}; link relatively`);
      continue;
    }
    const file = target === '' ? path : resolve(dirname(path), decodeURIComponent(target));
    if (!existsSync(file)) {
      problems.push(`${rel(path)}: ${href} does not exist`);
      continue;
    }
    const repoFile = dirname(file) === REPO;
    if (!repoFile && !file.startsWith(root + '/') && !file.startsWith(join(DOCS, 'images') + '/')) {
      if (file.endsWith('.md')) problems.push(`${rel(path)}: ${href} leaves the locale (${rel(file)})`);
    }
    if (anchor && file.endsWith('.md') && !repoFile && statSync(file).isFile() && !anchorsOf(file).has(anchor)) {
      problems.push(`${rel(path)}: ${href}: no heading #${anchor} in ${rel(file)}`);
    }
  }
}

/** Bold or italics markdown-it left as text, such as "**word **" or "**「word」**" next to CJK. */
function checkRendered(path, problems) {
  const html = md.render(read(path));
  const text = html.replace(/<pre[\s\S]*?<\/pre>/g, '').replace(/<code>[\s\S]*?<\/code>/g, '');
  const lines = text.split('\n').filter((line) => line.includes('**'));
  for (const line of lines) {
    problems.push(`${rel(path)}: "**" left in the rendered text: ${line.replace(/<[^>]+>/g, '').trim().slice(0, 120)}`);
  }
}

function compare(english, translated, problems) {
  const a = parse(english);
  const b = parse(translated);
  for (const level of new Set([...Object.keys(a.headings), ...Object.keys(b.headings)])) {
    if ((a.headings[level] ?? 0) !== (b.headings[level] ?? 0)) {
      problems.push(
        `${rel(translated)}: ${b.headings[level] ?? 0} <${level}> headings, English has ${a.headings[level] ?? 0}`,
      );
    }
  }
  if (a.fences.length !== b.fences.length) {
    problems.push(`${rel(translated)}: ${b.fences.length} code blocks, English has ${a.fences.length}`);
  } else {
    a.fences.forEach((fence, i) => {
      if (fence !== b.fences[i]) problems.push(`${rel(translated)}: code block ${i + 1} differs from English`);
    });
  }
  return b.tokens;
}

function typeCheck(code, problems) {
  const file = join(DOCS, '.vitepress', 'locales', `${code}.ts`);
  const tsc = join(DOCS, 'node_modules', '.bin', 'tsc');
  try {
    execFileSync(
      tsc,
      [
        '--noEmit',
        '--strict',
        '--skipLibCheck',
        '--target',
        'ES2022',
        '--module',
        'ESNext',
        '--moduleResolution',
        'Bundler',
        file,
      ],
      { cwd: DOCS, encoding: 'utf8', stdio: 'pipe' },
    );
  } catch (error) {
    problems.push(`${rel(file)} does not satisfy LocaleFile:\n${(error.stdout || error.message).trim()}`);
  }
  if (!read(file).includes('satisfies LocaleFile')) {
    problems.push(`${rel(file)}: end the object with "satisfies LocaleFile"`);
  }
}

function checkRoot() {
  const problems = [];
  const guide = join(DOCS, 'guide');
  for (const name of guidePages(guide)) {
    const path = join(guide, name);
    checkLinks(path, parse(path).tokens, DOCS, problems);
    checkRendered(path, problems);
  }
  const home = join(DOCS, 'index.md');
  if (!read(home).includes('<ShieldonHome />')) problems.push(`${rel(home)}: <ShieldonHome /> is missing`);
  checkRendered(join(REPO, 'README.md'), problems);
  typeCheck('root', problems);
  return problems;
}

function checkLocale(code) {
  const problems = [];
  const root = join(DOCS, code);
  const localeFile = join(DOCS, '.vitepress', 'locales', `${code}.ts`);
  const readme = join(REPO, 'readmes', `README.${code}.md`);
  if (!existsSync(root) && !existsSync(localeFile) && !existsSync(readme)) return null;

  const english = guidePages(join(DOCS, 'guide'));
  const translated = guidePages(join(root, 'guide'));
  for (const name of english.filter((name) => !translated.includes(name))) {
    problems.push(`docs/${code}/guide/${name} is missing`);
  }
  for (const name of translated.filter((name) => !english.includes(name))) {
    problems.push(`docs/${code}/guide/${name} has no English page`);
  }
  for (const name of translated.filter((name) => english.includes(name))) {
    const path = join(root, 'guide', name);
    const tokens = compare(join(DOCS, 'guide', name), path, problems);
    checkLinks(path, tokens, root, problems);
    checkRendered(path, problems);
  }

  const home = join(root, 'index.md');
  if (!existsSync(home)) problems.push(`docs/${code}/index.md is missing`);
  else if (!read(home).includes('<ShieldonHome />')) problems.push(`docs/${code}/index.md: <ShieldonHome /> is missing`);

  if (!existsSync(readme)) {
    problems.push(`readmes/README.${code}.md is missing`);
  } else {
    compare(join(REPO, 'README.md'), readme, problems);
    checkRendered(readme, problems);
  }

  if (!existsSync(localeFile)) problems.push(`docs/.vitepress/locales/${code}.ts is missing`);
  else typeCheck(code, problems);
  return problems;
}

const args = process.argv.slice(2);
const all = args.includes('--all');
const codes = all ? ['root', ...LOCALES] : args.filter((arg) => !arg.startsWith('-'));
if (codes.length === 0) {
  console.error('Usage: npm run docs:check -- <root|code>... | --all');
  process.exit(2);
}

let failed = false;
for (const code of codes) {
  if (code !== 'root' && !LOCALES.includes(code)) {
    console.error(`${code}: not a locale (${LOCALES.join(', ')})`);
    failed = true;
    continue;
  }
  const problems = code === 'root' ? checkRoot() : checkLocale(code);
  if (problems === null) {
    console.log(`${code}: not translated yet`);
    if (all) failed = true;
  } else if (problems.length > 0) {
    console.log(`${code}: ${problems.length} problem(s)`);
    for (const problem of problems) console.log(`  - ${problem}`);
    failed = true;
  } else {
    console.log(`${code}: ok`);
  }
}
process.exit(failed ? 1 : 0);
