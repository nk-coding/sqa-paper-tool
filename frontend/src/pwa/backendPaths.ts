/**
 * Paths the backend answers (REST + SSE + websockets under /api, MCP, git smart HTTP). The service
 * worker never routes a navigation there to the cached index.html (vite.config.ts); everything
 * else, including a guest's /s/<token>, is an SPA route. Any path prefix may come first (the app
 * under /paper: /paper/api/…); no app route has a segment named api, mcp or git.
 */
export const BACKEND_PATHS = /^(?:\/[^/]+)*?\/(api|mcp|git)(\/|$)/;
