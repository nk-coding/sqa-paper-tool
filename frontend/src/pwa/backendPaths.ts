/**
 * Paths the backend answers (REST + SSE + websockets under /api, MCP, git smart HTTP). The service
 * worker never routes a navigation there to the cached index.html (vite.config.ts); everything
 * else, including a guest's /s/<token>, is an SPA route. Any path prefix may come first (the app
 * under /paper: /paper/api/…); no app route has a segment named api, mcp or git.
 */
export const BACKEND_PATHS = /^(?:\/[^/]+)*?\/(api|mcp|git)(\/|$)/;

/**
 * The self-hosted draw.io web app (`drawio/`, docs/develop/drawio.md): its own static pages, never
 * the SPA's index.html, and not precached either (about 70 MB, loaded only when a `.drawio` opens).
 */
export const DRAWIO_PATHS = /^(?:\/[^/]+)*?\/drawio(\/|$)/;
