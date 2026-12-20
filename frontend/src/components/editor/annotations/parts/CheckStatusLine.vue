<script setup lang="ts">
/**
 * Where "Check again now" stands on a claim: "Checking…" while the checker runs, else why the last
 * check failed (the request's error, shown until the next try, or the checker's stored error while it
 * is current). Nothing otherwise. Margin cards, the mobile Review sheet and the Claims area share it.
 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { LoaderCircle } from "@lucide/vue";
import type { Claim } from "@/lib/annotations/types";
import type { ManualCheck } from "../claimActions";

const props = defineProps<{ claim: Pick<Claim, "check">; manualCheck?: ManualCheck | null }>();
const { t } = useI18n();
const error = computed(() => {
    if (props.manualCheck?.error) return props.manualCheck.error;
    const stored = props.claim.check;
    return stored?.error && !stored.stale ? t("annotations.claims.checkFailed", { error: stored.error }) : null;
});
</script>

<template>
    <p v-if="manualCheck?.running" class="flex items-center gap-1 text-xs text-muted-foreground" role="status" data-claim-checking>
        <LoaderCircle class="size-3 animate-spin" aria-hidden="true" />{{ t("annotations.claims.checking") }}
    </p>
    <p v-else-if="error" class="text-xs text-destructive" role="alert" data-claim-check-error>{{ error }}</p>
</template>
