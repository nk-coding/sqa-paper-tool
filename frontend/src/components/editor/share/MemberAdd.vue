<script setup lang="ts">
/**
 * Owner only: find users by the start of their name (GET member-candidates, from two characters,
 * at most ten hits, names only) and invite one with the chosen role; they join once they accept
 * (ADR 3 §11).
 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { watchDebounced } from "@vueuse/core";
import { UserPlus } from "@lucide/vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errorText } from "@/lib/api";
import type { MemberCandidate, ProjectRole } from "@/lib/writing/types";
import Segmented from "../shell/Segmented.vue";
import { useSession } from "../shell/inject";

const emit = defineEmits<{ added: [] }>();
const { t } = useI18n();
const session = useSession();
const query = ref("");
const role = ref<ProjectRole>("editor");
const candidates = ref<MemberCandidate[]>([]);
const searched = ref(false);
const error = ref<string | null>(null);
const roles = computed(() => (["editor", "commenter", "viewer"] as ProjectRole[]).map((v) => ({ value: v, label: t(`editor.role.${v}`) })));

watch(query, () => (searched.value = false));
watchDebounced(
    query,
    async (q) => {
        error.value = null;
        if (q.trim().length < 2) {
            candidates.value = [];
            return;
        }
        try {
            candidates.value = await session.api.memberCandidates(q.trim());
            searched.value = true;
        } catch (err) {
            error.value = errorText(err);
        }
    },
    { debounce: 250 },
);

async function add(c: MemberCandidate) {
    error.value = null;
    try {
        await session.api.invite(c.id, role.value);
        query.value = "";
        candidates.value = [];
        emit("added");
    } catch (err) {
        error.value = errorText(err);
    }
}
</script>

<template>
    <div class="space-y-2">
        <div class="flex flex-wrap items-center gap-2">
            <Input v-model="query" :placeholder="t('editor.members.search')" class="h-8 min-w-40 flex-1 text-xs md:text-xs" :aria-label="t('editor.members.search')" />
            <Segmented v-model="role" :options="roles" :label="t('editor.members.roleLabel')" />
        </div>
        <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
        <ul v-if="candidates.length" class="divide-y divide-border rounded-md bg-muted/40">
            <li v-for="c in candidates" :key="c.id" class="flex items-center gap-2 px-2 py-1 text-xs">
                <span class="min-w-0 flex-1 truncate">{{ c.display_name }} <span class="text-muted-foreground">@{{ c.username }}</span></span>
                <Button variant="ghost" size="xs" @click="add(c)"><UserPlus class="size-3.5" />{{ t("editor.members.add") }}</Button>
            </li>
        </ul>
        <p v-else-if="searched" class="text-xs text-muted-foreground">{{ t("editor.members.noCandidates") }}</p>
    </div>
</template>
