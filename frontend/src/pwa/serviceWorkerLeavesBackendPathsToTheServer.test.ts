import { describe, expect, it } from "vitest";
import { BACKEND_PATHS } from "./backendPaths";

describe("the service worker's navigation fallback", () => {
    it.each(["/api/auth/me", "/api", "/mcp", "/mcp/", "/git/s/tok/p.git/info/refs", "/api/projects/1/ws/2"])(
        "leaves %s to the server",
        (path) => expect(BACKEND_PATHS.test(path)).toBe(true),
    );

    it.each(["/", "/login", "/p/1/files", "/s/tok", "/s/tok/related", "/apiary", "/gitlab", "/settings"])(
        "serves the app for %s",
        (path) => expect(BACKEND_PATHS.test(path)).toBe(false),
    );
});
