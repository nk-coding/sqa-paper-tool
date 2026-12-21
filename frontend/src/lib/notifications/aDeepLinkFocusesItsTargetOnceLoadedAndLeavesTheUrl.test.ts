// Guard (ADR 6 §4): a notification's deep link (`?thread=` …) is handled once the view's data holds the
// target, then leaves the URL; a target that never turns up is given up after a while; every row links
// to its project with the right parameter.
import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { defineComponent, ref } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";
import { GIVE_UP_MS, useDeepLink } from "./deepLink";
import { targetLink } from "./display";
import type { AppNotification } from "./types";

afterEach(() => vi.useRealTimers());

async function view(path: string, ids: ReturnType<typeof ref<string[]>>, opened: string[]) {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/p/:id/files", component: { render: () => null } }] });
    await router.push(path);
    const C = defineComponent({
        setup() {
            useDeepLink(["thread"], [ids], (_k, id) => ids.value!.includes(id) && (opened.push(id), true));
            return () => null;
        },
    });
    mount(C, { global: { plugins: [router] } });
    await flushPromises();
    return router;
}

describe("deep links of notifications", () => {
    it("open the target once it is loaded and drop the parameter", async () => {
        const ids = ref<string[]>([]);
        const opened: string[] = [];
        const router = await view("/p/p1/files?thread=t1&x=1", ids, opened);
        expect(opened).toEqual([]);
        expect(router.currentRoute.value.query.thread).toBe("t1");
        ids.value = ["t1"];
        await flushPromises();
        expect(opened).toEqual(["t1"]);
        expect(router.currentRoute.value.fullPath).toBe("/p/p1/files?x=1");
    });

    it("give up on a target that never turns up", async () => {
        vi.useFakeTimers();
        const router = await view("/p/p1/files?thread=gone", ref<string[]>([]), []);
        vi.advanceTimersByTime(GIVE_UP_MS + 1);
        await flushPromises();
        expect(router.currentRoute.value.query.thread).toBeUndefined();
    });

    it("lead each kind of target to its place", () => {
        const n = (type: AppNotification["target"]["type"]) => ({ project: { id: "p1" }, target: { type, id: "x" } }) as AppNotification;
        expect(targetLink(n("thread"))).toEqual({ name: "project-files", params: { projectId: "p1" }, query: { thread: "x" } });
        expect(targetLink(n("suggestion"))).toMatchObject({ query: { suggestion: "x" } });
        expect(targetLink(n("claim"))).toMatchObject({ query: { claim: "x" } });
        expect(targetLink(n("group"))).toEqual({ name: "project-verify", params: { projectId: "p1" }, query: { group: "x" } });
        expect(targetLink(n("project"))).toMatchObject({ name: "project", query: { projectSettings: "danger" } });
        const found = { ...n("paper"), detail: { item: "s:4", also: ["s:9", "fig:2"] } } as AppNotification;
        expect(targetLink(found)).toEqual({ name: "project-paper", params: { projectId: "p1", paperId: "x" }, query: { item: "s:4", also: "s:9,fig:2" } });
    });
});
