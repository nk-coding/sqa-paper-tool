/**
 * Saving a note while it is typed (ADR 2 §3: every save makes a version, so saves are debounced):
 * the text goes to the server {@link NOTE_SAVE_DEBOUNCE_MS} after the last change, at once when a
 * selection is about to be cited (`flush`), and when the viewer closes. One save at a time; a change
 * during a save is saved after it.
 */
export const NOTE_SAVE_DEBOUNCE_MS = 2000;

export type SaveState = "saved" | "dirty" | "saving" | "failed";

export interface NoteSaver {
    /** The text changed (schedules a save). */
    change(text: string): void;
    /** Save what is pending now; resolves once nothing is pending. */
    flush(): Promise<void>;
    /** The last text the server has (after loading another version). */
    reset(text: string): void;
    state(): SaveState;
    dispose(): void;
}

export function createNoteSaver(save: (text: string) => Promise<void>, onState: (s: SaveState) => void,
    delay = NOTE_SAVE_DEBOUNCE_MS): NoteSaver {
    let saved = "";
    let pending: string | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let running: Promise<void> | null = null;
    let current: SaveState = "saved";
    const set = (s: SaveState) => onState((current = s));

    async function run(): Promise<void> {
        clearTimeout(timer);
        if (running) await running;
        const text = pending;
        if (text === null) return;
        pending = null;
        if (text === saved) return set("saved");
        set("saving");
        running = save(text).then(() => {
            saved = text;
            set(pending === null ? "saved" : "dirty");
        }, () => {
            pending ??= text;
            set("failed");
        }).finally(() => (running = null));
        await running;
    }

    return {
        change(text) {
            pending = text;
            set(text === saved ? "saved" : "dirty");
            clearTimeout(timer);
            timer = setTimeout(() => void run(), delay);
        },
        async flush() {
            await run();
            if (running) await running;
        },
        reset(text) {
            clearTimeout(timer);
            saved = text;
            pending = null;
            set("saved");
        },
        state: () => current,
        dispose() {
            clearTimeout(timer);
            if (pending !== null) void run();
        },
    };
}
