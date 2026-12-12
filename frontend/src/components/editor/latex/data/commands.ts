/**
 * Hand-curated LaTeX command list for autocompletion (core LaTeX + amsmath, graphicx,
 * hyperref, biblatex, natbib, booktabs, cleveref, siunitx basics). Written for this
 * project; deliberately NOT derived from TeXstudio cwl files or LaTeX Workshop's
 * data/packages (GPL-derived).
 *
 * `snippet` is a template (snippet.ts): `${name}` fields, `${}` an empty field (the last one is the final cursor).
 */
export interface CommandSpec {
    name: string; // without backslash
    snippet?: string; // full text inserted, starting with the backslash
    pkg?: string; // package that provides it (shown as detail)
    math?: boolean;
}

const arg1 = (name: string, field = "text", pkg?: string): CommandSpec => ({ name, snippet: `\\${name}{\${${field}}}`, pkg });
const bare = (name: string, pkg?: string, math?: boolean): CommandSpec => ({ name, pkg, math });

const STRUCTURE: CommandSpec[] = [
    ...["part", "chapter", "section", "subsection", "subsubsection", "paragraph", "subparagraph"].flatMap((n) => [
        arg1(n, "title"),
        { name: `${n}*`, snippet: `\\${n}*{\${title}}` },
    ]),
    arg1("label", "key"),
    arg1("caption", "caption"),
    arg1("title", "title"),
    arg1("author", "author"),
    arg1("date", "date"),
    bare("maketitle"),
    bare("tableofcontents"),
    bare("listoffigures"),
    bare("listoftables"),
    bare("appendix"),
    arg1("input", "file"),
    arg1("include", "file"),
    arg1("includeonly", "files"),
    { name: "documentclass", snippet: "\\documentclass{${article}}" },
    { name: "usepackage", snippet: "\\usepackage{${package}}" },
    { name: "newcommand", snippet: "\\newcommand{\\${name}}{${definition}}" },
    { name: "renewcommand", snippet: "\\renewcommand{\\${name}}{${definition}}" },
    { name: "newenvironment", snippet: "\\newenvironment{${name}}{${begin}}{${end}}" },
    { name: "begin", snippet: "\\begin{${env}}\n\t${}\n\\end{${env}}" },
    arg1("end", "env"),
    bare("item"),
    bare("centering"),
    bare("newpage"),
    bare("clearpage"),
    bare("noindent"),
    bare("par"),
    bare("hfill"),
    bare("vfill"),
    { name: "vspace", snippet: "\\vspace{${1em}}" },
    { name: "hspace", snippet: "\\hspace{${1em}}" },
    arg1("footnote", "text"),
];

const TEXT: CommandSpec[] = [
    ...["textbf", "textit", "emph", "underline", "texttt", "textsc", "textsf", "textrm", "textsuperscript", "textsubscript", "mbox"].map((n) => arg1(n)),
    ...["tiny", "scriptsize", "footnotesize", "small", "normalsize", "large", "Large", "LARGE", "huge", "Huge"].map((n) => bare(n)),
    bare("ldots"),
    bare("today"),
    bare("LaTeX"),
    bare("TeX"),
];

const REFS: CommandSpec[] = [
    arg1("ref", "label"),
    arg1("pageref", "label"),
    arg1("eqref", "label", "amsmath"),
    arg1("autoref", "label", "hyperref"),
    arg1("nameref", "label", "hyperref"),
    arg1("cref", "label", "cleveref"),
    arg1("Cref", "label", "cleveref"),
    arg1("cpageref", "label", "cleveref"),
    arg1("cite", "key"),
    arg1("nocite", "key"),
    arg1("citep", "key", "natbib"),
    arg1("citet", "key", "natbib"),
    arg1("citealp", "key", "natbib"),
    arg1("citeauthor", "key", "natbib"),
    arg1("citeyear", "key", "natbib"),
    arg1("parencite", "key", "biblatex"),
    arg1("textcite", "key", "biblatex"),
    arg1("autocite", "key", "biblatex"),
    arg1("footcite", "key", "biblatex"),
    arg1("fullcite", "key", "biblatex"),
    arg1("bibliography", "file"),
    arg1("bibliographystyle", "style"),
    arg1("addbibresource", "file", "biblatex"),
    { name: "printbibliography", pkg: "biblatex" },
    arg1("url", "url", "hyperref"),
    { name: "href", snippet: "\\href{${url}}{${text}}", pkg: "hyperref" },
];

