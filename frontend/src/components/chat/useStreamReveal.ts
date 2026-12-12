import { onBeforeUnmount, ref, watch, type Ref } from "vue";

/**
 * A light word-paced reveal of streamed text (after mpa-corpus
 * lib/streamReveal, without its markdown construct tracking): the shown part
 * catches up with what has arrived within ~0.8 s, steps end on a word
 * boundary, and an open citation bracket on the last line is held back so a
 * half-typed `[Quelle` never flashes. Text that is complete when first seen
 * is shown whole; reduced motion shows everything at once.
 */
const FRAME_MS = 40;
const CATCH_UP_S = 0.8;
const MIN_CPS = 120;

export function nextReveal(shown: number, target: number, dtMs: number): number {
    if (shown >= target) return target;
    const cps = Math.max(MIN_CPS, (target - shown) / CATCH_UP_S);
    return Math.min(target, shown + Math.max(1, Math.round((cps * Math.min(dtMs, 1000)) / 1000)));
}

export function revealEnd(text: string, end: number): number {
    if (end >= text.length) return text.length;
    // To the next whitespace (a short reach), so words appear whole.
    let cut = end;
    for (let i = end; i < Math.min(text.length, end + 16); i++) {
        if (/\s/.test(text[i])) {
            cut = i;
            break;
        }
    }
    const lineStart = text.lastIndexOf("\n", cut - 1) + 1;
    const line = text.slice(lineStart, cut);
    const open = line.lastIndexOf("[");
    if (open >= 0 && line.indexOf("]", open) < 0) cut = lineStart + open;
    return cut;
}

function reducedMotion(): boolean {
    return typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

export function useStreamReveal(source: () => string, live: () => boolean): { shown: Ref<string>; revealing: Ref<boolean> } {
    const shown = ref(live() ? "" : source());
    const revealing = ref(false);
    let count = shown.value.length;
    let raf = 0;
    let last = 0;

    function stop() {
        if (raf) cancelAnimationFrame(raf);
        raf = 0;
        revealing.value = false;
    }

    function tick(now: number) {
        raf = 0;
        const text = source();
        const dt = last ? now - last : FRAME_MS;
        if (dt < FRAME_MS) {
            raf = requestAnimationFrame(tick);
            return;
        }
        last = now;
        count = nextReveal(count, text.length, dt);
        let end = revealEnd(text, count);
        if (end <= shown.value.length) {
            // Held back behind an open bracket: a finished text is released
            // whole; a live one waits for more (the watcher restarts us).
            if (!live()) end = text.length;
            else {
                stop();
                return;
            }
        }
        shown.value = text.slice(0, end);
        count = Math.max(count, end);
        if (shown.value.length >= text.length) {
            stop();
            return;
        }
        raf = requestAnimationFrame(tick);
    }

    watch(
        [source, live],
        ([text]) => {
            if (!text.startsWith(shown.value)) {
                // Retracted (discard) or replaced (done): keep the shared part.
                let i = 0;
                while (i < text.length && i < shown.value.length && text[i] === shown.value[i]) i++;
                shown.value = text.slice(0, i);
                count = i;
            }
            if (reducedMotion()) {
                shown.value = text;
                count = text.length;
                stop();
                return;
            }
            if (shown.value.length < text.length && !raf) {
                revealing.value = true;
                last = 0;
                raf = requestAnimationFrame(tick);
            }
        },
        { flush: "sync" },
    );

    onBeforeUnmount(stop);
    return { shown, revealing };
}
