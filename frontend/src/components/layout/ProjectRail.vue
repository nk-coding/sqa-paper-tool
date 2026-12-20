<script setup lang="ts">
/**
 * The project's activity bar (docs/REORG.md §1), in place of the app rail inside a project:
 * Files (+ outline), Search & replace, Related work, Sources, Claims, Chat, Git & history, Share & members; at the
 * bottom the notifications bell (ADR 6), the project settings gear, the global settings gear and the account. Both gears open their
 * dialog over the current section (decision 2026-12-11: settings are dialogs); the logo leads back
 * to the projects. Share-link guests get the reduced set and the global settings (Appearance only).
 *
 * Clicking the active item of a section with a side panel collapses / reopens the panel (VS Code).
 * A section's item may carry a badge (slot `badge`, given the section id): the Review item's count.
 * Icons only, names as tooltips, the active item marked by its background only.
 *
 * A paper item dragged from the literature (`@/lib/evidenceDrag`) that rests on an item whose section
 * shows the manuscript (Files, Search, …) opens that section, so the drag can go on into the editor.
 */
import { onBeforeUnmount } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter, type RouteLocationRaw } from "vue-router";
import { hasEvidenceDrag } from "@/lib/evidenceDrag";
import ProjectSettingsDialog from "@/components/settings/ProjectSettingsDialog.vue";
import UnflagConfirmDialog from "@/components/confidential/UnflagConfirmDialog.vue";
import NotificationBell from "@/components/notifications/NotificationBell.vue";
import {
    PROJECT_SETTINGS_QUERY, PROJECT_SETTINGS_SECTIONS, SETTINGS_QUERY, SETTINGS_SECTIONS, useQueryDialog,
} from "@/components/settings/dialogQuery";
import RailItem from "./RailItem.vue";
import RailLogo from "./RailLogo.vue";
import UserMenu from "./UserMenu.vue";
import { PROJECT_SETTINGS_ENTRY, RAIL_FOOT, RAIL_LIST, RAIL_NAV, SETTINGS_ENTRY, type Section, type SectionId } from "./nav";

const props = defineProps<{
    sections: Section[];
    active: SectionId | null;
    panelOpen: boolean;
    guest: boolean;
    routeFor: (id: SectionId) => RouteLocationRaw;
}>();
const emit = defineEmits<{ togglePanel: []; openPanel: [] }>();
const { t } = useI18n();
const settings = useQueryDialog(SETTINGS_QUERY, () => SETTINGS_SECTIONS);
const projectSettings = useQueryDialog(PROJECT_SETTINGS_QUERY, () => PROJECT_SETTINGS_SECTIONS);

const router = useRouter();
const DRAG_OPEN_MS = 450;
let dragTimer: ReturnType<typeof setTimeout> | null = null;
const stopDragOpen = () => dragTimer && (clearTimeout(dragTimer), (dragTimer = null));
onBeforeUnmount(stopDragOpen);

function dragOver(s: Section, e: DragEvent) {
    if (dragTimer || s.view || s.id === props.active || !hasEvidenceDrag(e.dataTransfer)) return;
    dragTimer = setTimeout(() => {
        dragTimer = null;
        void router.push(props.routeFor(s.id));
        if (s.panel) emit("openPanel");
    }, DRAG_OPEN_MS);
}
function dragLeave(e: DragEvent) {
    if (!(e.currentTarget as Element).contains(e.relatedTarget as Node | null)) stopDragOpen();
}

function select(s: Section, e: MouseEvent) {
    if (!s.panel) return;
    if (s.id === props.active) {
        e.preventDefault();
        emit("togglePanel");
    } else emit("openPanel");
}
</script>

<template>
    <nav :aria-label="t('shell.project.rail')" :class="RAIL_NAV" data-testid="project-rail">
        <RailLogo :link="!guest" />
        <ul :class="RAIL_LIST">
            <li v-for="s in sections" :key="s.id">
                <RailItem
                    :icon="s.icon"
                    :label="t(s.label)"
                    :to="routeFor(s.id)"
                    :active="s.id === active && (s.view || panelOpen)"
                    :data-section="s.id"
                    @select="select(s, $event)"
                    @dragover="dragOver(s, $event)"
                    @dragleave="dragLeave"
                ><slot name="badge" :section="s.id" /></RailItem>
            </li>
        </ul>
        <div :class="RAIL_FOOT">
            <NotificationBell v-if="!guest" />
            <RailItem
                v-if="!guest"
                :icon="PROJECT_SETTINGS_ENTRY.icon"
                :label="t(PROJECT_SETTINGS_ENTRY.label)"
                :to="projectSettings.link()"
                :active="projectSettings.open.value"
                data-section="settings"
            />
            <RailItem :icon="SETTINGS_ENTRY.icon" :label="t(SETTINGS_ENTRY.label)" :to="settings.link(guest ? 'appearance' : 'account')" :active="settings.open.value" data-rail="settings" />
            <UserMenu v-if="!guest" />
        </div>
        <ProjectSettingsDialog v-if="!guest" />
        <UnflagConfirmDialog v-if="!guest" />
    </nav>
</template>
