<script setup lang="ts">
/** Guests of a share link say once how others should see them (kept in localStorage). */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { saveGuestName } from "@/lib/writing/prefs";

defineProps<{ title: string }>();
const emit = defineEmits<{ done: [name: string] }>();
const { t } = useI18n();
const name = ref("");

function submit() {
    const n = name.value.trim();
    if (!n) return;
    saveGuestName(n);
    emit("done", n);
}
</script>

<template>
    <Dialog :open="true">
        <DialogContent class="max-w-sm" :show-close-button="false" @interact-outside.prevent @escape-key-down.prevent>
            <DialogHeader>
                <DialogTitle>{{ title }}</DialogTitle>
                <DialogDescription>{{ t("editor.guest.intro") }}</DialogDescription>
            </DialogHeader>
            <form class="space-y-3" @submit.prevent="submit">
                <Input v-model="name" :placeholder="t('editor.guest.name')" maxlength="80" autofocus />
                <DialogFooter>
                    <Button type="submit" :disabled="!name.trim()">{{ t("editor.guest.continue") }}</Button>
                </DialogFooter>
            </form>
        </DialogContent>
    </Dialog>
</template>
