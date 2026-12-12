/** One option of a Segmented switch. */
import type { Component } from "vue";

export interface SegmentedOption<V extends string> {
    value: V;
    label: string;
    icon?: Component;
    /** Text colour class of the icon (e.g. the severity's). */
    tint?: string;
    count?: number;
}
