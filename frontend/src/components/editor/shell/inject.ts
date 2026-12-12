/** Shell-internal injection (E1 components only; other streams use EDITOR_CTX). */
import { inject, type InjectionKey } from "vue";
import type { EditorSession } from "./session";

export const EDITOR_SESSION: InjectionKey<EditorSession> = Symbol("editor-session");

export function useSession(): EditorSession {
    const s = inject(EDITOR_SESSION);
    if (!s) throw new Error("editor session not provided");
    return s;
}
