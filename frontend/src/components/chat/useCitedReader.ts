/**
 * The reader column of a workbench (chat, report): which cited paper it shows
 * and which source number is active. A citation opens the paper of the
 * project at the cited item (pdf store focus).
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import type { ChatSource } from "@/lib/chatTypes";
import { useRelatedStore } from "@/components/related/store";
import { focusSource } from "./openSource";

export function useCitedReader() {
    const { t } = useI18n();
    const related = useRelatedStore();
    const readerId = ref<string | null>(null);
    const activeNo = ref<number | null>(null);
    const notice = ref<string | null>(null);
    const readerPaper = computed(() => (readerId.value ? related.byId(readerId.value) : null));

    function openSource(src: ChatSource): void {
        activeNo.value = src.no;
        const paperId = focusSource(src);
        if (!paperId) return;
        notice.value = related.byId(paperId) ? null : t("chat.notInProject");
        readerId.value = related.byId(paperId) ? paperId : null;
    }

    function close(): void {
        readerId.value = null;
    }

    function reset(): void {
        readerId.value = null;
        activeNo.value = null;
        notice.value = null;
    }

    return { readerPaper, activeNo, notice, openSource, close, reset };
}
