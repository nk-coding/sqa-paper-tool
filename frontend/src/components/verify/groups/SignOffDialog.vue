<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ShieldCheck, ShieldOff } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import ReviewPill from "@/components/editor/annotations/parts/ReviewPill.vue";
import { ApiError, errorText } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { blockingMembers, canSignOff } from "@/lib/annotations/groups";
import { byUrgency, markerState } from "@/lib/annotations/review";
import type { Claim, GroupLogEntry, ValidationGroup } from "@/lib/annotations/types";
import ProgressPill from "./ProgressPill.vue";
import SignoffPill from "./SignoffPill.vue";
import type { useValidationGroups } from "./useValidationGroups";

/**
 * Sign off a validation group (ADR 2 §7, §11): its sign-off state (who, when, note; "changed" when a
 * member changed since), the counts, the claims that still block it, most urgent first, each with the
 * step that resolves it (each opens in Verify), a note,
 * and Sign off (people with the editor role, once every member is verified) or Revoke. The last
 * sign-offs and revokes below.
 */
const props = defineProps<{ vg: ReturnType<typeof useValidationGroups>; group: ValidationGroup | null; claims: readonly Claim[] }>();
const emit = defineEmits<{ openClaim: [id: string] }>();
const open = defineModel<boolean>("open", { required: true });
const { t, locale } = useI18n();
const note = ref("");
const busy = ref(false);
const error = ref<string | null>(null);
const log = ref<GroupLogEntry[]>([]);

const blocking = computed(() => (props.group ? byUrgency(blockingMembers(props.claims, props.group.id)) : []));
const ready = computed(() => !!props.group && canSignOff(props.group) && !blocking.value.length);
const who = (p: { display_name?: string | null; username?: string | null } | null) => p?.display_name || p?.username || "–";

watch(open, async (o) => {
    if (!o || !props.group) return;
    note.value = "";
    error.value = null;
    log.value = [];
    try {
        log.value = (await props.vg.store.api().log(props.group.id)).slice(0, 5);
    } catch {
        /* the history is a courtesy */
    }
});

async function act(fn: (id: string) => Promise<unknown>) {
    if (!props.group) return;
    busy.value = true;
    error.value = null;
    try {
        await props.vg.store.change(() => fn(props.group!.id) as Promise<unknown>);
        open.value = false;
    } catch (err) {
        error.value = errorText(err);
        if (err instanceof ApiError && err.code === "moved") void props.vg.store.reload(); // show the group as it is now
    } finally {
        busy.value = false;
    }
}

const signOff = () => act((id) => props.vg.store.api().signOff(id, note.value, props.group!.fingerprint));
const revoke = () => act((id) => props.vg.store.api().revoke(id));
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent v-if="group" class="max-w-lg" data-signoff-dialog>
            <DialogHeader>
                <DialogTitle>{{ t("annotations.groups.signoff.title", { name: group.name }) }}</DialogTitle>
                <DialogDescription>{{ t("annotations.groups.signoff.intro") }}</DialogDescription>
            </DialogHeader>
            <div class="flex flex-wrap items-center gap-1.5 text-xs">
                <SignoffPill :status="group.signoff.status" />
                <ProgressPill :progress="group.progress" />
                <ReviewPill v-if="group.progress.rejected" state="rejected" compact />
                <span v-if="group.progress.rejected" class="tabular-nums">{{ group.progress.rejected }}</span>
                <ReviewPill v-if="group.progress.changed" state="changed" compact />
                <span v-if="group.progress.changed" class="tabular-nums">{{ group.progress.changed }}</span>
            </div>
            <p v-if="group.signoff.status !== 'none'" class="text-xs break-words text-muted-foreground">
                {{ t("annotations.groups.signoff.by", { name: who(group.signoff.by), date: formatDateTime(group.signoff.at, locale) }) }}<template v-if="group.signoff.note"> · {{ group.signoff.note }}</template>
            </p>
            <p v-if="!group.progress.total" class="text-xs text-muted-foreground">{{ t("annotations.groups.signoff.empty") }}</p>
            <div v-else-if="blocking.length" class="min-w-0 space-y-1">
                <p class="text-xs font-medium">{{ t("annotations.groups.signoff.blocking", { n: blocking.length }) }}</p>
                <ul class="max-h-56 min-w-0 divide-y divide-border overflow-auto rounded-md border border-border" data-signoff-blocking>
                    <li v-for="c in blocking" :key="c.id">
                        <button type="button" class="row-focus flex w-full items-start gap-1.5 px-2 py-1 text-left text-xs hover:bg-accent/50" @click="emit('openClaim', c.id); open = false">
                            <ReviewPill :state="markerState(c)" compact class="mt-0.5" />
                            <span class="min-w-0 flex-1">
                                <span class="block min-w-0 truncate">{{ c.anchor.quote }}</span>
                                <span class="block text-[11px] text-muted-foreground" data-signoff-next>{{ t(`annotations.groups.signoff.next.${markerState(c)}`) }}</span>
                            </span>
                        </button>
                    </li>
                </ul>
            </div>
            <template v-if="vg.canSignOff.value">
                <Textarea v-model="note" :placeholder="t('annotations.groups.signoff.note')" :aria-label="t('annotations.groups.signoff.note')" rows="2" maxlength="5000" class="text-xs" />
            </template>
            <p v-else class="text-xs text-muted-foreground">{{ t("annotations.groups.signoff.onlyPeople") }}</p>
            <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
            <DialogFooter v-if="vg.canSignOff.value">
                <Button v-if="group.signoff.status !== 'none'" variant="outline" size="sm" :disabled="busy" data-signoff-revoke @click="revoke"><ShieldOff />{{ t("annotations.groups.signoff.revoke") }}</Button>
                <Button size="sm" :disabled="busy || !ready" data-signoff-submit @click="signOff">
                    <ShieldCheck />{{ group.signoff.status === "none" ? t("annotations.groups.signoff.submit") : t("annotations.groups.signoff.again") }}
                </Button>
            </DialogFooter>
            <div v-if="log.length" class="border-t border-border pt-2">
                <p class="mb-1 text-[11px] font-medium text-muted-foreground">{{ t("annotations.groups.signoff.log") }}</p>
                <ul class="space-y-0.5 text-[11px] text-muted-foreground" data-signoff-log>
                    <li v-for="(e, n) in log" :key="n">
                        {{ t("annotations.groups.signoff.logEntry", { state: t(`annotations.groups.signoff.logState.${e.state}`), name: who(e), date: formatDateTime(e.at, locale) }) }}<template v-if="e.note"> · {{ e.note }}</template>
                    </li>
                </ul>
            </div>
        </DialogContent>
    </Dialog>
</template>
