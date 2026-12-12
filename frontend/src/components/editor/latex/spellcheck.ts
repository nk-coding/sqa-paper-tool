/**
 * Server-side spell checking of the prose in LaTeX files (Monaco cannot use the browser's
 * checker): the editor sends the words it reads (spellText.ts) to
 * `POST /api/projects/{id}/spellcheck`, which answers with the misspelled ones and suggestions
 * (Hunspell dictionaries on the server, never in the browser). Results are cached per project and
 * language; unknown words become Info markers, and a code action offers the suggestions and
 * "add to the project dictionary" (`POST …/spellcheck/words`, settings.spell_words).
 */
import type * as Monaco from "monaco-editor";
import { watch } from "vue";

import type { EditorContext } from "@/components/editor/context";
import type { ContributionArgs, MonacoApi } from "@/components/editor/monaco/types";
import { i18n } from "@/i18n";
import { writingRequest, type ShareAuth } from "@/lib/writing/http";

import { docFor } from "./docs";
import { spellLanguage, type SpellLang } from "./spellLang";
import { spellWords } from "./spellText";

const t = (key: string, named: Record<string, unknown> = {}) => i18n.global.t(`latex.${key}`, named);

export const SPELL_MARKER_OWNER = "sqa-spell";
export const SPELL_CODE = "spelling";
export const ADD_WORD_COMMAND = "sqa.latex.addSpellWord";
const MAX_PER_REQUEST = 2000;
const MAX_MARKERS = 2000;

type Lang = Exclude<SpellLang, "off">;
interface Verdict { ok: boolean; suggestions: string[] | null }
interface Answer { misspelled: { word: string; suggestions: string[] | null }[] }

/** The spell-check cache and requests of one project. */
export class SpellClient {
    readonly ctx: EditorContext;
    private cache = new Map<Lang, Map<string, Verdict>>();
    private unavailable = new Map<Lang, number>();
    private listeners = new Set<() => void>();

    constructor(ctx: EditorContext) {
        this.ctx = ctx;
        ctx.onEvent("project", () => this.reset()); // settings changed (e.g. spell_words)
    }

    private get auth(): ShareAuth {
        return { shareToken: this.ctx.shareToken, guestName: this.ctx.guestName.value };
    }

    private table(lang: Lang): Map<string, Verdict> {
        let m = this.cache.get(lang);
        if (!m) this.cache.set(lang, (m = new Map()));
        return m;
    }

    verdict(lang: Lang, word: string): Verdict | undefined {
        return this.cache.get(lang)?.get(word);
    }

    private async ask(lang: Lang, words: string[], suggest: boolean): Promise<void> {
        const answer = await writingRequest<Answer>(`/projects/${this.ctx.projectId}/spellcheck`, {
            method: "POST", body: { lang, words, suggest },
        }, this.auth);
        const table = this.table(lang);
        const bad = new Map(answer.misspelled.map((m) => [m.word, m.suggestions]));
        for (const w of words) table.set(w, bad.has(w) ? { ok: false, suggestions: bad.get(w) ?? null } : { ok: true, suggestions: null });
    }

    /** Check every word not cached yet (in requests of at most 2000 words). */
    async check(lang: Lang, words: Iterable<string>): Promise<void> {
        if ((this.unavailable.get(lang) ?? 0) > Date.now()) return;
        const table = this.table(lang);
        const todo = [...new Set(words)].filter((w) => !table.has(w));
        try {
            for (let i = 0; i < todo.length; i += MAX_PER_REQUEST) await this.ask(lang, todo.slice(i, i + MAX_PER_REQUEST), i === 0);
        } catch {
            this.unavailable.set(lang, Date.now() + 60_000); // no dictionary / offline: try again in a minute
        }
    }

    /** Suggestions for a misspelled word (asks the server if the first answer ran out of time). */
    async suggestions(lang: Lang, word: string): Promise<string[]> {
        const known = this.verdict(lang, word);
        if (known?.suggestions) return known.suggestions;
        await this.ask(lang, [word], true).catch(() => {});
        return this.verdict(lang, word)?.suggestions ?? [];
    }

    async addWord(word: string): Promise<void> {
        await writingRequest(`/projects/${this.ctx.projectId}/spellcheck/words`, { method: "POST", body: { word } }, this.auth);
        this.reset();
    }

    /** Forget every verdict and let the editors check again. */
    reset(): void {
        this.cache.clear();
        this.listeners.forEach((fn) => fn());
    }

    onReset(fn: () => void): () => void {
        this.listeners.add(fn);
        return () => this.listeners.delete(fn);
    }
}

const clients = new Map<string, SpellClient>();

