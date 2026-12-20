import { describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import { mount } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import ChatComposer from "./ChatComposer.vue";

/** The stop button (and the phone's send button) beside the composer's field are drawn at the field's
 *  one-line height (`size-6` = `min-h-6`), so a one-line composer keeps its height while the agent
 *  works. */
const phone = ref(false);
vi.mock("@/lib/viewport", () => ({ useViewport: () => ({ phone }) }));

function composer(busy: boolean) {
    const i18n = createI18n({ legacy: false, locale: "en", missingWarn: false, fallbackWarn: false, messages: { en: {} } });
    return mount(ChatComposer, {
        props: { papers: [], busy },
        global: { plugins: [i18n], stubs: { TooltipButton: { props: ["size"], template: "<button :data-size='size'><slot /></button>" } } },
    });
}

describe("the composer's buttons are no taller than its one-line field", () => {
    it("draws the stop button at the field's height", () => {
        phone.value = false;
        const w = composer(true);
        expect(w.find("textarea").classes()).toContain("min-h-6");
        expect(w.find("button").attributes("data-size")).toBe("icon-xs");
    });

    it("draws the phone's send button at the field's height", () => {
        phone.value = true;
        expect(composer(false).find("button").attributes("data-size")).toBe("icon-xs");
    });
});
