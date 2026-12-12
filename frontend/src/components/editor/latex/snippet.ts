/**
 * Our snippet templates (data/*.ts: `${name}` a field with placeholder text, `${}` an empty
 * field) as Monaco/VS Code snippets: fields numbered in order, an empty last field becomes the
 * final cursor `$0`, and literal `\`, `$` and `}` are escaped (LaTeX is full of backslashes).
 */

const FIELD = /\$\{([^{}]*)\}/g;
const escape = (s: string) => s.replace(/[\\$}]/g, (c) => `\\${c}`);

export function toMonacoSnippet(template: string): string {
    const fields = [...template.matchAll(FIELD)];
    let out = "";
    let at = 0;
    fields.forEach((m, i) => {
        out += escape(template.slice(at, m.index));
        const last = i === fields.length - 1;
        if (m[1]) out += `\${${i + 1}:${escape(m[1])}}`;
        else out += last ? "$0" : `$${i + 1}`;
        at = m.index! + m[0].length;
    });
    return out + escape(template.slice(at));
}
