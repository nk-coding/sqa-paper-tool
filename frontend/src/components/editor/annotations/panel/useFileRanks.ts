/**
 * The typeset order of the manuscript's files (`fileRanks`, lib/annotations/reviewPanel.ts), from the
 * positions of the build whose PDF is shown; empty until they arrive, or without a position build
 * (the review lists then order files by path). Recomputed when a position build finishes.
 */
import { shallowRef, watch } from "vue";
import { fileRanks } from "@/lib/annotations/reviewPanel";
import { loadPositions, positionsEpoch } from "@/lib/positions/load";
import { useShownBuild } from "../../shell/builds";
import type { EditorSession } from "../../shell/session";

export function useFileRanks(session: Pick<EditorSession, "builds" | "api">) {
    const shown = useShownBuild(session.builds.pdfBuild);
    const ranks = shallowRef<ReadonlyMap<string, number>>(new Map());
    let asked = 0;
    watch([() => shown.value, positionsEpoch], async ([build]) => {
        const mine = ++asked;
        const positions = build?.positions ? await loadPositions(session.api.positionsUrl(build.number)) : null;
        if (mine === asked) ranks.value = fileRanks(positions);
    }, { immediate: true });
    return ranks;
}