export function spellClient(ctx: EditorContext): SpellClient {
    let c = clients.get(ctx.projectId);
    if (!c || c.ctx !== ctx) clients.set(ctx.projectId, (c = new SpellClient(ctx)));
    return c;
}

// ---------------------------------------------------------------------------- markers

function markersFor(monaco: MonacoApi, model: Monaco.editor.ITextModel, client: SpellClient, lang: Lang): Monaco.editor.IMarkerData[] {
    const doc = docFor(model);
    const math = (doc?.structure.math ?? []).map((m): [number, number] => [m.from, m.to]);
    const words = spellWords(model.getValue(), math);
    const out: Monaco.editor.IMarkerData[] = [];
    for (const w of words) {
        if (client.verdict(lang, w.word)?.ok !== false) continue;
        const a = model.getPositionAt(w.from);
        const b = model.getPositionAt(w.to);
        out.push({
            severity: monaco.MarkerSeverity.Info, message: t("spell.unknown", { word: w.word }), code: SPELL_CODE,
            startLineNumber: a.lineNumber, startColumn: a.column, endLineNumber: b.lineNumber, endColumn: b.column,
        });
        if (out.length >= MAX_MARKERS) break;
    }
    return out;
}

/** Spell markers for one editor's model, in the project's language (off by default). */
export function spellContribution({ monaco, model, ctx }: ContributionArgs): Monaco.IDisposable[] {
    const client = spellClient(ctx);
    const lang = spellLanguage(ctx);
    let timer: ReturnType<typeof setTimeout> | null = null;
    const run = async () => {
        if (model.isDisposed()) return;
        const current = lang.value;
        if (current === "off") return monaco.editor.setModelMarkers(model, SPELL_MARKER_OWNER, []);
        const version = model.getVersionId();
        const math = (docFor(model)?.structure.math ?? []).map((m): [number, number] => [m.from, m.to]);
        await client.check(current, spellWords(model.getValue(), math).map((w) => w.word));
        if (model.isDisposed() || lang.value !== current) return;
        if (model.getVersionId() !== version) return schedule(400);
        monaco.editor.setModelMarkers(model, SPELL_MARKER_OWNER, markersFor(monaco, model, client, current));
    };
    const schedule = (ms: number) => {
        if (timer) clearTimeout(timer);
        timer = setTimeout(() => void run(), ms);
    };
    const doc = docFor(model);
    const stops = [watch(lang, () => schedule(0)), client.onReset(() => schedule(0)), doc?.onStructure(() => schedule(300))];
    const sub = model.onDidChangeContent(() => schedule(900));
    schedule(0);
    return [sub, {
        dispose() {
            if (timer) clearTimeout(timer);
            stops.forEach((s) => s?.());
            if (!model.isDisposed()) monaco.editor.setModelMarkers(model, SPELL_MARKER_OWNER, []);
        },
    }];
}

// ---------------------------------------------------------------------------- quick fixes

async function actionsFor(model: Monaco.editor.ITextModel, marker: Monaco.editor.IMarkerData, client: SpellClient, lang: Lang) {
    const word = model.getValueInRange(marker);
    const replace = (text: string, i: number): Monaco.languages.CodeAction => ({
        title: text, kind: "quickfix", diagnostics: [marker], isPreferred: i === 0,
        edit: { edits: [{ resource: model.uri, textEdit: { range: marker, text }, versionId: model.getVersionId() }] },
    });
    const actions = (await client.suggestions(lang, word)).map(replace);
    if (client.ctx.canEdit.value) {
        const title = t("spell.addWord", { word });
        actions.push({ title, kind: "quickfix", diagnostics: [marker], command: { id: ADD_WORD_COMMAND, title, arguments: [client.ctx.projectId, word] } });
    }
    return actions;
}

export function spellCodeActionProvider(): Monaco.languages.CodeActionProvider {
    return {
        async provideCodeActions(model, _range, context) {
            const doc = docFor(model);
            const markers = context.markers.filter((m) => m.code === SPELL_CODE);
            if (!doc || !markers.length) return { actions: [], dispose() {} };
            const lang = spellLanguage(doc.ctx).value;
            if (lang === "off") return { actions: [], dispose() {} };
            const client = spellClient(doc.ctx);
            const actions = (await Promise.all(markers.map((m) => actionsFor(model, m, client, lang)))).flat();
            return { actions, dispose() {} };
        },
    };
}

export function registerAddWordCommand(monaco: MonacoApi): Monaco.IDisposable {
    return monaco.editor.registerCommand(ADD_WORD_COMMAND, (_accessor, projectId: unknown, word: unknown) => {
        if (typeof projectId === "string" && typeof word === "string") void clients.get(projectId)?.addWord(word);
    });
}
