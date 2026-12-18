import { beforeEach, describe, expect, it, vi } from "vitest";
import { mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { ref } from "vue";
import { createI18n } from "vue-i18n";
import { messages } from "@/i18n";
import { ApiError } from "@/lib/api";
import { EDITOR_CTX } from "@/components/editor/context";
import type { Claim, LinkCheck } from "@/lib/annotations/types";
import { useClaimActions, type ManualCheck } from "./claimActions";
import ClaimRow from "./parts/ClaimRow.vue";

/**
 * "Check again now" on a claim card (it used to read "Verify against the evidence" and call the legacy
 * `…/verify`, whose verdict no view shows: the card only greyed out). It runs the checker
 * (`claims.check`), shows "Checking…" meanwhile, then the reloaded claim with its verdict, or why it
 * failed, on the card. The tooltip says what it does. Members only (not share-link guests).
 */
const claim = (check: Partial<LinkCheck> | null = null): Claim => ({
    id: "c1", kind: "citation", cite_keys: ["k2"], status: "unchecked", verdict: null, note: "", evidence: [], updated_at: "",
    anchor: { file_id: "f1", path: "main.tex", start: 0, end: 10, quote: "A sentence \\cite{k2}.", state: "ok" } as Claim["anchor"],
    check: check && ({ verdict: "supports", decisive: null, items: [], added: [], checked_at: "2026-12-18T10:00:00Z", stale: false, ...check } as LinkCheck),
});

const TooltipButton = { props: ["tooltip", "disabled"], template: '<button :data-tooltip="tooltip" :disabled="disabled"><slot /></button>' };

function row(props: { manualCheck?: ManualCheck | null; claim?: Claim }, shareToken: string | null = null) {
    const i18n = createI18n({ legacy: false, locale: "en", messages, missingWarn: false, fallbackWarn: false });
    const ctx = { role: ref("editor"), shareToken };
    return mount(ClaimRow, {
        props: { claim: claim(), active: true, canEdit: true, canPick: !shareToken, busy: false, card: true, expanded: true, ...props },
        global: {
            plugins: [i18n],
            provide: { [EDITOR_CTX as symbol]: ctx },
            stubs: { TooltipButton, ReviewControls: true, AnchorOriginNote: true, AnchorState: true, AssignGroupPopover: true, EvidencePicker: true },
        },
    });
}

beforeEach(() => setActivePinia(createPinia()));

describe("the claim card's Check again now", () => {
    it("explains itself and asks for a check", async () => {
        const w = row({});
        const button = w.get("[data-claim-check]");
        expect(button.attributes("data-tooltip")).toMatch(/^Check again now: the checker judges whether the linked evidence supports this sentence/);
        await button.trigger("click");
        expect(w.emitted("check")).toHaveLength(1);
    });

    it("shows Checking… while it runs and cannot be pressed twice", () => {
        const w = row({ manualCheck: { running: true, error: null } });
        expect(w.get("[data-claim-checking]").text()).toBe("Checking…");
        expect(w.get("[data-claim-check]").attributes("disabled")).toBeDefined();
    });

    it("shows why it failed: the request, or the checker's stored error", () => {
        expect(row({ manualCheck: { running: false, error: "Too many checks" } }).get("[data-claim-check-error]").text()).toBe("Too many checks");
        const failed = row({ claim: claim({ verdict: "cannot_judge", error: "TimeoutError: llm" }) });
        expect(failed.get("[data-claim-check-error]").text()).toBe("The check failed: TimeoutError: llm");
        expect(row({ claim: claim({ verdict: "cannot_judge", error: "old", stale: true }) }).find("[data-claim-check-error]").exists()).toBe(false);
    });

    it("is not offered to share-link guests (the checker runs for members only)", () => {
        expect(row({}, "link-token").find("[data-claim-check]").exists()).toBe(false);
    });
});

describe("useClaimActions().check", () => {
    function actions(check: (id: string) => Promise<unknown>) {
        const reload = vi.fn(async () => {});
        const a = { store: { api: () => ({ claims: { check } }), reload }, anchorFixes: () => ({}) };
        return { ...useClaimActions(a as unknown as Parameters<typeof useClaimActions>[0]), reload };
    }

    it("runs the checker, marks the claim as running meanwhile and reloads the claims", async () => {
        let finish!: () => void;
        const check = vi.fn(() => new Promise<void>((done) => (finish = done)));
        const { handlers, checks, reload } = actions(check);
        const running = handlers(claim()).check();
        expect(check).toHaveBeenCalledWith("c1");
        expect(checks.get("c1")).toEqual({ running: true, error: null });
        finish();
        await running;
        expect(checks.has("c1")).toBe(false);
        expect(reload).toHaveBeenCalledWith("claims");
    });

    it("keeps the error for the card", async () => {
        const { handlers, checks } = actions(() => Promise.reject(new ApiError(409, "The sentence of this claim is no longer in the text: re-attach it first.", "orphaned")));
        await handlers(claim()).check();
        expect(checks.get("c1")).toEqual({ running: false, error: "The sentence of this claim is no longer in the text: re-attach it first." });
    });
});