const FLOATS: CommandSpec[] = [
    { name: "includegraphics", snippet: "\\includegraphics[width=${\\linewidth}]{${file}}", pkg: "graphicx" },
    ...["toprule", "midrule", "bottomrule"].map((n) => bare(n, "booktabs")),
    { name: "cmidrule", snippet: "\\cmidrule{${2-3}}", pkg: "booktabs" },
    bare("hline"),
    { name: "multicolumn", snippet: "\\multicolumn{${n}}{${c}}{${text}}" },
    { name: "SI", snippet: "\\SI{${value}}{${unit}}", pkg: "siunitx" },
    { name: "si", snippet: "\\si{${unit}}", pkg: "siunitx" },
    { name: "num", snippet: "\\num{${number}}", pkg: "siunitx" },
    { name: "qty", snippet: "\\qty{${value}}{${unit}}", pkg: "siunitx" },
    { name: "unit", snippet: "\\unit{${unit}}", pkg: "siunitx" },
];

const GREEK = [
    "alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta", "theta", "vartheta", "iota", "kappa",
    "lambda", "mu", "nu", "xi", "pi", "rho", "sigma", "tau", "upsilon", "phi", "varphi", "chi", "psi", "omega",
    "Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma", "Phi", "Psi", "Omega",
];

const MATH_SYMBOLS = [
    "infty", "partial", "nabla", "sum", "prod", "int", "oint", "lim", "log", "ln", "exp", "sin", "cos", "tan",
    "max", "min", "arg", "sup", "inf", "det", "cdot", "cdots", "ldots", "vdots", "ddots", "times", "div", "pm", "mp",
    "leq", "geq", "neq", "approx", "equiv", "sim", "simeq", "propto", "in", "notin", "subset", "subseteq", "supset",
    "cup", "cap", "setminus", "emptyset", "forall", "exists", "neg", "land", "lor", "to", "rightarrow", "leftarrow",
    "Rightarrow", "Leftarrow", "Leftrightarrow", "mapsto", "implies", "iff", "langle", "rangle", "left", "right",
    "quad", "qquad", "top", "dagger", "ell", "hbar",
];

const MATH_ARGS: CommandSpec[] = [
    { name: "frac", snippet: "\\frac{${num}}{${den}}", math: true },
    { name: "dfrac", snippet: "\\dfrac{${num}}{${den}}", pkg: "amsmath", math: true },
    { name: "sqrt", snippet: "\\sqrt{${x}}", math: true },
    ...["mathbf", "mathit", "mathrm", "mathcal", "mathbb", "mathfrak", "mathsf", "boldsymbol", "operatorname", "text"].map(
        (n) => ({ ...arg1(n, "x", ["mathbb", "mathfrak", "boldsymbol", "operatorname", "text"].includes(n) ? "amsmath" : undefined), math: true }),
    ),
    ...["hat", "bar", "tilde", "vec", "dot", "ddot", "overline", "underline", "widehat", "widetilde"].map((n) => ({ ...arg1(n, "x"), math: true })),
    { name: "binom", snippet: "\\binom{${n}}{${k}}", pkg: "amsmath", math: true },
    { name: "DeclareMathOperator", snippet: "\\DeclareMathOperator{\\${name}}{${text}}", pkg: "amsmath" },
    { name: "tag", snippet: "\\tag{${n}}", pkg: "amsmath", math: true },
    bare("nonumber", undefined, true),
    bare("notag", "amsmath", true),
];

/** All commands offered after a backslash. */
export const COMMANDS: CommandSpec[] = [
    ...STRUCTURE,
    ...TEXT,
    ...REFS,
    ...FLOATS,
    ...MATH_ARGS,
    ...GREEK.map((n) => bare(n, undefined, true)),
    ...MATH_SYMBOLS.map((n) => bare(n, undefined, true)),
];

/** Packages offered in \usepackage{…}. */
export const PACKAGES = [
    "amsmath", "amssymb", "amsthm", "mathtools", "graphicx", "hyperref", "cleveref", "biblatex", "natbib", "booktabs",
    "siunitx", "xcolor", "tikz", "pgfplots", "geometry", "fontenc", "inputenc", "babel", "csquotes", "microtype",
    "caption", "subcaption", "float", "multirow", "tabularx", "longtable", "array", "enumitem", "listings", "minted",
    "algorithm", "algpseudocode", "url", "xspace", "lmodern", "todonotes", "acronym", "glossaries",
];
