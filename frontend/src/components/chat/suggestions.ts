/**
 * Edits the agent proposed in a turn (`propose_edit`), as links into the review margin.
 * Owner: chat. A streamed turn knows them from its `suggestion` events; a stored turn from its
 * `propose_edit` steps, matched to the project's suggestions by turn and path (the id may stay
 * unknown when the suggestion was decided already — the link then opens the file with the margin).
 */
import { inject } from "vue";
import { useRoute, useRouter } from "vue-router";
import { EDITOR_CTX } from "@/components/editor/context";
import { useProjectShell } from "@/components/layout/projectShell";
import { sectionById } from "@/components/layout/nav";
import { reviewMargin } from "@/lib/annotations/margin";
import { revealRange } from "@/lib/annotations/ranges";
import { useAnnotationsStore } from "@/lib/annotations/store";
import type { Suggestion } from "@/lib/annotations/types";
import type { Turn } from "@/lib/chatTypes";

export interface SuggestionLink {
    id: string | null;
    path: string;
}

/** What `turnSuggestions` reads of the project's suggestions. */
export type KnownSuggestion = Pick<Suggestion, "id" | "turn_id"> & { anchor: Pick<Suggestion["anchor"], "path"> };

/** The turn's proposed edits, in order, with their suggestion id where known. */
export function turnSuggestions(turn: Turn, known: readonly KnownSuggestion[]): SuggestionLink[] {
    if (turn.suggestions?.length) return turn.suggestions.map((s) => ({ id: s.id, path: s.path }));
    const used = new Set<string>();
    const out: SuggestionLink[] = [];
    for (const s of turn.steps) {
        if (s.kind !== "tool" || s.name !== "propose_edit" || s.status !== "done") continue;
        const path = typeof s.args?.path === "string" ? s.args.path : "";
        if (!path) continue;
        const hit = known.find((k) => k.turn_id === turn.id && k.anchor.path === path && !used.has(k.id));
        if (hit) used.add(hit.id);
        out.push({ id: hit?.id ?? null, path });
    }
    return out;
}

/** Open a proposed edit: the manuscript in the main area, its file, the review margin at the card. */
export function useOpenSuggestion() {
    const ctx = inject(EDITOR_CTX, null);
    const shell = useProjectShell();
    const route = useRoute();
    const router = useRouter();
    const annotations = useAnnotationsStore();

    return async function openSuggestion(link: SuggestionLink): Promise<void> {
        const section = route.meta.section ? sectionById(route.meta.section) : null;
        if (section?.view && shell) await router.push(shell.to("files"));
        // The editor scrolls to the proposed passage when the store knows it (else the file opens).
        const known = link.id ? annotations.suggestions.find((x) => x.id === link.id) : undefined;
        const anchor = known?.anchor;
        if (anchor?.file_id && anchor.state !== "orphaned") ctx?.openFile(anchor.file_id, revealRange(anchor, annotations.liveRange(known!.id)));
        else ctx?.openPath(link.path);
        await reviewMargin.setOpen(true);
        if (link.id) annotations.focusItem("suggestion", link.id);
    };
}
