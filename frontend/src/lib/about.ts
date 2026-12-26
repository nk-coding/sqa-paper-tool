/**
 * What *Settings → About* shows: the running version and the open-source licences. The browser's packages
 * come from a file the build writes beside the app (frontend/build/licenses.ts), the server's from
 * `/api/licenses` (signed-in users only); programs and data that run beside our code are listed here.
 */
import { request } from "@/lib/api";
import { BASE_PATH } from "@/lib/basePath";

export interface LicensedPart {
    name: string;
    version?: string;
    license: string;
    homepage: string | null;
    /** The licence texts it ships; undefined: ask for them ({@link serverLicenseText}). */
    text?: string;
}

/** Separate programs and data of the images (docs/develop/licensing.md): used unmodified, not linked. */
export const PROGRAMS: LicensedPart[] = [
    { name: "draw.io", license: "Apache-2.0", homepage: "https://github.com/jgraph/drawio" },
    { name: "Ghostscript", license: "AGPL-3.0", homepage: "https://ghostscript.com" },
    { name: "Git", license: "GPL-2.0", homepage: "https://git-scm.com" },
    { name: "GROBID", license: "Apache-2.0", homepage: "https://github.com/kermitt2/grobid" },
    { name: "Hunspell: de_DE_frami, en_US", license: "GPL / LGPL", homepage: "https://hunspell.github.io" },
    { name: "nginx", license: "BSD-2-Clause", homepage: "https://nginx.org" },
    { name: "pgvector", license: "PostgreSQL", homepage: "https://github.com/pgvector/pgvector" },
    { name: "PostgreSQL", license: "PostgreSQL", homepage: "https://www.postgresql.org" },
    { name: "TeX Live", license: "LPPL, GPL, …", homepage: "https://tug.org/texlive" },
];

/** The version the server runs (app and server are released together). */
export async function runningVersion(): Promise<string> {
    return (await request<{ version: string }>("/health")).version;
}

/** The browser's packages; null where there is no list (the dev server answers with the app's page). */
export async function browserLicenses(): Promise<LicensedPart[] | null> {
    const res = await fetch(`${BASE_PATH}/third-party-licenses.json`);
    if (!res.ok || !res.headers.get("content-type")?.includes("json")) return null;
    return (await res.json()) as LicensedPart[];
}

export const serverLicenses = () => request<LicensedPart[]>("/licenses");

export async function serverLicenseText(name: string): Promise<string> {
    return (await request<{ text: string }>(`/licenses/${encodeURIComponent(name)}`)).text;
}
