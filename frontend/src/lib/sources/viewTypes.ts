/**
 * What the content route adds for image and data sources (backend `sources/service.read`, the data
 * resolver's `view`): a window's structure in `data` and an image region's vision descriptions.
 */

/** A CSV/TSV window: rows `offset..offset+limit` of the selection, every cell (`selection.cols` 1-based). */
export interface TableWindow {
    type: "table";
    format: "csv" | "tsv";
    delimiter: string;
    header: string[];
    columns: number;
    rows_total: number;
    selection: { start: number; end: number; cols: number[] | null };
    offset: number;
    limit: number;
    rows: { no: number; cells: string[] }[];
    more: boolean;
}

export interface JsonChild {
    key: string | number;
    pointer: string;
    type: "object" | "array" | "string" | "number" | "boolean" | "null";
    /** Children of an object or array; null for a value. */
    size: number | null;
    /** A value's JSON (cut); null for an object or array. */
    preview: string | null;
}

/** A JSON node (the content's `text` is it pretty-printed) and a window of its children. */
export interface JsonWindow {
    type: "json";
    path: string;
    value_type: JsonChild["type"];
    text_truncated: boolean;
    children: JsonChild[];
    children_total: number;
    offset: number;
    limit: number;
    more: boolean;
}

/** A log window (the content's `text` holds its lines). */
export interface LinesWindow {
    type: "lines";
    start: number;
    end: number;
    lines_total: number;
    offset: number;
    limit: number;
    more: boolean;
}

export type SourceData = TableWindow | JsonWindow | LinesWindow;

/** What a vision model said about a region of an image version (model output, never the source). */
export interface VisionDescription {
    region: string;
    model: string;
    description: string;
    created_at: string;
}

/** Version meta of an image (`width`, `height` as people see it: EXIF orientation applied). */
export interface ImageMeta {
    width: number;
    height: number;
    frames?: number;
}

/** A source's settings (`PUT …/settings`); CSV/TSV: the columns that identify a row across versions. */
export interface SourceSettings {
    row_key?: string[];
    [k: string]: unknown;
}
