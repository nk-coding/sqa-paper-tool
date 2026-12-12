<script setup lang="ts">
/**
 * Copy a project under a new title and open the copy (members only): files, references
 * and claims come along; members, share links and comments do not.
 */
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { errorText } from "@/lib/api";
import { projectsApi } from "@/lib/writing/api";

const props = defineProps<{ projectId: string; title: string }>();
const open = defineModel<boolean>("open", { required: true });
const { t } = useI18n();
const router = useRouter();
const name = ref("");
const busy = ref(false);
const error = ref<string | null>(null);

watch(
    open,
    (o) => {
        if (!o) return;
        name.value = t("editor.copy.defaultTitle", { title: props.title }).slice(0, 200);
        error.value = null;
    },
    { immediate: true },
);

async function copy() {
    busy.value = true;
    error.value = null;
    try {
        const p = await projectsApi.copy(props.projectId, name.value.trim());
        open.value = false;
        await router.push({ name: "project", params: { projectId: p.id } });
    } catch (err) {
        error.value = errorText(err);
    } finally {
        busy.value = false;
    }
}
</script>

<template>
    <Dialog v-model:open="open">
        <DialogContent class="max-w-md">
            <DialogHeader>
                <DialogTitle>{{ t("editor.copy.title") }}</DialogTitle>
                <DialogDescription>{{ t("editor.copy.intro") }}</DialogDescription>
            </DialogHeader>
            <form class="space-y-3" @submit.prevent="copy">
                <Input v-model="name" :aria-label="t('editor.projects.titlePlaceholder')" maxlength="200" autofocus />
                <p v-if="error" class="text-xs text-destructive">{{ error }}</p>
                <DialogFooter>
                    <Button type="button" variant="outline" @click="open = false">{{ t("shell.common.cancel") }}</Button>
                    <Button type="submit" :disabled="busy || !name.trim()">{{ t("editor.copy.submit") }}</Button>
                </DialogFooter>
            </form>
        </DialogContent>
    </Dialog>
</template>
