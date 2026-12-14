<script setup lang="ts">
/** One field in a dialog (a new note's title, a link's URL): submit runs `action`, its error stays in the dialog. */
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { errorText } from "@/lib/api";

const props = defineProps<{ title: string; intro: string; label: string; submit: string; initial?: string; maxlength?: number; action: (value: string) => Promise<void> }>();
const open = defineModel<boolean>("open", { required: true });
const { t } = useI18n();
const value = ref("");
const busy = ref(false);
const error = ref<string | null>(null);

watch(open, (o) => {
    if (!o) return;
    value.value = props.initial ?? "";
    error.value = null;
}, { immediate: true });

async function run() {
    busy.value = true;
    error.value = null;
    try {
        await props.action(value.value.trim());
        open.value = false;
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
                <DialogTitle>{{ title }}</DialogTitle>
                <DialogDescription>{{ intro }}</DialogDescription>
            </DialogHeader>
            <form class="space-y-3" @submit.prevent="run">
                <Input v-model="value" :aria-label="label" :placeholder="label" :maxlength="maxlength ?? 200" autofocus data-source-field />
                <p v-if="error" class="text-xs text-destructive" data-source-field-error>{{ error }}</p>
                <DialogFooter>
                    <Button type="button" variant="outline" @click="open = false">{{ t("shell.common.cancel") }}</Button>
                    <Button type="submit" :disabled="busy || !value.trim()">{{ submit }}</Button>
                </DialogFooter>
            </form>
        </DialogContent>
    </Dialog>
</template>
