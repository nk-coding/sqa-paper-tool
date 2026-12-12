/**
 * Hand-curated environment list for `\begin{…}` completion (written for this project, not
 * derived from GPL cwl data). `body` is the snippet placed between \begin and \end; `args`
 * is appended right after `\begin{name}`.
 */
export interface EnvSpec {
    name: string;
    args?: string;
    body?: string;
    pkg?: string;
    math?: boolean;
}

const plain = (name: string, pkg?: string): EnvSpec => ({ name, pkg });
const math = (name: string, pkg = "amsmath"): EnvSpec => ({ name, pkg, math: true });

export const ENVIRONMENTS: EnvSpec[] = [
    plain("document"),
    plain("abstract"),
    { name: "itemize", body: "\\item ${}" },
    { name: "enumerate", body: "\\item ${}" },
    { name: "description", body: "\\item[${label}] ${}" },
    { name: "figure", args: "[${htbp}]", body: "\\centering\n\t\\includegraphics[width=\\linewidth]{${file}}\n\t\\caption{${caption}}\n\t\\label{fig:${label}}" },
    { name: "figure*", args: "[${t}]", body: "\\centering\n\t\\includegraphics[width=\\textwidth]{${file}}\n\t\\caption{${caption}}\n\t\\label{fig:${label}}" },
    { name: "table", args: "[${htbp}]", body: "\\centering\n\t\\caption{${caption}}\n\t\\label{tab:${label}}\n\t\\begin{tabular}{${ll}}\n\t\t\\toprule\n\t\t${} \\\\\n\t\t\\bottomrule\n\t\\end{tabular}" },
    { name: "table*", args: "[${t}]" },
    { name: "tabular", args: "{${ll}}" },
    { name: "tabularx", args: "{\\linewidth}{${lX}}", pkg: "tabularx" },
    { name: "subfigure", args: "{${0.48}\\linewidth}", pkg: "subcaption" },
    plain("center"),
    plain("flushleft"),
    plain("flushright"),
    plain("quote"),
    plain("quotation"),
    plain("verbatim"),
    plain("minipage"),
    plain("thebibliography"),
    math("equation", ""),
    math("equation*"),
    math("align"),
    math("align*"),
    math("gather"),
    math("gather*"),
    math("multline"),
    math("multline*"),
    math("split"),
    math("aligned"),
    math("cases"),
    math("matrix"),
    math("pmatrix"),
    math("bmatrix"),
    plain("theorem", "amsthm"),
    plain("lemma", "amsthm"),
    plain("proof", "amsthm"),
    plain("definition", "amsthm"),
    plain("corollary", "amsthm"),
    plain("remark", "amsthm"),
    plain("algorithm", "algorithm"),
    plain("algorithmic", "algpseudocode"),
    plain("lstlisting", "listings"),
    plain("tikzpicture", "tikz"),
];
