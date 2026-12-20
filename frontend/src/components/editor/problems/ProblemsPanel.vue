<script setup lang="ts">
/**
 * Diagnostics of the latest build grouped by file (click → source line), filtered by
 * severity, and the raw log of the build. The warnings start with the `\cite` keys no .bib file
 * defines (UnresolvedCites, with their quick fix); the build's own "citation undefined" warnings
 * of those keys are left out, so each key shows once.
 *
 * The header is ONE row that never wraps (a size container): Problems | Raw log, the severity
 * filters (label + count badge), "First error", collapse. As the pane narrows it folds in steps:
 * below 34rem the filters show icon + count only; below 26rem they become one dropdown and
 * "First error" an icon button (its name in the tooltip).
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Check, ChevronDown, ChevronRight, CircleAlert, ListFilter } from "@lucide/vue";
import { Button, TooltipButton } from "@/components/ui/button";
import {
    DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useRowListKeys } from "@/lib/rowList";
import { countsWithCites, firstError, groupDiagnostics, withoutListedCites, type DiagnosticFilter } from "@/lib/writing/diagnostics";
import type { Diagnostic } from "@/lib/writing/types";
import { useSession } from "../shell/inject";
import Segmented from "../shell/Segmented.vue";
import type { SegmentedOption } from "../shell/segmented";
import RawLog from "./RawLog.vue";
import UnresolvedCites from "./UnresolvedCites.vue";
import { SeverityIcon, severityIcon } from "./severity";

const { t } = useI18n();
const session = useSession();
const tab = ref<"problems" | "log">("problems");
const filter = ref<DiagnosticFilter>("all");
const collapsed = ref(new Set<string>());
const list = ref<HTMLElement | null>(null);
useRowListKeys(list);

const build = computed(() => session.builds.lastBuild.value);
const citeKeys = computed(() => session.cites.list.value.map((u) => u.key));
const all = computed(() => withoutListedCites(build.value?.diagnostics ?? [], citeKeys.value).shown);
const groups = computed(() => groupDiagnostics(all.value, filter.value));
const counts = computed(() => countsWithCites(build.value, citeKeys.value));
const showCites = computed(() => filter.value === "all" || filter.value === "warning");
const tabs = computed(() => (["problems", "log"] as const).map((v) => ({ value: v, label: t(`editor.problems.tab.${v}`) })));
const filters = computed<SegmentedOption<DiagnosticFilter>[]>(() => [
    { value: "all", label: t("editor.problems.filter.all"), count: all.value.length + citeKeys.value.length },
    ...(["error", "warning", "badbox"] as const).map((v) => ({
        value: v,
        label: t(`editor.problems.filter.${v}`),
        icon: severityIcon(v).icon,
        tint: severityIcon(v).cls,
        count: v === "error" ? counts.value.errors : v === "warning" ? counts.value.warnings : counts.value.badboxes,
    })),
]);
const current = computed(() => filters.value.find((f) => f.value === filter.value) ?? filters.value[0]);

function toggle(file: string | null) {
    const key = file ?? "";
    const next = new Set(collapsed.value);
    if (!next.delete(key)) next.add(key);
    collapsed.value = next;
}

function jump(d: Diagnostic) {
    if (d.file) session.ctx.openPath(d.file, d.line ? { line: d.line } : undefined);
}

function jumpFirstError() {
    const d = firstError(all.value);
    if (d) jump(d);
}
</script>

<template>
    <div class="flex h-full min-h-0 flex-col">
        <div class="@container/problems flex h-10 shrink-0 items-center gap-1.5 bg-panel-header px-1.5 text-xs whitespace-nowrap" data-problems-head>
            <Segmented v-model="tab" size="row" :options="tabs" />
            <template v-if="tab === 'problems'">
                <Segmented
                    v-model="filter"
                    size="row"
                    :options="filters"
                    :label="t('editor.problems.filter.label')"
                    label-class="@max-[34rem]/problems:sr-only"
                    class="@max-[26rem]/problems:hidden"
                />
                <DropdownMenu>
                    <DropdownMenuTrigger as-child>
                        <Button variant="ghost" size="sm" class="hidden h-7 gap-1 px-2 text-xs @max-[26rem]/problems:inline-flex" :aria-label="t('editor.problems.filter.label')" data-problems-filter-menu>
                            <component :is="current.icon ?? ListFilter" class="size-3.5" :class="current.tint" />
                            <span class="rounded-full bg-foreground/10 px-1.5 text-[10px] leading-4 tabular-nums">{{ current.count }}</span>
                            <ChevronDown class="size-3 text-muted-foreground" />
                        </Button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="start">
                        <DropdownMenuItem v-for="f in filters" :key="f.value" class="text-xs" @select="filter = f.value">
                            <Check class="size-3.5" :class="f.value === filter ? '' : 'invisible'" />
                            <component :is="f.icon ?? ListFilter" class="size-3.5" :class="f.tint" />{{ f.label }}
                            <span class="ml-auto pl-3 text-muted-foreground tabular-nums">{{ f.count }}</span>
                        </DropdownMenuItem>
                    </DropdownMenuContent>
                </DropdownMenu>
            </template>
            <TooltipButton
                v-if="counts.errors"
                variant="ghost"
                size="sm"
                side="top"
                class="ml-auto h-7 gap-1 px-2 text-xs"
                :tooltip="t('editor.problems.firstError')"
                data-first-error
                @click="jumpFirstError"
            >
                <CircleAlert class="size-3.5 text-destructive" /><span class="@max-[26rem]/problems:hidden">{{ t("editor.problems.firstError") }}</span>
            </TooltipButton>
            <TooltipButton
                variant="ghost"
                size="icon-sm"
                class="size-7 shrink-0"
                :class="counts.errors ? '' : 'ml-auto'"
                :tooltip="t('editor.problems.collapse')"
                @click="session.problemsOpen.value = false"
            >
                <ChevronDown class="size-3.5" />
            </TooltipButton>
        </div>

        <RawLog v-if="tab === 'log'" />
        <div v-else ref="list" class="min-h-0 flex-1 overflow-auto text-xs">
            <UnresolvedCites v-if="showCites" />
            <p v-if="!build && !(showCites && citeKeys.length)" class="p-3 text-muted-foreground">{{ t("editor.problems.noBuild") }}</p>
            <p v-else-if="build && !groups.length && !(showCites && citeKeys.length)" class="p-3 text-muted-foreground">{{ t("editor.problems.none") }}</p>
            <section v-for="g in groups" :key="g.file ?? ''" class="border-b border-border last:border-b-0">
                <button type="button" class="row-focus flex w-full items-center gap-1.5 px-2 py-1 font-medium hover:bg-accent/60" data-row @click="toggle(g.file)">
                    <component :is="collapsed.has(g.file ?? '') ? ChevronRight : ChevronDown" class="size-3.5 text-muted-foreground" />
                    <span class="truncate font-mono">{{ g.file ?? t("editor.problems.noFile") }}</span>
                    <span class="ml-auto text-muted-foreground tabular-nums">{{ g.items.length }}</span>
                </button>
                <ul v-if="!collapsed.has(g.file ?? '')" class="divide-y divide-border/60">
                    <li v-for="(d, i) in g.items" :key="i">
                        <button type="button" class="row-focus flex w-full items-start gap-2 py-1 pr-2 pl-7 text-left hover:bg-accent/60" data-row @click="jump(d)">
                            <SeverityIcon :severity="d.severity" class="mt-0.5" />
                            <span class="min-w-0 flex-1 break-words">{{ d.message }}</span>
                            <span v-if="d.line" class="shrink-0 text-muted-foreground tabular-nums">{{ t("editor.problems.line", { n: d.line }) }}</span>
                        </button>
                    </li>
                </ul>
            </section>
        </div>
    </div>
</template>
