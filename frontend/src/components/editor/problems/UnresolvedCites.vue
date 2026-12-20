<script setup lang="ts">
/**
 * The Problems panel's group of `\cite` keys no .bib file defines (session.cites): each key with
 * the places it is cited and, for editors, the quick fix (a project paper keeps the key, or an
 * identifier is registered and added).
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { ChevronDown, ChevronRight } from "@lucide/vue";
import UnresolvedRow from "../annotations/parts/UnresolvedRow.vue";
import { useSession } from "../shell/inject";
import { SeverityIcon } from "./severity";

const { t } = useI18n();
const session = useSession();
const cites = session.cites;
const open = ref(true);
const canFix = computed(() => session.ctx.canEdit.value && !session.ctx.shareToken);
</script>

<template>
    <section v-if="cites.list.value.length" class="border-b border-border" data-unresolved-cites>
        <button type="button" class="row-focus flex w-full items-center gap-1.5 px-2 py-1 font-medium hover:bg-accent/60" data-row @click="open = !open">
            <component :is="open ? ChevronDown : ChevronRight" class="size-3.5 text-muted-foreground" />
            <SeverityIcon severity="warning" />
            <span class="truncate">{{ t("editor.problems.unresolvedCites") }}</span>
            <span class="ml-auto text-muted-foreground tabular-nums">{{ cites.list.value.length }}</span>
        </button>
        <template v-if="open">
            <p class="px-7 pb-1 text-[11px] text-muted-foreground">{{ t("editor.problems.unresolvedHint") }}</p>
            <p v-if="cites.notice.value" class="px-7 pb-1 text-destructive">{{ cites.notice.value }}</p>
            <ul class="divide-y divide-border/60 pl-4">
                <UnresolvedRow
                    v-for="u in cites.list.value"
                    :key="u.key"
                    :entry="u"
                    :can-fix="canFix"
                    :busy="cites.busy.value === u.key"
                    @open="(path, line) => session.ctx.openPath(path, { line })"
                    @add-paper="(p) => cites.addPaper(u.key, p.id)"
                    @register="(id) => cites.register(u.key, id)"
                />
            </ul>
        </template>
    </section>
</template>
