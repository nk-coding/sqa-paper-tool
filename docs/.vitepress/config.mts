import { defineConfig, type DefaultTheme } from 'vitepress'

// The docs site: English only (the app's UI stays bilingual; its docs do not).

type Page = { path: string; title: string }
type Section = { dir: string; title: string; pages: Page[] }

const SECTIONS: Section[] = [
  {
    dir: 'guide',
    title: 'User guide',
    pages: [
      { path: '', title: 'Introduction' },
      { path: 'getting-started', title: 'Getting started' },
      { path: 'sign-in', title: 'Signing in' },
      { path: 'related-work', title: 'Literature' },
      { path: 'sources', title: 'Sources' },
      { path: 'chat', title: 'Chat and reports' },
      { path: 'agent-tokens', title: 'Agent tokens and MCP' },
      { path: 'verifying-citations', title: 'Verifying citations' },
      { path: 'writing', title: 'Writing projects' },
      { path: 'writing-search', title: 'Search and replace' },
      { path: 'writing-compile', title: 'Compiling and downloads' },
      { path: 'writing-diagrams', title: 'Diagrams (HyLiMo, draw.io)' },
      { path: 'writing-references', title: 'References' },
      { path: 'writing-claims', title: 'Claims' },
      { path: 'verifying-claims', title: 'Verifying claims' },
      { path: 'writing-review', title: 'Comments, suggestions, project chat' },
      { path: 'writing-sharing', title: 'Sharing, git and history' },
      { path: 'notifications', title: 'Notifications' },
    ],
  },
  {
    dir: 'develop',
    title: 'Development',
    pages: [
      { path: '', title: 'Overview' },
      { path: 'architecture', title: 'Architecture' },
      { path: 'data-model', title: 'Data model' },
      { path: 'ingest', title: 'Ingest pipeline' },
      { path: 'llm-calls', title: 'Model calls and switches' },
      { path: 'agent-api', title: 'Agent API and exposure limits' },
      { path: 'live-editing', title: 'Live editing' },
      { path: 'track-changes', title: 'Track changes' },
      { path: 'navigation-history', title: 'Navigation history' },
      { path: 'pdf-window', title: 'The PDF in its own window' },
      { path: 'notifications', title: 'Notifications' },
      { path: 'anchors', title: 'Anchors' },
      { path: 'claim-verification', title: 'Claim verification' },
      { path: 'compile', title: 'Compile service' },
      { path: 'diagrams', title: 'Diagrams and their PDFs' },
      { path: 'hylimo', title: 'HyLiMo diagrams' },
      { path: 'drawio', title: 'draw.io diagrams' },
      { path: 'git-bridge', title: 'Git bridge' },
      { path: 'project-archive', title: 'Project export and import' },
      { path: 'writing-agents', title: 'Writing: references and agents' },
      { path: 'agent-parity', title: 'Agent parity' },
      { path: 'auth', title: 'Accounts and sign-in' },
      { path: 'deployment', title: 'Deployment' },
      { path: 'licensing', title: 'Licensing' },
      { path: 'decisions/0001-one-pod-per-compile', title: 'ADR 1: One pod per compile' },
      { path: 'decisions/0002-validation-sources-and-groups', title: 'ADR 2: Sources and validation groups' },
      { path: 'decisions/0003-untrusted-editors', title: 'ADR 3: Untrusted editors' },
      { path: 'decisions/0004-one-pod-per-hostile-job', title: 'ADR 4: One pod per hostile job' },
      { path: 'decisions/0005-review-rail-beside-the-pdf', title: 'ADR 5: The review rail beside the PDF' },
      { path: 'decisions/0006-notifications', title: 'ADR 6: Notifications' },
      { path: 'decisions/0007-mobile-shell', title: 'ADR 7: A mobile shell for phones' },
      { path: 'decisions/0008-project-export-and-import', title: 'ADR 8: Project export and import' },
      { path: 'decisions/0009-verify-document-view', title: "ADR 9: Every claim marked on Verify's PDF" },
      { path: 'decisions/0010-confidential-protects-the-pdf', title: 'ADR 10: Confidential protects the PDF and its content, nothing else' },
      { path: 'decisions/0011-review-panel-in-the-rail', title: 'ADR 11: Review in a side panel of the project rail' },
      { path: 'decisions/0012-citation-markers-resolved', title: 'ADR 12: Citation markers say which work they mean' },
      { path: 'testing', title: 'Testing' },
      { path: 'demo', title: 'Demo data' },
    ],
  },
  {
    dir: 'agents',
    title: 'Connecting agents',
    pages: [
      { path: 'connect', title: 'Connect your agent' },
      { path: 'mcp', title: 'MCP and REST' },
      { path: 'claude-code', title: 'Claude Code in a VM' },
      { path: 'pi', title: 'Pi' },
    ],
  },
]

function sidebar(): DefaultTheme.SidebarMulti {
  const out: DefaultTheme.SidebarMulti = {}
  for (const section of SECTIONS) {
    out[`/${section.dir}/`] = [
      {
        text: section.title,
        items: section.pages.map((p) => ({ text: p.title, link: `/${section.dir}/${p.path}` })),
      },
    ]
  }
  return out
}

function nav(): DefaultTheme.NavItem[] {
  return SECTIONS.map((s) => ({ text: s.title, link: `/${s.dir}/${s.pages[0].path}`, activeMatch: `^/${s.dir}/` }))
}

export default defineConfig({
  title: 'SQA Paper Tool',
  lang: 'en',
  description: 'Related-work analysis with citable papers, for people and agents.',
  cleanUrls: true,
  lastUpdated: false,
  // Planning notes are kept in the repo but are not part of the site.
  srcExclude: ['**/README.md', 'PLAN.md', 'CONTRACTS.md', 'WRITING.md', 'CONTRACTS-WRITING.md'],
  themeConfig: {
    search: { provider: 'local' },
    nav: nav(),
    sidebar: sidebar(),
    outline: { level: [2, 3] },
  },
})
