/**
 * The open-source licences of what the browser downloads, for *Settings → About*: `third-party-licenses.json`
 * beside the app, one entry per npm package with the licence files it ships. Counted in are the packages
 * whose modules end up in a chunk or in a worker (workers are builds of their own,
 * so `vite.config.ts` gives them {@link bundledPackages} too) and, whatever the bundler says, the packages
 * the app names itself: styles and fonts leave no module behind. The server's packages:
 * backend `sqa_papers/notices.py`.
 */
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Plugin } from "vite";

export const LICENSES_FILE = "third-party-licenses.json";

export interface PackageLicense {
    name: string;
    version: string;
    license: string;
    homepage: string | null;
    text: string;
}

const LICENSE_FILES = /^(licen[cs]e|copying|notice|third-?party-?notices?)([.-].*)?$/i;

/** Licences a package keeps beside a part of it that we ship: pdf.js's image decoders (PDFium's JBIG2, OpenJPEG). */
const PART_LICENSES: Record<string, string[]> = {
    "pdfjs-dist": ["LICENSE_JBIG2", "LICENSE_PDFJS_JBIG2", "LICENSE_OPENJPEG", "LICENSE_PDFJS_OPENJPEG"].map((f) => `wasm/${f}`),
};

/** The package folder a module lies in (`…/node_modules/[@scope/]name`), null for our own modules. */
export function packageDir(moduleId: string): string | null {
    const id = moduleId.replace(/^\0/, "").replace(/[?#].*$/, "").replaceAll("\\", "/");
    return /^(.*\/node_modules\/(?:@[^/]+\/)?[^/]+)\//.exec(id)?.[1] ?? null;
}

/** An entry from a package folder; null without a readable package.json. */
export function readPackage(dir: string): PackageLicense | null {
    if (!existsSync(join(dir, "package.json"))) return null;
    const pkg = JSON.parse(readFileSync(join(dir, "package.json"), "utf8"));
    if (!pkg.name || !pkg.version) return null;
    const files = readdirSync(dir).filter((f) => LICENSE_FILES.test(f)).sort().concat(PART_LICENSES[pkg.name] ?? []);
    const repository = typeof pkg.repository === "string" ? pkg.repository : pkg.repository?.url;
    const url = [pkg.homepage, repository?.replace(/^git\+/, "").replace(/\.git$/, "")].find((u) => typeof u === "string" && /^https?:/.test(u));
    const text = files.map((f) => readFileSync(join(dir, f), "utf8").trim()).join("\n\n\n");
    const title = text.split("\n", 1)[0].trim(); // "MIT License", where package.json says nothing
    return {
        name: pkg.name,
        version: pkg.version,
        license: typeof pkg.license === "string" ? pkg.license : (pkg.license?.type ?? (title.length <= 80 ? title : "")),
        homepage: url ?? null,
        text,
    };
}

/** Collects the package folders of a build's chunks into `dirs`. */
export function bundledPackages(dirs: Set<string>): Plugin {
    return {
        name: "bundled-packages",
        apply: "build",
        generateBundle(_options, bundle) {
            for (const chunk of Object.values(bundle)) {
                if (chunk.type !== "chunk") continue;
                for (const id of chunk.moduleIds) {
                    const dir = packageDir(id);
                    if (dir) dirs.add(dir);
                }
            }
        },
    };
}

/** Writes the list once the app's own bundle (built last, after its workers) is complete. */
export function licenseList(dirs: Set<string>, root: string, alsoShipped: string[] = []): Plugin {
    return {
        name: "license-list",
        apply: "build",
        generateBundle: {
            order: "post",
            handler() {
                const named = Object.keys(JSON.parse(readFileSync(join(root, "package.json"), "utf8")).dependencies ?? {});
                const all = new Set([...dirs, ...[...named, ...alsoShipped].map((n) => join(root, "node_modules", n))]);
                const entries = [...all].map(readPackage).filter((e): e is PackageLicense => e !== null);
                const unique = new Map(entries.map((e) => [`${e.name}@${e.version}`, e]));
                const sorted = [...unique.values()].sort((a, b) => a.name.localeCompare(b.name, "en") || a.version.localeCompare(b.version));
                this.emitFile({ type: "asset", fileName: LICENSES_FILE, source: JSON.stringify(sorted) });
            },
        },
    };
}
