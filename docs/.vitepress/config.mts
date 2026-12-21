import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, type DefaultTheme, type LocaleConfig } from 'vitepress';
import type { LocaleFile } from './locales/types';

const SITE_URL = 'https://terrylinooo.github.io/shieldon.py/';
const BASE = process.env.VITEPRESS_BASE ?? '/shieldon.py/';
const REPO = 'https://github.com/terrylinooo/shieldon.py';

// Every locale the site is planned in: path prefix -> hreflang ('' is English, at the root).
// A locale is built once docs/.vitepress/locales/<code>.ts exists; until then it is left out.
const HREFLANG: Record<string, string> = {
  '': 'en',
  'zh-tw': 'zh-TW',
  'zh-cn': 'zh-CN',
  ja: 'ja',
  ko: 'ko',
  fr: 'fr',
  de: 'de',
  es: 'es',
  pt: 'pt-BR',
  it: 'it',
  ru: 'ru',
  tr: 'tr',
  vi: 'vi',
  id: 'id',
  ar: 'ar',
};

const here = dirname(fileURLToPath(import.meta.url));
const docsRoot = dirname(here);

// The package version, from pyproject.toml: "1.0.0" -> "v1.0". Locale files write "{version}".
const packageVersion = readFileSync(join(docsRoot, '..', 'pyproject.toml'), 'utf8').match(
  /^version\s*=\s*"(\d+)\.(\d+)[^"]*"/m,
);
if (!packageVersion) throw new Error('pyproject.toml: no version = "X.Y.Z"');
const VERSION = `v${packageVersion[1]}.${packageVersion[2]}`;
const withVersion = (text: string): string => text.replaceAll('{version}', VERSION);

// The locale files present: root.ts (English) and <code>.ts for each translation.
const localeCodes = readdirSync(join(here, 'locales'))
  .filter((name) => name.endsWith('.ts') && name !== 'types.ts')
  .map((name) => name.slice(0, -3))
  .filter((code) => code === 'root' || code in HREFLANG)
  .sort((a, b) => (a === 'root' ? -1 : b === 'root' ? 1 : Object.keys(HREFLANG).indexOf(a) - Object.keys(HREFLANG).indexOf(b)));

// esbuild bundles every file this template can name (./locales/*.ts) into the config.
const localeFiles: Record<string, LocaleFile> = {};
for (const code of localeCodes) {
  localeFiles[code] = (await import(`./locales/${code}.ts`)).default as LocaleFile;
}

// Every page the site builds, as VitePress names it after the README -> index rewrite.
const builtPages = new Set<string>();
(function collect(dir: string): void {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    if (entry.name.startsWith('.') || ['node_modules', 'public', 'scripts', 'images'].includes(entry.name)) continue;
    const path = join(dir, entry.name);
    const rel = relative(docsRoot, path).split('\\').join('/');
    const top = rel.split('/')[0];
    // A translation's folder is built only with its locale file.
    if (entry.isDirectory()) {
      if (top in HREFLANG && !(top in localeFiles)) continue;
      collect(path);
    } else if (entry.name.endsWith('.md')) {
      builtPages.add(rel.replace(/(^|\/)README\.md$/, '$1index.md'));
    }
  }
})(docsRoot);

const pageUrl = (relativePath: string): string =>
  SITE_URL + relativePath.replace(/(^|\/)index\.md$/, '$1').replace(/\.md$/, '.html');

// The same page in every locale that has it: hreflang alternates plus x-default (English).
function alternates(relativePath: string): [string, Record<string, string>][] {
  const prefix = Object.keys(HREFLANG).find((code) => code !== '' && relativePath.startsWith(`${code}/`));
  const key = prefix ? relativePath.slice(prefix.length + 1) : relativePath;
  const links: [string, Record<string, string>][] = [];
  for (const [code, hreflang] of Object.entries(HREFLANG)) {
    const page = code === '' ? key : `${code}/${key}`;
    if (builtPages.has(page)) {
      links.push(['link', { rel: 'alternate', hreflang, href: pageUrl(page) }]);
    }
  }
  if (links.length > 1 && builtPages.has(key)) {
    links.push(['link', { rel: 'alternate', hreflang: 'x-default', href: pageUrl(key) }]);
  }
  return links.length > 1 ? links : [];
}

// Locale files write links without their prefix; the site serves a translation under /<code>/.
function prefixLink(link: string, prefix: string): string {
  return prefix && link.startsWith('/') ? `/${prefix}${link}` : link;
}

function prefixNav(items: DefaultTheme.NavItem[], prefix: string): DefaultTheme.NavItem[] {
  return items.map((item) => {
    if ('items' in item) {
      return {
        ...item,
        text: withVersion(item.text ?? ''),
        items: prefixNav(item.items as DefaultTheme.NavItem[], prefix),
      } as DefaultTheme.NavItem;
    }
    return { ...item, text: withVersion(item.text), link: prefixLink(item.link, prefix) };
  });
}

function prefixSidebar(items: DefaultTheme.SidebarItem[], prefix: string): DefaultTheme.SidebarItem[] {
  return items.map((item) => ({
    ...item,
    ...(item.link ? { link: prefixLink(item.link, prefix) } : {}),
    ...(item.items ? { items: prefixSidebar(item.items, prefix) } : {}),
  }));
}

const locales: LocaleConfig<DefaultTheme.Config> = {};
const rewrites: Record<string, string> = {};
const searchLocales: Record<string, object> = {};

