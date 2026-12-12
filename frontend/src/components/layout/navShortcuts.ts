/**
 * Keys and mouse buttons of the navigation history (docs/develop/navigation-history.md), as in
 * VS Code: Alt+← / Alt+→ on Windows and Linux (browsers bind them to their own history, so the
 * project shell takes them), Ctrl+- / Ctrl+Shift+- on macOS (Option+← moves by word there), and
 * the mouse's back/forward buttons (4/5, `MouseEvent.button` 3/4).
 */
export const IS_MAC = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);

type Keys = Pick<KeyboardEvent, "key" | "code" | "altKey" | "ctrlKey" | "metaKey" | "shiftKey">;

/** -1 (back), 1 (forward) or null for a key press. */
export function navKeyDirection(e: Keys, mac = IS_MAC): -1 | 1 | null {
    if (mac) {
        if (!e.ctrlKey || e.metaKey || e.altKey || e.code !== "Minus") return null;
        return e.shiftKey ? 1 : -1;
    }
    if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return null;
    return e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : null;
}

/** -1 (back), 1 (forward) or null for a mouse button. */
export function navMouseDirection(e: Pick<MouseEvent, "button">): -1 | 1 | null {
    return e.button === 3 ? -1 : e.button === 4 ? 1 : null;
}

/** The shortcuts as shown in tooltips. */
export const NAV_SHORTCUTS = IS_MAC ? { back: "⌃-", forward: "⌃⇧-" } : { back: "Alt+←", forward: "Alt+→" };
