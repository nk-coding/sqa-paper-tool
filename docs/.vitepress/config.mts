import { defineConfig, type DefaultTheme } from 'vitepress'

// One page tree, two languages: English at the root, German under /de/.
// Both sidebars come from the same list, so a page cannot exist in one language's
// navigation and be missing from the other's.

type Page = { path: string; en: string; de: string }
type Section = { dir: string; en: string; de: string; pages: Page[] }

const SECTIONS: Section[] = [
  {
    dir: 'guide',
    en: 'User guide',
    de: 'Benutzerhandbuch',
    pages: [
      { path: '', en: 'Introduction', de: 'Einführung' },
      { path: 'getting-started', en: 'Getting started', de: 'Erste Schritte' },
      { path: 'sign-in', en: 'Signing in', de: 'Anmelden' },
      { path: 'related-work', en: 'Literature', de: 'Literatur' },
      { path: 'chat', en: 'Chat and reports', de: 'Chat und Berichte' },
      { path: 'agent-tokens', en: 'Agent tokens and MCP', de: 'Agent-Tokens und MCP' },
      { path: 'verifying-citations', en: 'Verifying citations', de: 'Belege prüfen' },
      { path: 'writing', en: 'Writing projects', de: 'Schreibprojekte' },
      { path: 'writing-search', en: 'Search and replace', de: 'Suchen und Ersetzen' },
      { path: 'writing-compile', en: 'Compiling and downloads', de: 'Kompilieren und Downloads' },
      { path: 'writing-references', en: 'References', de: 'Literaturverzeichnis' },
      { path: 'writing-claims', en: 'Claims', de: 'Aussagen' },
      { path: 'verifying-claims', en: 'Verifying claims', de: 'Aussagen prüfen' },
      { path: 'writing-review', en: 'Comments, suggestions, project chat', de: 'Kommentare, Vorschläge, Projekt-Chat' },
      { path: 'writing-sharing', en: 'Sharing, git and history', de: 'Teilen, Git und Verlauf' },
    ],
  },
  {
    dir: 'develop',
    en: 'Development',
    de: 'Entwicklung',
    pages: [
      { path: '', en: 'Overview', de: 'Überblick' },
      { path: 'architecture', en: 'Architecture', de: 'Architektur' },
      { path: 'data-model', en: 'Data model', de: 'Datenmodell' },
      { path: 'ingest', en: 'Ingest pipeline', de: 'Ingest-Pipeline' },
      { path: 'agent-api', en: 'Agent API and exposure limits', de: 'Agent-API und Freigabegrenzen' },
      { path: 'live-editing', en: 'Live editing', de: 'Gemeinsames Bearbeiten' },
      { path: 'navigation-history', en: 'Navigation history', de: 'Navigationsverlauf' },
      { path: 'anchors', en: 'Anchors', de: 'Anker' },
      { path: 'claim-verification', en: 'Claim verification', de: 'Prüfung von Aussagen' },
      { path: 'compile', en: 'Compile service', de: 'Kompilierdienst' },
      { path: 'git-bridge', en: 'Git bridge', de: 'Git-Anbindung' },
      { path: 'writing-agents', en: 'Writing: references and agents', de: 'Schreiben: Literatur und Agenten' },
      { path: 'agent-parity', en: 'Agent parity', de: 'Agenten-Parität' },
      { path: 'auth', en: 'Accounts and sign-in', de: 'Konten und Anmeldung' },
      { path: 'deployment', en: 'Deployment', de: 'Bereitstellung' },
      { path: 'licensing', en: 'Licensing', de: 'Lizenzen' },
      { path: 'decisions/0001-one-pod-per-compile', en: 'ADR 1: One pod per compile', de: 'ADR 1: Ein Pod pro Kompilierlauf' },
      { path: 'testing', en: 'Testing', de: 'Tests' },
    ],
  },
  {
    dir: 'agents',
    en: 'Connecting agents',
    de: 'Agenten anbinden',
    pages: [
      { path: 'connect', en: 'Connect your agent', de: 'Agenten verbinden' },
      { path: 'mcp', en: 'MCP and REST', de: 'MCP und REST' },
      { path: 'claude-code', en: 'Claude Code in a VM', de: 'Claude Code in einer VM' },
      { path: 'pi', en: 'Pi', de: 'Pi' },
    ],
  },
]

function sidebar(lang: 'en' | 'de'): DefaultTheme.SidebarMulti {
  const prefix = lang === 'en' ? '/' : '/de/'
  const out: DefaultTheme.SidebarMulti = {}
  for (const section of SECTIONS) {
    out[`${prefix}${section.dir}/`] = [
      {
        text: section[lang],
        items: section.pages.map((p) => ({ text: p[lang], link: `${prefix}${section.dir}/${p.path}` })),
      },
    ]
  }
  return out
}

function nav(lang: 'en' | 'de'): DefaultTheme.NavItem[] {
  const prefix = lang === 'en' ? '/' : '/de/'
  return SECTIONS.map((s) => ({ text: s[lang], link: `${prefix}${s.dir}/${s.pages[0].path}`, activeMatch: `^${prefix}${s.dir}/` }))
}

export default defineConfig({
  title: 'SQA Paper Tool',
  cleanUrls: true,
  lastUpdated: false,
  // Planning notes are kept in the repo but are not part of the site.
  srcExclude: ['**/README.md', 'PLAN.md', 'CONTRACTS.md', 'WRITING.md', 'CONTRACTS-WRITING.md'],
  themeConfig: {
    search: { provider: 'local' },
  },
  locales: {
    root: {
      label: 'English',
      lang: 'en',
      description: 'Related-work analysis with citable papers, for people and agents.',
      themeConfig: { nav: nav('en'), sidebar: sidebar('en'), outline: { level: [2, 3] } },
    },
    de: {
      label: 'Deutsch',
      lang: 'de',
      link: '/de/',
      description: 'Related-Work-Analyse mit belegbaren Papern, für Menschen und Agenten.',
      themeConfig: {
        nav: nav('de'),
        sidebar: sidebar('de'),
        outline: { level: [2, 3], label: 'Auf dieser Seite' },
        docFooter: { prev: 'Vorherige Seite', next: 'Nächste Seite' },
        darkModeSwitchLabel: 'Darstellung',
        sidebarMenuLabel: 'Menü',
        returnToTopLabel: 'Nach oben',
        langMenuLabel: 'Sprache wechseln',
      },
    },
  },
})