for (const [code, file] of Object.entries(localeFiles)) {
  const prefix = code === 'root' ? '' : code;
  const t = file.themeConfig;
  locales[code] = {
    label: file.label,
    lang: file.lang,
    dir: file.dir,
    title: 'Shieldon for Python',
    description: file.description,
    ...(prefix ? { link: `/${prefix}/` } : {}),
    themeConfig: {
      nav: prefixNav(t.nav, prefix),
      sidebar: { [`/${prefix ? `${prefix}/` : ''}guide/`]: prefixSidebar(t.sidebar, prefix) },
      editLink: { pattern: `${REPO}/edit/main/docs/:path`, text: t.editLinkText },
      footer: t.footer,
      outline: { level: [2, 3], label: t.outlineLabel },
      docFooter: t.docFooter,
      lastUpdated: { text: t.lastUpdatedText },
      darkModeSwitchLabel: t.darkModeSwitchLabel,
      lightModeSwitchTitle: t.lightModeSwitchTitle,
      darkModeSwitchTitle: t.darkModeSwitchTitle,
      sidebarMenuLabel: t.sidebarMenuLabel,
      returnToTopLabel: t.returnToTopLabel,
      langMenuLabel: t.langMenuLabel,
      skipToContentLabel: t.skipToContentLabel,
      notFound: { ...t.notFound, link: `/${prefix ? `${prefix}/` : ''}` },
      // Read by theme/ShieldonHome.vue.
      shieldonHome: { ...file.home, badge: withVersion(file.home.badge), dir: file.dir, code: prefix || 'en' },
    } as DefaultTheme.Config,
  };
  const guide = prefix ? `${prefix}/guide` : 'guide';
  rewrites[`${guide}/README.md`] = `${guide}/index.md`;
  searchLocales[code] = {
    translations: {
      button: { buttonText: t.search.buttonText, buttonAriaLabel: t.search.buttonAriaLabel },
      modal: {
        noResultsText: t.search.noResultsText,
        resetButtonTitle: t.search.resetButtonTitle,
        backButtonTitle: t.search.backButtonTitle,
        footer: { selectText: t.search.selectText, navigateText: t.search.navigateText, closeText: t.search.closeText },
      },
    },
  };
}

// The folders of translations whose locale file is not there yet stay out of the build.
const untranslated = Object.keys(HREFLANG).filter(
  (code) => code !== '' && !(code in localeFiles) && existsSync(join(docsRoot, code)),
);

const english = localeFiles.root;

export default defineConfig({
  base: BASE,
  appearance: 'dark',
  title: 'Shieldon for Python',
  description: english.description,
  cleanUrls: false,
  lastUpdated: true,
  srcExclude: ['scripts/**', 'package.json', 'package-lock.json', ...untranslated.map((code) => `${code}/**`)],
  rewrites,
  // The guide links to the repository's own files: PORTING.md, CHANGELOG.md and the README.
  ignoreDeadLinks: [/(\.\.\/)+((README|PORTING|CHANGELOG)(\.md)?)(#.*)?$/],
  markdown: {
    config(md) {
      md.core.ruler.after('inline', 'rewrite-doc-links', (state) => {
        for (const token of state.tokens) {
          if (token.type !== 'inline' || !token.children) continue;
          for (const child of token.children) {
            if (child.type !== 'link_open') continue;
            const href = child.attrGet('href');
            if (!href) continue;
            if (/^(\.\/)?README\.md(#.*)?$/.test(href)) {
              child.attrSet('href', href.replace(/^(\.\/)?README\.md/, './index.md'));
            } else if (/^(\.\.\/)+README\.md$/.test(href)) {
              child.attrSet('href', `${REPO}#readme`);
            } else if (/^(\.\.\/)+(PORTING|CHANGELOG)\.md(#.*)?$/.test(href)) {
              const m = href.match(/(PORTING|CHANGELOG)\.md(#.*)?$/);
              if (m) child.attrSet('href', `${REPO}/blob/main/${m[1]}.md${m[2] ?? ''}`);
            }
          }
        }
      });
    },
  },
  sitemap: {
    hostname: SITE_URL,
  },
  head: [
    ['link', { rel: 'icon', type: 'image/svg+xml', href: `${BASE}logo.svg` }],
    ['meta', { name: 'theme-color', content: '#0f3d33' }],
    ['meta', { property: 'og:type', content: 'website' }],
    ['meta', { property: 'og:site_name', content: 'Shieldon for Python' }],
    ['meta', { property: 'og:image', content: `${SITE_URL}og-card.png` }],
    ['meta', { property: 'og:image:width', content: '1200' }],
    ['meta', { property: 'og:image:height', content: '630' }],
    ['meta', { property: 'og:image:alt', content: `Shieldon for Python ${VERSION} — Application-Layer WAF for Python` }],
    ['meta', { name: 'twitter:card', content: 'summary_large_image' }],
    ['meta', { name: 'twitter:creator', content: '@terrylinooo' }],
    ['meta', { name: 'twitter:image', content: `${SITE_URL}og-card.png` }],
  ],
  transformHead({ pageData, title, description }) {
    const url = pageUrl(pageData.relativePath);
    return [
      ['link', { rel: 'canonical', href: url }],
      ...alternates(pageData.relativePath),
      ['meta', { property: 'og:url', content: url }],
      ['meta', { property: 'og:title', content: title }],
      ['meta', { property: 'og:description', content: description }],
      ['meta', { name: 'twitter:title', content: title }],
      ['meta', { name: 'twitter:description', content: description }],
    ];
  },
  locales,
  themeConfig: {
    logo: '/logo.svg',
    siteTitle: false,
    search: {
      provider: 'local',
      options: { locales: searchLocales },
    },
    socialLinks: [
      { icon: 'github', link: REPO },
      { icon: 'x', link: 'https://x.com/terrylinooo' },
    ],
  },
});
