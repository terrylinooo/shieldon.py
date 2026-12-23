/**
 * The shape every locale file in this folder must have.
 *
 * root.ts (English) is the reference: a locale file is `<code>.ts`, named
 * after its folder under docs/ (docs/<code>/guide/), and ends with
 * `satisfies LocaleFile`, so a missing or misspelled key fails
 * `npm run docs:check -- <code>`.
 *
 * Write the version as "{version}" (nav, home badge); config.mts fills it in
 * from pyproject.toml, so no locale file goes stale on a release.
 *
 * Links are written without the locale prefix ("/guide/installation"):
 * config.mts adds "/<code>" for every locale but English.
 */
import type { DefaultTheme } from 'vitepress';

export interface HomeStage {
  num: string;
  label: string;
  inspection: string;
  trigger: string;
  verdict: string;
}

/** Every string of the home page (theme/ShieldonHome.vue). */
export interface HomeCopy {
  /** Your blog in this language, for the author bar. */
  blogUrl: string;
  /** "{version}" is replaced with the package version (v1.0), read from pyproject.toml. */
  badge: string;
  title: string;
  subtitle: string;
  getStarted: string;
  readDocs: string;
  copied: string;
  copy: string;
  copyInstallLabel: string;
  verdictLabel: string;
  triggerLabel: string;
  stagesLabel: string;
  stages: [HomeStage, HomeStage, HomeStage, HomeStage, HomeStage];
  capabilitiesTitle: string;
  capabilities: [Card, Card, Card, Card, Card, Card];
  setupTitle: string;
  setupTabsLabel: string;
  /** Each note is [text before the link, link text, text after it]. */
  setupAsgiNote: [string, string, string];
  setupWsgiNote: [string, string, string];
  setupEdgeNote: [string, string, string];
  defaultsTitle: string;
  defaults: [Point, Point, Point];
  previewTitle: string;
  previewTabsLabel: string;
  tabLayers: string;
  tabPipeline: string;
  layersAlt: string;
  pipelineAlt: string;
  openDiagram: string;
  layersNote: [string, string, string];
  pipelineNote: [string, string, string];
  principlesLabel: string;
  principles: [Card, Card, Card];
  faqTitle: string;
  faqs: { q: string; a: string }[];
  footerNavLabel: string;
  footerDocs: string;
  footerOperations: string;
  footerProject: string;
  footerAlso: string;
  footerDocIndex: string;
  footerInstall: string;
  footerConfig: string;
  footerMiddleware: string;
  footerEdge: string;
  footerFail2ban: string;
  footerSeveralServers: string;
  footerIssues: string;
  footerChangelog: string;
  footerAuthor: string;
  footerBlog: string;
  footerLicensePrefix: string;
  footerLicenseLink: string;
  pcdiyEyebrow: string;
  pcdiyTitle: string;
  pcdiyDesc: string;
  pcdiyLinkText: string;
  pcdiyCta: string;
}

export interface Card {
  title: string;
  desc: string;
}

export interface Point {
  strong: string;
  text: string;
}

/** The labels of VitePress's default theme, and the guide's navigation. */
export interface LocaleThemeConfig {
  /** A nav item's text "{version}" is replaced with the package version, as in the badge. */
  nav: DefaultTheme.NavItem[];
  sidebar: DefaultTheme.SidebarItem[];
  editLinkText: string;
  footer: { message: string; copyright: string };
  outlineLabel: string;
  docFooter: { prev: string; next: string };
  lastUpdatedText: string;
  darkModeSwitchLabel: string;
  lightModeSwitchTitle: string;
  darkModeSwitchTitle: string;
  sidebarMenuLabel: string;
  returnToTopLabel: string;
  langMenuLabel: string;
  skipToContentLabel: string;
  notFound: { title: string; quote: string; linkLabel: string; linkText: string };
  search: {
    buttonText: string;
    buttonAriaLabel: string;
    noResultsText: string;
    resetButtonTitle: string;
    backButtonTitle: string;
    selectText: string;
    navigateText: string;
    closeText: string;
  };
}

export interface LocaleFile {
  /** The language's own name, shown in the language menu. */
  label: string;
  /** The page's lang attribute and its hreflang. */
  lang: string;
  dir: 'ltr' | 'rtl';
  /** The home page's title and description (docs/<code>/index.md repeats them). */
  title: string;
  description: string;
  themeConfig: LocaleThemeConfig;
  home: HomeCopy;
}
