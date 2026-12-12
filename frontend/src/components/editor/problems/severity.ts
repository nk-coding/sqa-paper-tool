/** Icon per diagnostic severity (functional component, Lucide outline icons). */
import { h, type Component, type FunctionalComponent } from "vue";
import { CircleAlert, Info, TriangleAlert, Ruler } from "@lucide/vue";
import type { Diagnostic } from "@/lib/writing/types";

const ICONS = {
    error: { icon: CircleAlert, cls: "text-destructive" },
    warning: { icon: TriangleAlert, cls: "text-accent-amber" },
    badbox: { icon: Ruler, cls: "text-muted-foreground" },
    info: { icon: Info, cls: "text-accent-blue" },
} as const;

/** Icon component and its colour class per severity (for controls that render the icon themselves). */
export function severityIcon(severity: Diagnostic["severity"]): { icon: Component; cls: string } {
    return ICONS[severity];
}

export const SeverityIcon: FunctionalComponent<{ severity: Diagnostic["severity"] }> = (props) => {
    const { icon, cls } = ICONS[props.severity];
    return h(icon, { class: `size-3.5 shrink-0 ${cls}`, "aria-hidden": "true" });
};
SeverityIcon.props = ["severity"];
