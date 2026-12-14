/**
 * A log version's lines as the server counts them (`resolve/logfile.py`: UTF-8 with a BOM dropped, any
 * line ending, a final newline ignored, trailing whitespace stripped), read from the version's bytes in
 * one request: the content route answers logs in windows of at most 5000 lines.
 */
import { textLines } from "@/lib/sources/address";
import type { SourcesApi } from "@/lib/sources/api";
import { loadSourceText } from "../useSourceText";

export function logLines(raw: string): string[] {
    return textLines(raw.replace(/^﻿/, "")).map((line) => line.trimEnd());
}

/** The normalised text of a log version (cached with the raw bytes). */
export async function loadLogText(api: SourcesApi, sourceId: string, key: string, version: string): Promise<string> {
    return logLines(await loadSourceText(api, sourceId, key, version, true)).join("\n");
}

/** A JSON version indented for a text diff (the bytes as they are when they do not parse). */
export async function loadJsonText(api: SourcesApi, sourceId: string, key: string, version: string): Promise<string> {
    const raw = await loadSourceText(api, sourceId, key, version, true);
    try {
        return JSON.stringify(JSON.parse(raw), null, 2);
    } catch {
        return raw;
    }
}
