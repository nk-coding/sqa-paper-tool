/**
 * Read-only source text coloured like the editor, without an editor (the phone's file viewer): Monaco's
 * own tokenizers for the file's language (`languageOf`, so LaTeX, BibTeX, HyLiMo and the basic
 * languages) and the app theme. `colorize` registers the page as an editor container, which injects
 * the theme's token classes (`mtk*`), and escapes the text (`&lt;`, `&amp;`), so its HTML is safe to
 * insert. Monaco loads on demand, in its own chunk.
 */
import { loadMonaco } from "./loader";
import { languageOf } from "./options";

/** One HTML string per line of `text`, coloured for the language of `path`. */
export async function colorizedLines(text: string, path: string): Promise<string[]> {
    const monaco = await loadMonaco();
    const html = await monaco.editor.colorize(text, languageOf(path, monaco.languages.getLanguages()), { tabSize: 4 });
    return splitColorized(html);
}

/** Monaco's colorizer output, one entry per line. Its line renderer writes spaces as no-break
 *  spaces (it never wraps); plain spaces let a wrapping viewer break long lines. */
export function splitColorized(html: string): string[] {
    const lines = html.replaceAll(" ", " ").split("<br/>");
    if (lines.at(-1) === "") lines.pop();
    return lines;
}
