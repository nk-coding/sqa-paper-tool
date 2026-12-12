/** Fixed ports of the servers the e2e config starts (see playwright.config.ts). */
/** E2E_PORT_OFFSET shifts all of them, so two suites on one machine do not collide. */
const OFFSET = Number(process.env.E2E_PORT_OFFSET ?? 0) || 0;

export const PORTS = {
    api: 8081 + OFFSET,
    web: 5201 + OFFSET,
} as const;

export const API_URL = `http://127.0.0.1:${PORTS.api}`;
export const WEB_URL = `http://127.0.0.1:${PORTS.web}`;
