/**
 * Deep links of notifications (ADR 6 §4): `?thread=`, `?suggestion=`, `?claim=` (manuscript) and
 * `?group=` (Verify) on a project route. A view that understands one calls {@link useDeepLink}: once its
 * data holds the target, `open` focuses it and the parameter leaves the URL (replace, no history entry);
 * a target that never turns up (deleted, not visible) drops the parameter after {@link GIVE_UP_MS}.
 */
import { onBeforeUnmount, watch, type WatchSource } from "vue";
import { useRoute, useRouter } from "vue-router";
import type { DeepLinkKey } from "./display";

export const GIVE_UP_MS = 10_000;

/** `open(key, id)` → true once handled (false: not loaded yet, try again when `data` changes). */
export function useDeepLink(keys: readonly DeepLinkKey[], data: WatchSource[], open: (key: DeepLinkKey, id: string) => boolean | Promise<boolean>): void {
    const route = useRoute();
    const router = useRouter();
    const timers = new Map<string, ReturnType<typeof setTimeout>>();
    const drop = (key: string) => {
        clearTimeout(timers.get(key));
        timers.delete(key);
        if (!(key in route.query)) return;
        const query = { ...route.query };
        delete query[key];
        void router.replace({ query });
    };
    async function handle(): Promise<void> {
        for (const key of keys) {
            const id = route.query[key];
            if (typeof id !== "string") continue;
            if (!timers.has(key)) timers.set(key, setTimeout(() => drop(key), GIVE_UP_MS));
            if (await open(key, id)) drop(key);
        }
    }
    watch([...keys.map((k) => () => route.query[k]), ...data], () => void handle(), { immediate: true });
    onBeforeUnmount(() => timers.forEach((t) => clearTimeout(t)));
}
