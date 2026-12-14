/** The icon of each source kind (lucide outline); a kind the frontend does not know gets a plain file. */
import type { Component } from "vue";
import { AppWindow, File, FileCode2, Globe, Image, StickyNote, Table2 } from "@lucide/vue";

const ICONS: Record<string, Component> = {
    code: FileCode2,
    note: StickyNote,
    data: Table2,
    web: Globe,
    image: Image,
    html: AppWindow,
};

export function kindIcon(kind: string): Component {
    return ICONS[kind] ?? File;
}

/** The pills a source row and the source view show, in this order. */
export type SourcePillId = "version" | "confidential" | "changed" | "lost";

export interface SourcePill {
    id: SourcePillId;
    /** i18n key under `sources.pill`. */
    label: string;
    tone: string;
    /** i18n key of the tooltip. */
    hint: string;
    n?: number;
}

const TONES: Record<SourcePillId, string> = {
    version: "bg-muted text-muted-foreground font-mono",
    confidential: "bg-muted text-foreground",
    changed: "bg-accent-amber/15 text-accent-amber",
    lost: "bg-destructive/10 text-destructive",
};

/** `v3`, *confidential*, *changed upstream* (cited spans a newer version changed) and *lost* (could not follow). */
export function sourcePills(s: { head: { seq: number } | null; confidential: boolean; citations: { lost: number; changed?: number } }): SourcePill[] {
    const out: SourcePill[] = [];
    if (s.head) out.push({ id: "version", label: "sources.pill.version", tone: TONES.version, hint: "sources.pill.versionHint", n: s.head.seq });
    if (s.confidential) out.push({ id: "confidential", label: "sources.pill.confidential", tone: TONES.confidential, hint: "sources.pill.confidentialHint" });
    if (s.citations.changed) out.push({ id: "changed", label: "sources.pill.changed", tone: TONES.changed, hint: "sources.pill.changedHint", n: s.citations.changed });
    if (s.citations.lost) out.push({ id: "lost", label: "sources.pill.lost", tone: TONES.lost, hint: "sources.pill.lostHint", n: s.citations.lost });
    return out;
}
