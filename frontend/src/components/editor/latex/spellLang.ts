/**
 * The project's spell-check language `settings.spell_lang` ("off" | "en" | "de", default off),
 * one reactive value per editor context: read from the project when first asked for and again on
 * every `project` event; the shell and the settings dialog may push a value they already have
 * with {@link setSpellLanguage}. Light on purpose (no Monaco, no KaTeX): the shell imports it.
 */
import { ref, type Ref } from "vue";

import type { EditorContext } from "@/components/editor/context";
import { projectApi } from "@/lib/writing/api";

export type SpellLang = "off" | "en" | "de";
export const SPELL_LANGS: SpellLang[] = ["off", "en", "de"];

const languages = new WeakMap<EditorContext, Ref<SpellLang>>();

export function normaliseSpellLang(value: unknown): SpellLang {
    return SPELL_LANGS.includes(value as SpellLang) ? (value as SpellLang) : "off";
}

/** Reactive spell-check language of a project (one per editor context), kept in step with the project row. */
export function spellLanguage(ctx: EditorContext): Ref<SpellLang> {
    let lang = languages.get(ctx);
    if (!lang) {
        const target = ref<SpellLang>("off");
        const api = projectApi(ctx.projectId, { shareToken: ctx.shareToken, guestName: ctx.guestName.value });
        const load = () => void api.get().then((p) => (target.value = normaliseSpellLang(p.settings?.spell_lang)), () => {});
        load();
        ctx.onEvent("project", load);
        lang = target;
        languages.set(ctx, lang);
    }
    return lang;
}

/** The shell feeds the project setting `settings.spell_lang` in here (and again when it changes). */
export function setSpellLanguage(ctx: EditorContext, value: unknown): void {
    spellLanguage(ctx).value = normaliseSpellLang(value);
}
