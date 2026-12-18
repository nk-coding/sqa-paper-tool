// Guard (ADR 6 §5): global settings → Notifications shows one block per channel with its status (a
// channel the server has not switched on says so), saves the cadence with the browser's time zone and
// the UI language, confirms a mail address from its link (`?confirm=`, which then leaves the URL) and a
// Rocket.Chat username by the code the bot sent.
import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { createMemoryHistory, createRouter } from "vue-router";
import { messages } from "@/i18n";
import type { NotifyChannel } from "@/lib/notifications/types";

const base = { own_address: false, cadence: "soon", daily_hour: 8, timezone: "Europe/Berlin", language: "en", paused: false, pause_reason: null } as const;
const mail: NotifyChannel = { ...base, channel: "mail", available: true, address: "ada@private.net", own_address: true, suggested_address: "ada@uni.de", verified: false, waiting: true };
const rc: NotifyChannel = { ...base, channel: "rocketchat", available: true, address: "ada", suggested_address: "ada", verified: false, waiting: true };
const calls: { path: string; method?: string; body?: Record<string, unknown> }[] = [];
vi.mock("@/lib/api", async (orig) => ({
    ...(await orig<typeof import("@/lib/api")>()),
    request: vi.fn(async (path: string, opts: { method?: string; body?: Record<string, unknown> } = {}) => {
        calls.push({ path, method: opts.method, body: opts.body });
        if (path === "/me/notify-channels") return { channels: [mail, rc] };
        if (path.endsWith("/mail/confirm")) return { ...mail, verified: true, waiting: false };
        if (path.endsWith("/rocketchat/verify")) return { ...rc, verified: true, waiting: false };
        if (path === "/me/notify-channels/mail") return { ...mail, ...opts.body };
        return {};
    }),
}));

let wrapper: VueWrapper | null = null;
afterEach(() => {
    wrapper?.unmount();
    wrapper = null;
    calls.length = 0;
});

async function section(url: string) {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/", component: { render: () => null } }] });
    await router.push(url);
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    const Settings = (await import("./NotifyChannelsSettings.vue")).default;
    wrapper = mount(Settings, { global: { plugins: [i18n, router] }, attachTo: document.body });
    await flushPromises();
    return { w: wrapper, router };
}

describe("the account's notification channels", () => {
    it("confirms a mail address from its link and drops the token from the URL", async () => {
        const { w, router } = await section("/?settings=notifications&confirm=tok123");
        expect(calls.find((c) => c.path.endsWith("/mail/confirm"))?.body).toEqual({ secret: "tok123" });
        expect(router.currentRoute.value.query).toEqual({ settings: "notifications" });
        expect(w.get("[data-testid=channels-message]").text()).toBe("Your mail address is confirmed.");
        expect(w.get("[data-channel=mail] [data-testid=channel-status]").attributes("data-status")).toBe("verified");
    });

    it("saves the cadence with the time zone and language, and verifies Rocket.Chat by its code", async () => {
        const { w } = await section("/?settings=notifications");
        const hourly = w.findAll("[data-channel=mail] [role=radio]").find((b) => b.text() === "Hourly")!;
        await hourly.trigger("click");
        await flushPromises();
        const put = calls.find((c) => c.method === "PUT")!;
        expect(put.path).toBe("/me/notify-channels/mail");
        expect(put.body).toMatchObject({ cadence: "hourly", language: "en" });
        expect(typeof put.body?.timezone).toBe("string");

        const code = w.get<HTMLInputElement>("[data-channel=rocketchat] input[autocomplete=one-time-code]");
        await code.setValue("123456");
        code.element.form!.requestSubmit();
        await flushPromises();
        expect(calls.find((c) => c.path.endsWith("/rocketchat/verify"))?.body).toEqual({ secret: "123456" });
        expect(w.get("[data-channel=rocketchat] [data-testid=channel-status]").attributes("data-status")).toBe("verified");
    });

    it("says when the server has not switched a channel on", async () => {
        rc.available = false;
        const { w } = await section("/?settings=notifications");
        expect(w.get("[data-channel=rocketchat] [data-testid=channel-status]").text()).toBe("not enabled on this server");
        rc.available = true;
    });
});
