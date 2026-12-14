/**
 * One version of an image source for the viewer: its size (the version's meta, EXIF orientation
 * applied) and the URLs to show it from. Images up to {@link PREVIEW_SIDE} px a side load as uploaded;
 * larger ones first as a scaled PNG and as uploaded only once the zoom needs the pixels.
 */
import { ref, watch, type Ref } from "vue";
import { errorText } from "@/lib/api";
import type { SourcesApi } from "@/lib/sources/api";
import type { SourceContent } from "@/lib/sources/types";
import type { ImageMeta, VisionDescription } from "@/lib/sources/viewTypes";

export const PREVIEW_SIDE = 2048;

export interface ImageVersion {
    width: number;
    height: number;
    seq: number;
    src: string;
    full: string | null;
    srcScale: number;
}

/** The image of `version` from its content (meta) answer. */
export function imageVersion(api: SourcesApi, key: string, version: string, content: Pick<SourceContent, "meta" | "seq">): ImageVersion {
    const meta = content.meta as unknown as ImageMeta;
    const width = Number(meta.width) || 1;
    const height = Number(meta.height) || 1;
    const side = Math.max(width, height);
    const original = api.imageUrl(key, version);
    if (side <= PREVIEW_SIDE) return { width, height, seq: content.seq, src: original, full: null, srcScale: 1 };
    return { width, height, seq: content.seq, src: api.imageUrl(key, version, { maxSide: PREVIEW_SIDE }), full: original, srcScale: PREVIEW_SIDE / side };
}

/**
 * The image of a version and the vision descriptions of the region `selector` names (a selector the
 * server refuses shows the image without them).
 */
export function useImageVersion(args: () => { api: SourcesApi; key: string; version: string; selector: string }) {
    const image: Ref<ImageVersion | null> = ref(null);
    const vision = ref<VisionDescription[]>([]);
    const error = ref<string | null>(null);
    watch(args, async (a, old, onCleanup) => {
        let stale = false;
        onCleanup(() => (stale = true));
        if (!old || old.version !== a.version || old.key !== a.key) image.value = null;
        error.value = null;
        try {
            const content = await a.api.content(a.key, a.version, a.selector || null).catch((err) => {
                if (!a.selector) throw err;
                return a.api.content(a.key, a.version);
            });
            if (stale) return;
            image.value = imageVersion(a.api, a.key, a.version, content);
            vision.value = content.selector === (a.selector || "") ? content.vision ?? [] : [];
        } catch (err) {
            if (!stale) error.value = errorText(err);
        }
    }, { immediate: true, deep: true });
    return { image, vision, error };
}
