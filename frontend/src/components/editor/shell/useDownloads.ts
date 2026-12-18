import { computed, ref } from "vue";
import { errorText } from "@/lib/api";
import { downloadFile } from "@/lib/download";
import { useSession } from "./inject";

/** The editor's downloads: the PDF of the latest build that has one, and the sources as ZIP; the
 *  last failure (shown in the download button's hint). */
export function useDownloads() {
    const session = useSession();
    const failed = ref<string | null>(null);
    const build = computed(() => session.builds.pdfBuild.value);
    const base = computed(() => (session.project.value?.slug || session.ctx.title.value || "project").replace(/[^\w.-]+/g, "-"));

    async function get(url: string, name: string) {
        failed.value = null;
        try {
            await downloadFile(url, name);
        } catch (err) {
            failed.value = errorText(err);
        }
    }
    return {
        failed,
        hasPdf: computed(() => !!build.value?.pdf_url),
        pdf: () => build.value && get(session.api.pdfUrl(build.value.number), `${base.value}.pdf`),
        zip: () => get(session.api.zipUrl(), `${base.value}.zip`),
    };
}
export type Downloads = ReturnType<typeof useDownloads>;
