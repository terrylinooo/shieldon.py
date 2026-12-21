// Gives a translation's headings the English page's anchors, so a link such as
// configuration.md#run-time-settings works in every language.
//
//   node scripts/anchor-headings.mjs zh-tw            every page of one translation
//   node scripts/anchor-headings.mjs zh-tw/guide/storage.md
//
// Headings are paired with English by position; a heading that already ends with
// {#id} is left alone. The pages must have the same headings as English (docs:check).

import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { basename, dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import MarkdownIt from 'markdown-it';

const DOCS = dirname(dirname(fileURLToPath(import.meta.url)));
const md = new MarkdownIt({ html: true });

// VitePress's slugify, as in check-locale.mjs.
const rControl = /[\u0000-\u001f]/g;
const rSpecial = /[\s~`!@#$%^&*()\-_+=[\]{}|\;:"'“”‘’<>,.?/]+/g;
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

function headings(source) {
  const tokens = md.parse(source, {});
  const seen = {};
  const found = [];
  for (let i = 0; i < tokens.length; i++) {
    if (tokens[i].type !== 'heading_open') continue;
    const inline = tokens[i + 1];
    const custom = inline.content.match(/\{#([^}\s]+)\}\s*$/);
    let slug;
    if (custom) {
      slug = custom[1];
    } else {
      slug = slugify(
        (inline.children ?? [])
          .filter((child) => child.type === 'text' || child.type === 'code_inline')
          .map((child) => child.content)
          .join(''),
      );
      if (seen[slug] !== undefined) slug = `${slug}-${++seen[slug]}`;
      else seen[slug] = 0;
    }
    found.push({ tag: tokens[i].tag, line: tokens[i].map[0], custom: Boolean(custom), slug });
  }
  return found;
}

function anchor(path) {
  const code = relative(DOCS, path).split('/')[0];
  const english = join(DOCS, relative(join(DOCS, code), path));
  if (!existsSync(english)) return console.log(`${relative(DOCS, path)}: no English page`);
  const a = headings(readFileSync(english, 'utf8'));
  const source = readFileSync(path, 'utf8');
  const b = headings(source);
  if (a.length !== b.length || a.some((h, i) => h.tag !== b[i].tag)) {
    return console.log(`${relative(DOCS, path)}: headings differ from English; fix them first`);
  }
  const lines = source.split('\n');
  let changed = 0;
  b.forEach((h, i) => {
    if (h.custom || h.tag === 'h1') return;
    lines[h.line] = `${lines[h.line].replace(/\s+$/, '')} {#${a[i].slug}}`;
    changed++;
  });
  if (changed) writeFileSync(path, lines.join('\n'));
  console.log(`${relative(DOCS, path)}: ${changed} heading(s) anchored`);
}

for (const arg of process.argv.slice(2)) {
  const path = join(DOCS, arg);
  if (statSync(path).isDirectory()) {
    const guide = join(path, 'guide');
    for (const name of readdirSync(guide).filter((n) => n.endsWith('.md')).sort()) anchor(join(guide, name));
  } else {
    anchor(path);
  }
}
