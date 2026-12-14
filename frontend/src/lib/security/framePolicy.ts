/**
 * The app document's frame policy: a frame of the app may show only this origin (the self-hosted
 * draw.io) or a srcdoc page. An HTML artefact's sandboxed frame runs scripts and could otherwise
 * navigate itself to any address; its own meta policy does not cover navigation
 * (docs/develop/claim-verification.md, "The sandboxed viewer"). nginx sends the same header for
 * `location /` (infra/nginx/default.conf.template), the Vite dev and preview servers through
 * `appFramePolicy` in vite.config.ts.
 */
export const APP_FRAME_POLICY = "frame-src 'self'";

/** Paths with a policy of their own (draw.io's page frames data: and blob: documents). */
export const OWN_POLICY_PREFIXES = ["/drawio/"];
