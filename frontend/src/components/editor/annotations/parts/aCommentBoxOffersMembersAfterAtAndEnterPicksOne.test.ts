// Guard (ADR 6 §2): typing `@` in a comment box lists the project's members; Enter puts the highlighted
// one in (and does not send), Escape closes the list, and without a list Enter reaches the owner (send).
import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { defineComponent, h, ref } from "vue";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import { EDITOR_CTX } from "@/components/editor/context";

vi.mock("@/lib/api", async (orig) => ({
    ...(await orig<typeof import("@/lib/api")>()),
    request: vi.fn(async () => [
        { user_id: "1", username: "ada", display_name: "Ada Lovelace", role: "owner" },
        { user_id: "2", username: "ben", display_name: "Ben Kurz", role: "editor" },
    ]),
}));

afterEach(() => (document.body.innerHTML = ""));

async function box() {
    const text = ref("");
    const sent: string[] = [];
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    const MentionTextarea = (await import("./MentionTextarea.vue")).default;
    const Host = defineComponent({
        setup: () => () => h(MentionTextarea, {
            modelValue: text.value, "onUpdate:modelValue": (v: string) => (text.value = v),
            onKeydown: (e: KeyboardEvent) => e.key === "Enter" && sent.push(text.value),
        }),
    });
    const w = mount(Host, { global: { plugins: [i18n], provide: { [EDITOR_CTX as symbol]: { projectId: "p-mentions", shareToken: null } } }, attachTo: document.body });
    await flushPromises();
    return { w, text, sent };
}

async function type(w: Awaited<ReturnType<typeof box>>["w"], value: string) {
    const area = w.get("textarea");
    await area.setValue(value);
    (area.element as HTMLTextAreaElement).setSelectionRange(value.length, value.length);
    await area.trigger("input");
}

describe("a comment box with mentions", () => {
    it("offers members after @ and Enter picks the highlighted one", async () => {
        const { w, text, sent } = await box();
        await type(w, "Please check @b");
        expect(w.findAll("[data-mention-option]").map((o) => o.attributes("data-mention-option"))).toEqual(["ben"]);
        await w.get("textarea").trigger("keydown", { key: "Enter" });
        expect(text.value).toBe("Please check @ben ");
        expect(sent).toEqual([]);
        expect(w.find("[data-testid=mention-menu]").exists()).toBe(false);
        await w.get("textarea").trigger("keydown", { key: "Enter" });
        expect(sent).toEqual(["Please check @ben "]);
    });

    it("closes the list on Escape", async () => {
        const { w } = await box();
        await type(w, "@");
        expect(w.findAll("[data-mention-option]")).toHaveLength(2);
        await w.get("textarea").trigger("keydown", { key: "Escape" });
        expect(w.find("[data-testid=mention-menu]").exists()).toBe(false);
    });
});
