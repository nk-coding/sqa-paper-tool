<script setup lang="ts">
/**
 * The top bar of a phone screen (ADR 7 §1), 52 px under the safe area: back (to the project list, or
 * up one level), the title and a subtitle, at most one context action (`action` slot), the
 * notification bell. Nothing else — desktop controls never overflow into it. One line: the title
 * truncates, the controls keep their 44 px.
 */
import { useI18n } from "vue-i18n";
import { RouterLink, type RouteLocationRaw } from "vue-router";
import { ArrowLeft } from "@lucide/vue";
import { useAuthStore } from "@/stores/auth";
import MobileBell from "./MobileBell.vue";
import TouchHint from "./TouchHint.vue";

withDefaults(defineProps<{ title: string; subtitle?: string; back?: RouteLocationRaw | null; backLabel?: string; bell?: boolean }>(), {
    subtitle: "",
    back: null,
    backLabel: "",
    bell: true,
});
const { t } = useI18n();
const auth = useAuthStore();
</script>

<template>
    <header class="box-content flex h-13 shrink-0 items-center gap-0.5 bg-desk px-1 pt-[env(safe-area-inset-top)] whitespace-nowrap" data-mobile-top-bar>
        <TouchHint v-if="back" :text="backLabel || t('mobile.top.back')" side="bottom">
            <RouterLink v-slot="{ href, navigate }" :to="back" custom>
                <a
                    :href="href"
                    class="flex size-11 shrink-0 items-center justify-center rounded-md text-foreground/80 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                    :aria-label="backLabel || t('mobile.top.back')"
                    data-mobile-back
                    @click="navigate"
                ><ArrowLeft class="size-5" /></a>
            </RouterLink>
        </TouchHint>
        <div class="min-w-0 flex-1" :class="back ? 'pl-0.5' : 'pl-3'">
            <h1 class="truncate text-[15px] leading-tight font-semibold" data-mobile-title>{{ title }}</h1>
            <p v-if="subtitle" class="truncate text-xs leading-tight text-muted-foreground" data-mobile-subtitle>{{ subtitle }}</p>
        </div>
        <slot name="action" />
        <MobileBell v-if="bell && auth.me" />
    </header>
</template>
